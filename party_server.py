"""Party mode's server and game controller: quiz games and races on friends' phones on the same Wi-Fi.

Off until the Party window opens it, never started when Anki opens. While a party is open, a small web
server listens on ONE private IPv4 address of this computer (the Phone remote's rules: 192.168.x.x,
10.x.x.x or 172.16 to 31.x.x), on port 28490 or the next free one up to 28499. Never 0.0.0.0, never IPv6,
never the Phone remote's ports (28480 to 28489), Lumen MCP's (28462 to 28471) or AnkiConnect's 8765. It
stops when the party ends: End party, closing the window, closing the profile, quitting Anki.

Phones join with the room code or the QR key, get a per-player token, and can then only read their own view
(party_engine.Game.view_for) and answer the open question. Nobody's schedule changes: cards are read once
at Start (party_cards, in the background), and the only write is the optional filtered deck of missed cards.

Threads: HTTP threads never touch Qt or the collection; they touch only the Game (under its lock) and the
picture cache. The phases move on a 100 ms QTimer on the main thread (Game.tick), which also tells the
Party window to redraw when the game changed (at most 10 times a second).

For the Party window (party_host.py):
  open_party(ip="") / close_party() / running() / view() / listen(fn) / unlisten(fn)
  set_option(name, value) / choose_address(ip) / set_firewall_told()
  start_game() / quiz_instead() / cancel_thin() / next_question() / close_votes() / count_it(norm) / remove(pid)
  approve(pid) / deny(pid) / play_again() / save_missed()

Ideas from classroom quiz games and phone-as-controller party games (credited in THIRD_PARTY_NOTICES.md);
no code from them.
"""

from __future__ import annotations

import atexit
import json
import os
import secrets
import socket
import socketserver
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aqt import gui_hooks, mw

from . import party_engine as E
from . import party_games as PG
from . import party_proto as PP
from . import phone_proto as P

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
WEB_DIR = os.path.join(ADDON_DIR, "web")

NO_ADDRESS = ("Lumen couldn't find a home or office network on this computer, so a party can't start. "
              "Connect to Wi-Fi, or turn on your phone's hotspot and join it from this computer.")
NO_PORT = ("Ports 28490 to 28499 are all in use on this computer, so a party can't start. "
           "Close other apps that share your screen with phones and try again.")
WRONG_CODES = "Someone on this network kept typing wrong room codes, so Lumen made a new one."
NET_LOST = "Lost the network. Players will reconnect when it's back."
ENDED_TOAST = "Party over. Nobody's cards changed."
FIREWALL = ("Your computer may ask if Anki can accept connections. Choose Allow (on Windows, tick Private "
            "networks only, not Public). It may say Python: that's Anki. Lumen only listens while a party is open.")
PRIVACY = ("Players' names and answers stay on this network and are forgotten when the party ends. "
           "Phones only ever get the current question.")

_lock = threading.RLock()
_st: dict = {
    "server": None, "closing": None, "ip": "", "port": 0, "iface": "", "error": "", "net_lost": False,
    "polls": 0, "prep": "", "thin": None, "saved": None, "deck": 0, "deck_name": "", "media_dir": "",
    "dirty": False, "pushed": -1, "addr_at": 0.0, "cands": [], "closing_addr": ("", 0),
}
_game: E.Game | None = None
_room = PP.Room()
_limits = PP.Limits()
_files: dict = {}
_cache: dict = {"qid": None, "items": {}, "bytes": 0}   # pictures of the current question, read once
_pending: dict = {"questions": None, "known": frozenset()}
_listeners: list = []
_timers: dict = {}
_qr_cache: dict = {"url": "", "svg": ""}


def _log(text: str) -> None:
    print(f"Lumen party: {text}"[:400])


def game() -> E.Game | None:
    return _game


# ====================================================================== settings
def settings() -> dict:
    from .util import conf

    return PP.settings(conf().get("party"))


def _save_settings(**changes) -> dict:
    from .util import set_conf

    s = settings()
    s.update(changes)
    set_conf(party=s)
    return s


# ====================================================================== the HTTP server
class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    allow_reuse_port = False
    request_queue_size = PP.QUEUE

    def __init__(self, addr, handler) -> None:
        self.slots = threading.BoundedSemaphore(PP.MAX_CONNECTIONS)
        self.per_ip: dict = {}
        self.per_ip_lock = threading.Lock()
        super().__init__(addr, handler)

    def _take(self, ip: str) -> bool:
        with self.per_ip_lock:
            n = self.per_ip.get(ip, 0)
            if n >= PP.PER_ADDRESS or not self.slots.acquire(blocking=False):
                return False
            self.per_ip[ip] = n + 1
            return True

    def _give(self, ip: str) -> None:
        with self.per_ip_lock:
            n = self.per_ip.get(ip, 0) - 1
            if n > 0:
                self.per_ip[ip] = n
            else:
                self.per_ip.pop(ip, None)
            self.slots.release()

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: no other program may bind this port too
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif os.name == "posix":   # (lifts TIME_WAIT only; a second listener is still refused)
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        socketserver.TCPServer.server_bind(self)   # (HTTPServer's looks up host names, which can stall)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address) -> None:
        if not self._take(client_address[0]):   # over a cap: closed at once, no thread
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:  # noqa: BLE001
            self._give(client_address[0])
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._give(client_address[0])

    def handle_error(self, request, client_address) -> None:
        pass   # a phone dropping a connection is normal; never print tokens or tracebacks


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = PP.SOCKET_TIMEOUT
    server_version = "Lumen"
    sys_version = ""

    def log_message(self, *_a) -> None:
        pass   # never log paths, headers or bodies

    def version_string(self) -> str:
        return "Lumen"

    def _send(self, status: int, body=None, ctype: str = "", cache: str = "no-store") -> None:
        if body is None:
            data = b""
        elif isinstance(body, (bytes, bytearray)):
            data = bytes(body)
        else:
            data = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            ctype = ctype or "application/json"
        self.send_response(status)
        if data:
            self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        for k, v in PP.HEADERS.items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _fail(self, status: int, body=None) -> None:
        self.close_connection = True
        self._send(status, body)

    def _serve(self) -> None:
        try:
            srv = self.server
            with _lock:
                live = _st["server"] is srv
                closing = _st["closing"] is srv
                ip, port = _st["closing_addr"] if closing else (_st["ip"], _st["port"])
                g = _game
            if not (live or closing) or g is None:
                return self._fail(503)
            status, route = PP.check_request(self.command, self.path, self.headers, ip, port)
            if status:
                return self._fail(status)
            if closing and route not in ("state", "hello"):
                return self._fail(503)
            if route.startswith("static:"):
                name, ctype, _folder = PP.STATIC[route[7:]]
                data = _files.get(route[7:])
                if data is None:
                    return self._fail(404)
                return self._send(200, data, ctype, cache="no-cache")
            if not _limits.allow(route, self.client_address[0]):
                return self._fail(429)
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            if len(raw) != n:
                return self._fail(400)
            pid = None
            if route in PP.TOKEN_ROUTES:
                pid = g.player_for_token((self.headers.get(PP.TOKEN_HEADER) or "").strip())
                if pid is None:
                    return self._fail(401)
            status, body = _ROUTES[route](self, g, pid, raw)
            if body is False:
                return   # (the handler sent its own reply: a picture)
            if status >= 400:
                return self._fail(status, body)
            self._send(status, body)
        except (ConnectionError, TimeoutError, socket.timeout):
            self.close_connection = True   # a phone that reloaded, locked or walked away: normal, nothing to say
        except Exception as e:  # noqa: BLE001
            _log(f"request failed ({type(e).__name__})")
            try:
                self._fail(500)
            except Exception:  # noqa: BLE001
                pass

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _serve


# ====================================================================== API
def _api_hello(h, g: E.Game, pid, raw: bytes):
    with g.lock:
        phase = "ended" if g.phase == "ended" else ("lobby" if not g.locked() else "playing")
        full = len([p for p in g.players.values() if p.status in ("in", "pending")]) >= E.MAX_PLAYERS
        return 200, {"party": g.party, "phase": phase, "full": full}


_JOIN_STATUS = {"removed": 403, "name_taken": 409, "name_bad": 422, "started": 423, "ended": 410, "full": 503}


def _api_join(h, g: E.Game, pid, raw: bytes):
    body = PP.parse_join(PP.parse_json(raw))
    if body is None:
        return 400, None
    with _lock:
        r = _room.check(body["key"], body["code"])
    if not r["ok"]:
        if r["burned"]:
            _main(lambda: _burned(r["toast"]))
        return 401, None
    res = g.join(body["name"], body["device"], addr=h.client_address[0])
    if not res.get("ok"):
        why = res.get("why", "")
        out = {"why": why}
        if res.get("msg"):
            out["msg"] = res["msg"]
        return _JOIN_STATUS.get(why, 400), out
    out = {k: res[k] for k in ("token", "pid", "name", "avatar")}
    out["party"] = g.party
    if res.get("pending"):
        out["pending"] = True
        return 202, out
    return 200, out


def _api_state(h, g: E.Game, pid: str, raw: bytes):
    since = PP.since_of(h.path)
    if not g.begin_poll(pid, PP.MAX_POLLS):
        return 429, None
    with _lock:
        _st["polls"] += 1
    try:
        view = g.wait(pid, since, PP.LONG_POLL)
    finally:
        g.end_poll(pid)
        with _lock:
            _st["polls"] -= 1
    if view is None:
        return 401, None
    return 200, view


_ANSWER_STATUS = {"closed": 409, "already": 409, "bad": 400, "gone": 403, "word": 409, "wait": 409, "done": 409,
                  "used": 409, "right": 409, "none": 409, "busy": 409, "nobody": 409, "not": 403, "limit": 409}
_SAY_WHY = ("closed", "already", "word", "wait", "done", "used", "right", "none", "busy", "nobody", "not", "limit")


def _reply(r: dict):
    """An engine result as (status, body): the engine's own fields when it worked, its reason when not."""
    if r.get("ok"):
        return 200, r
    why = r.get("why", "bad")
    body = {k: v for k, v in r.items() if k != "ok"} if why in _SAY_WHY or "score" in r else None
    return _ANSWER_STATUS.get(why, 400), body


def _api_answer(h, g: E.Game, pid: str, raw: bytes):
    body = PP.parse_answer(PP.parse_json(raw))
    if body is None:
        return 400, None
    fast = "pair" in body["payload"] or "dir" in body["payload"]
    if not _limits.answer(pid, fast):
        return 429, None
    return _reply(g.answer(pid, body["q"], body["payload"], time.monotonic()))


def _api_contest(h, g: E.Game, pid: str, raw: bytes):
    if not _limits.answer(pid):
        return 429, None
    body = PP.parse_contest(PP.parse_json(raw))
    if body is None:
        return 400, None
    return _reply(g.contest(pid, body["q"], time.monotonic()))


def _api_vote(h, g: E.Game, pid: str, raw: bytes):
    if not _limits.answer(pid):
        return 429, None
    body = PP.parse_vote(PP.parse_json(raw))
    if body is None:
        return 400, None
    return _reply(g.vote(pid, body["c"], body["yes"], time.monotonic()))


def _api_media(h, g: E.Game, pid: str, raw: bytes):
    """A picture of the current question, by its number: before the reveal only the question's own, at
    the reveal the answer's too. Never a file name or path from the phone; never sound."""
    if not _limits.picture(pid):
        return 429, None
    _, query = PP.split_target(h.path)
    q = PP.parse_media_query(query)
    if q is None:
        return 400, None
    qid, i = q
    with g.lock:
        cur = g.current()
        phase = g.phase
        p = g.players.get(pid)
        if p is None or p.status != "in" or cur is None or cur.qid != qid or phase not in E._PLAYING:
            return 404, None
        allowed = len(cur.media) if phase == "reveal" else cur.q_pics
        if i >= allowed:
            return 404, None
        name = cur.media[i]
    data, ctype = _picture(qid, i, name)
    if data is None:
        return 404, None
    h._send(200, data, ctype, cache="private, max-age=300")
    return 0, False


def _picture(qid: int, i: int, name: str):
    with _lock:
        if _cache["qid"] != qid:
            _cache.update(qid=qid, items={}, bytes=0)
        got = _cache["items"].get(i)
        folder = _st["media_dir"]
    if got is not None:
        return got
    if not folder:
        return None, ""
    from .phone_server import read_media

    data, ctype = read_media(folder, name)
    if data is None:
        return None, ""
    with _lock:
        if _cache["qid"] == qid and _cache["bytes"] + len(data) <= PP.MEDIA_CACHE_MAX:
            _cache["items"][i] = (data, ctype)
            _cache["bytes"] += len(data)
    return data, ctype


def _api_leave(h, g: E.Game, pid: str, raw: bytes):
    g.leave(pid)
    return 200, {"ok": True}


_ROUTES = {"hello": _api_hello, "join": _api_join, "state": _api_state, "answer": _api_answer, "media": _api_media,
           "leave": _api_leave, "contest": _api_contest, "vote": _api_vote}


# ====================================================================== main thread helpers
def _main(fn) -> None:
    if threading.current_thread() is threading.main_thread():
        fn()
    else:
        mw.taskman.run_on_main(fn)


def _burned(toast: bool) -> None:
    _qr_cache.update(url="", svg="")
    if toast:
        _toast(WRONG_CODES)
    _changed()


def _toast(text: str) -> None:
    try:
        from aqt.utils import tooltip

        tooltip(text, period=6000)
    except Exception:  # noqa: BLE001
        pass


# ====================================================================== start and stop (main thread)
def running() -> bool:
    return _st["server"] is not None


def candidates() -> list:
    from . import phone_net

    return phone_net.candidates()


def _choose_address(ip: str = ""):
    """The private address to listen on ({"ip", "name", "label"}), or None. (The e2e test replaces this.)"""
    return P.choose(candidates(), settings()["iface"], ip)


def _load_files() -> None:
    _files.clear()
    for path, (name, _ctype, folder) in PP.STATIC.items():
        try:
            with open(os.path.join(WEB_DIR, folder, name), "rb") as f:
                _files[path] = f.read()
        except OSError:
            pass


def open_party(ip: str = "") -> bool:
    """Start listening with a fresh game, room code and key (main thread). ip: the address chosen under
    Wrong network? (joined players are dropped: their phones show they lost the party). False with
    _st["error"] set when it can't start."""
    global _game, _room, _limits
    with _lock:
        if _st["server"] is not None and (not ip or ip == _st["ip"]):
            return True
    if _st["server"] is not None:
        _stop_server(end=False)   # (another address: phones lose this one and show they can't reach it)
    if mw.col is None:
        return False
    cfg = settings()
    pick = _choose_address(ip)
    try:
        _st["cands"] = candidates() if pick is not None and P.private_rank(pick["ip"]) >= 0 else []
    except Exception:  # noqa: BLE001
        _st["cands"] = []
    if pick is None:
        _st["error"] = NO_ADDRESS
        _changed()
        return False
    srv = None
    for port in PP.ports_to_try(cfg["port"]):
        try:
            srv = _Server((pick["ip"], port), _Handler)
            break
        except OSError:
            continue
    if srv is None:
        _st["error"] = NO_PORT
        _changed()
        return False
    _load_files()
    with _lock:
        _game = E.Game(seed=secrets.randbits(64), approve=cfg["approve"])
        _room = PP.Room()
        _limits = PP.Limits()
        _cache.update(qid=None, items={}, bytes=0)
        _pending.update(questions=None, known=frozenset())
        _qr_cache.update(url="", svg="")
        _st.update(server=srv, ip=pick["ip"], port=srv.server_address[1], iface=pick.get("name", ""), error="",
                   net_lost=False, prep="", thin=None, saved=None, pushed=-1, dirty=True)
    if not _st["deck"]:
        _st["deck"] = _default_deck(cfg)
    if cfg["iface"] != pick.get("name", "") or cfg["port"] != _st["port"]:
        try:
            _save_settings(iface=pick.get("name", ""), port=_st["port"])
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, name="lumen-party", daemon=True).start()
    _start_timers()
    _changed()
    return True


def close_party(toast: bool = True) -> None:
    """End the party (main thread): phones get "ended" (open polls have up to 1.5 s to return it), then
    the socket closes. Everything about the players is forgotten."""
    had_players = bool(_game and _game.players)
    if not _stop_server(end=True):
        return
    if toast and had_players:
        _toast(ENDED_TOAST)
    _changed()


def _stop_server(end: bool) -> bool:
    with _lock:
        srv = _st["server"]
        if srv is None:
            return False
        g = _game
        _st.update(server=None, closing=srv, closing_addr=(_st["ip"], _st["port"]), prep="", thin=None)
    _stop_timers()
    if g is not None and end:
        g.end()
    elif g is not None:   # no "ended" to hand out: polls return now and later requests are refused
        with _lock:
            _st["closing"] = None
        g.kick()

    def down() -> None:
        global _game
        stop_at = time.monotonic() + PP.DRAIN
        while time.monotonic() < stop_at:
            with _lock:
                if _st["polls"] <= 0:
                    break
            time.sleep(0.05)
        time.sleep(0.1)   # (the last replies finish writing)
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:  # noqa: BLE001
            pass
        with _lock:
            if _st["closing"] is srv:
                _st["closing"] = None
            if _game is g and _st["server"] is None and _st["closing"] is None:
                _game = None   # names and answers are forgotten when the party ends (the privacy note says so)

    threading.Thread(target=down, name="lumen-party-stop", daemon=True).start()
    with _lock:
        _st.update(ip="", port=0)
        _pending.update(questions=None, known=frozenset())
        _cache.update(qid=None, items={}, bytes=0)
    return True


def _default_deck(cfg: dict) -> int:
    try:
        did = int(cfg.get("last_deck") or 0)
        if did and mw.col.decks.get(did, default=False) and not mw.col.decks.is_filtered(did):
            return did
        cur = int(mw.col.decks.get_current_id())
        return 0 if mw.col.decks.is_filtered(cur) else cur
    except Exception:  # noqa: BLE001
        return 0


# ---------------------------------------------------------------------- the clock (main thread)
def _start_timers() -> None:
    from aqt.qt import QTimer

    _stop_timers()
    t = QTimer(mw)
    t.timeout.connect(_tick)
    t.start(100)
    _timers["tick"] = t


def _stop_timers() -> None:
    t = _timers.pop("tick", None)
    if t is not None:
        try:
            t.stop()
            t.deleteLater()
        except RuntimeError:
            pass


def _tick() -> None:
    g = _game
    if _st["server"] is None or g is None:
        return
    try:
        g.tick(time.monotonic())
    except Exception as e:  # noqa: BLE001
        _log(f"tick failed ({type(e).__name__})")
    now = time.monotonic()
    if now - _st["addr_at"] >= 5.0:
        _st["addr_at"] = now
        _check_address()
    if g.hver != _st["pushed"] or _st["dirty"]:
        _st["pushed"], _st["dirty"] = g.hver, False
        _notify()


def _check_address() -> None:
    """Every 5 s: is the address still there? If not, a banner; phones reconnect when it's back."""
    ip = _st["ip"]
    if not ip or P.private_rank(ip) < 0:   # (127.0.0.1 in the e2e test: nothing to watch)
        return
    try:
        cands = candidates()
    except Exception:  # noqa: BLE001
        return
    _st["cands"] = cands
    lost = not any(c["ip"] == ip for c in cands)
    if lost != _st["net_lost"]:
        _st["net_lost"] = lost
        _changed()


# ====================================================================== what the window shows
def listen(fn) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


def unlisten(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def _notify() -> None:
    for fn in list(_listeners):
        try:
            fn()
        except Exception as e:  # noqa: BLE001
            _log(f"window update failed ({type(e).__name__})")


def _changed() -> None:
    """Something outside the game changed: redraw on the next tick (or now, when there's no tick)."""
    _st["dirty"] = True
    if _st["server"] is None:
        _main(_notify)


def url() -> str:
    return PP.party_url(_st["ip"], _st["port"]) if running() else ""


def _qr(link: str) -> str:
    if _qr_cache["url"] == link:
        return _qr_cache["svg"]
    from . import qr

    try:
        svg = qr.svg(link, module=6, quiet=4, label="QR code to join the party")
    except Exception as e:  # noqa: BLE001
        _log(f"QR failed ({type(e).__name__})")
        svg = ""
    _qr_cache.update(url=link, svg=svg)
    return svg


def view() -> dict:
    """Everything the Party window shows (main thread). It has the answers, so it never leaves Anki."""
    cfg = settings()
    on = running()
    out = {"on": on, "error": _st["error"], "firewall_told": cfg["firewall_told"] or _phone_told(),
           "settings": {"rounds": cfg["rounds"], "pace": cfg["pace"], "include_new": cfg["include_new"],
                        "approve": cfg["approve"], "deck": _st["deck"], "deckName": _deck_name(_st["deck"]),
                        "mode": cfg["mode"], "race_rounds": cfg["race_rounds"], "arcade_rounds": cfg["arcade_rounds"],
                        "arcade_game": cfg["arcade_game"]},
           "modes": {k: dict(v, rounds=list(v["rounds"])) for k, v in PG.MODES.items()}, "arcadeNames": PG.ARCADE_NAMES,
           "colors": PG.COLORS, "voteSecs": E.VOTE_SECS,
           "times": E.TIMES, "ready": E.READY, "maxPlayers": E.MAX_PLAYERS, "privacy": PRIVACY, "firewall": FIREWALL,
           "netLost": NET_LOST if _st["net_lost"] else "", "prep": _st["prep"], "thin": _st["thin"],
           "saved": _st["saved"], "cands": [], "url": "", "host": "", "qr": "", "code": "", "codeLabel": "",
           "game": None}
    if not on or _game is None:
        return out
    with _lock:
        code, key = _room.code, _room.key
    out["host"] = f"{_st['ip']}:{_st['port']}"
    out["url"] = url().rstrip("/")
    out["qr"] = _qr(PP.party_url(_st["ip"], _st["port"], key))
    out["code"] = PP.format_code(code)
    out["codeLabel"] = PP.spoken_code(code)
    cands = _st["cands"]
    if len(cands) > 1:
        out["cands"] = [{"ip": c["ip"], "label": c["label"], "on": c["ip"] == _st["ip"]} for c in cands]
    out["game"] = _game.host_view(time.monotonic())
    return out


def _phone_told() -> bool:
    try:
        from .util import conf

        return bool((conf().get("phone") or {}).get("firewall_told"))
    except Exception:  # noqa: BLE001
        return False


def _deck_name(did: int) -> str:
    if not did or mw.col is None:
        return ""
    try:
        return mw.col.decks.name(did)
    except Exception:  # noqa: BLE001
        return ""


def set_firewall_told() -> None:
    _save_settings(firewall_told=True)


def set_option(name: str, value) -> None:
    """rounds (the chosen game's own choices), pace (quick/normal/relaxed), include_new, approve (bool), deck (id),
    mode (quiz/clozle/match/arcade/arena), game (an arcade game, or mix)."""
    if name == "rounds":
        try:
            v = int(value)
        except (TypeError, ValueError):
            return
        mode = settings()["mode"]
        if v in PG.mode_rounds(mode):
            key = "race_rounds" if mode in ("clozle", "match") else "arcade_rounds" if mode in ("arcade", "arena") else "rounds"
            _save_settings(**{key: v})
    elif name == "mode" and value in PG.MODES:
        _save_settings(mode=value)
        _st["thin"] = None
    elif name == "game" and value in PP.ARCADE_GAMES:
        _save_settings(arcade_game=value)
    elif name == "pace" and value in PP.PACES:
        _save_settings(pace=value)
    elif name == "include_new":
        _save_settings(include_new=bool(value) and value not in ("0", "false"))
    elif name == "approve":
        on = bool(value) and value not in ("0", "false")
        _save_settings(approve=on)
        if _game is not None:
            _game.set_approve(on)
    elif name == "deck":
        try:
            did = int(value)
        except (TypeError, ValueError):
            return
        if mw.col is not None and did and mw.col.decks.get(did, default=False) and not mw.col.decks.is_filtered(did):
            _st["deck"] = did
            _save_settings(last_deck=did)
    _changed()


def choose_address(ip: str) -> bool:
    """Wrong network?: listen on another address. A new room code and key; joined players are dropped."""
    if not ip or ip == _st["ip"]:
        return True
    return open_party(ip)


# ====================================================================== the game (main thread)
def start_game() -> bool:
    """Start pressed: read the cards in the background (Arcade battle and Snake arena need none), then show the
    first question, with a gentle note when the deck is small. Only a deck with no cards that work stops it
    (the sheet). False when it can't start now (nobody here, too many for the game, no deck, already busy)."""
    from aqt.operations import QueryOp

    g = _game
    if g is None or not running() or _st["prep"] or mw.col is None:
        return False
    cfg = settings()
    mode = cfg["mode"]
    with g.lock:
        n = len(g._in())
        if g.phase != "lobby" or not n or PP.over_cap(mode, n):
            return False
    did = _st["deck"]
    needs_deck = mode not in ("arcade", "arena")
    if needs_deck and (not did or not _deck_name(did)):
        return False
    if not g.prepare(PG.MODES.get(mode, PG.MODES["quiz"])["cap"]):
        return False
    _st.update(prep="busy", thin=None, saved=None)
    _changed()
    seed = secrets.randbits(64)
    avoid = frozenset(g.played)
    rounds = PP.rounds_for(cfg)

    def op(col):
        from . import party_cards

        return party_cards.prepare(col, did, cfg["include_new"], rounds, seed, avoid, mode, cfg["arcade_game"])

    def done(res: dict) -> None:
        _st["prep"] = ""
        if _game is not g or not running():
            return
        _st["media_dir"] = res.get("media_dir") or ""
        thin = PP.thin_report(res["report"], res["deck"], mode)
        if thin is None:
            note = PP.thin_note(res["report"], res["deck"], mode)
            g.start(res["questions"], cfg["pace"], res["known"], time.monotonic(), mode=mode, note=note)
        else:
            g.unprepare()
            _st["thin"] = thin
        _changed()

    def failed(err) -> None:
        _st["prep"] = ""
        _log(f"couldn't read the cards ({type(err).__name__})")
        if _game is g:
            g.unprepare()
            _st["thin"] = {"playable": False, "usable": 0, "deck": _deck_name(did), "details": "",
                           "title": "Lumen couldn't read the cards in that deck.", "hint": "Try again, or pick another deck."}
        _changed()

    QueryOp(parent=mw, op=op, success=done).failure(failed).run_in_background()
    return True


def play_thin() -> bool:
    """(Kept for an older window: a thin deck now plays at once, so there is nothing waiting.)"""
    return False


def quiz_instead() -> bool:
    """The sheet's Play the Quiz instead (Clozle or Match couldn't use this deck)."""
    _save_settings(mode="quiz")
    _st["thin"] = None
    if _game is not None:
        _game.unprepare()
    _changed()
    return start_game()


def cancel_thin() -> None:
    """The sheet's Pick another deck, or OK."""
    _pending.update(questions=None, known=frozenset())
    _st["thin"] = None
    if _game is not None:
        _game.unprepare()
    _changed()


def next_question() -> bool:
    g = _game
    if g is None:
        return False
    with _lock:
        _cache.update(qid=None, items={}, bytes=0)
    return g.next(time.monotonic())


def close_votes() -> int:
    return _game.close_votes(time.monotonic()) if _game is not None else 0


def count_it(norm_text: str) -> int:
    return _game.count_it(norm_text) if _game is not None else 0


def remove(pid: str) -> bool:
    return bool(_game and _game.remove(pid))


def approve(pid: str) -> bool:
    return bool(_game and _game.approve_player(pid))


def deny(pid: str) -> bool:
    return bool(_game and _game.deny(pid))


def play_again() -> bool:
    _st.update(saved=None, thin=None)
    ok = bool(_game and _game.play_again())
    _changed()
    return ok


def save_missed(parent=None) -> bool:
    """Final screen: Save missed cards as a filtered deck (one undo step). The window shows the result
    from view()["saved"]: {"name", "k", "n"} or {"error"}."""
    g = _game
    if g is None or g.phase != "final" or _st["saved"]:
        return False
    cids = g.missed_cids()
    if not cids:
        return False
    from . import party_cards

    _st["saved"] = {"busy": True}

    def done(res: dict) -> None:
        _st["saved"] = res
        _changed()

    if not party_cards.save_missed(parent or mw, cids, done):
        _st["saved"] = None
        return False
    _changed()
    return True


# ====================================================================== setup
def _on_profile_close() -> None:
    close_party(toast=False)


def _at_exit() -> None:
    for k in ("server", "closing"):
        srv = _st.get(k)
        if srv is not None:
            try:
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass


_set_up = False


def setup() -> None:
    """Registers hooks only: nothing listens until the Party window opens a party."""
    global _set_up
    if _set_up:
        return
    _set_up = True
    gui_hooks.profile_will_close.append(_on_profile_close)
    atexit.register(_at_exit)
