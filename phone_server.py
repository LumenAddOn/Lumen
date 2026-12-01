"""Phone remote: control Anki from a phone's browser on the same Wi-Fi.

Off until you turn it on (Tools, Lumen, Phone remote), never started when Anki opens. While it's on, a
small web server listens on ONE private IPv4 address of this computer (192.168.x.x, 10.x.x.x or
172.16 to 31.x.x), on port 28480 or the next free one up to 28489. Never 0.0.0.0, never IPv6, never
Lumen MCP's ports (28462 to 28471, 127.0.0.1 only) or AnkiConnect's 8765.

The phone scans a QR code that carries a one-time secret after the # (never sent over the network),
proves it knows it, and from then on signs every request (phone_proto.py). It can only show the answer,
answer, undo, start studying, go back and replay audio, all through remote_actions.run(), so an answer
from the phone is an ordinary review to Anki and every add-on. It can also list the decks (names and due
counts) and open one to study, and, with Show the card on my phone on, fetch the pictures on the card on
screen (only those, by number, never a path). It turns itself off after 15 minutes
without the phone (Turn off after), when the profile closes and when Anki quits.

Threads: HTTP threads never touch Qt or the collection. Commands run on the main thread
(mw.taskman.run_on_main) with a 3 second wait. The state the phone sees is computed on the main
thread whenever something changes and handed to waiting long polls through phone_proto.StateBox.

Ideas from Ankimote, Anki Clicker and Notosaurus (credited in THIRD_PARTY_NOTICES.md); no code from them.
"""

from __future__ import annotations

import atexit
import json
import os
import re
import secrets
import socket
import socketserver
import threading
import time
import unicodedata
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aqt import gui_hooks, mw

from . import phone_net
from . import phone_proto as P
from . import remote_actions
from .util import WEB, conf, script_json, set_conf

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
PAGE_DIR = os.path.join(ADDON_DIR, "web", "phone")
ANKICONNECT = "2055492159"

NO_ADDRESS = ("Lumen couldn't find a home or office network on this computer, so the phone remote stays off. "
              "Connect to Wi-Fi, or turn on your phone's hotspot and join it from this computer.")
NO_PORT = ("Ports 28480 to 28489 are all in use on this computer, so the phone remote can't start. "
           "Close other remote apps and try again.")
WRONG_CODES = "Someone on this network tried a wrong code, so Lumen made a new one."
NET_CHANGED = "Your network changed, so the phone remote has a new code. Scan again."

_lock = threading.RLock()
_st: dict = {
    "server": None, "ip": "", "port": 0, "iface": "", "error": "", "started": 0.0, "activity": 0.0,
    "dialog": False, "asking": False, "stopping": False, "review_start": 0,
    "dialog_joined": 0,   # phones that connected since the Phone remote window opened
    "phone_study": 0.0,   # when a phone last started studying (chose a deck, or Start on the study page)
}
_pair: P.Pairing = P.Pairing()
_box = P.StateBox()
_limits = P.Limits()
_files: dict = {}
_media: dict = {"cid": None, "files": [], "dir": ""}   # the current card's pictures (main thread writes)
_sizes: dict = {}          # picture sizes from the files' first bytes: (path, mtime, size) -> [w, h] or None
_handles: dict = {}        # short handle shown in Anki's page -> sid (sids never go into a page)
_listeners: list = []      # the Phone remote window, told when anything changes
_timers: dict = {}


def _log(text: str) -> None:
    print(f"Lumen phone remote: {text}"[:400])


def settings() -> dict:
    return P.settings(conf().get("phone"))


def _save_settings(**changes) -> dict:
    s = settings()
    s.update(changes)
    set_conf(phone=s)
    return s


def _card_reset_once() -> None:
    """Once per install (spec: Lumen 1.1.0): Show the card starts off; the marker keeps it from happening again."""
    fresh = P.card_reset_once(conf().get("phone"))
    if fresh is not None:
        set_conf(phone=fresh)


# ====================================================================== remembered phones (vault)
def _remembered_path() -> str:
    from . import vault

    base = vault.test_dir() or os.path.join(ADDON_DIR, "user_files")
    return os.path.join(base, "phone", "remembered")


def _load_remembered() -> dict:
    from . import vault

    try:
        return P.clean_remembered(vault.read(_remembered_path()), time.time())
    except Exception:  # noqa: BLE001
        return {}


def _save_remembered(phones: dict) -> None:
    from . import vault

    try:
        vault.write(_remembered_path(), {"phones": phones})
    except Exception as e:  # noqa: BLE001
        _log(f"couldn't save remembered phones ({type(e).__name__})")


def remembered_count() -> int:
    return len(_pair.remembered) if running() else len(_load_remembered())


def forget_all_phones() -> None:
    """Forget every remembered phone (they need the code again). Connected phones stay connected."""
    _pair.forget_all()
    _save_remembered({})
    _changed()


# ====================================================================== the HTTP server
class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False
    allow_reuse_port = False
    request_queue_size = 16

    def __init__(self, addr, handler) -> None:
        self.slots = threading.BoundedSemaphore(P.MAX_CONNECTIONS)
        super().__init__(addr, handler)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: no other program may bind this port too
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        elif os.name == "posix":
            # Turning it back on right after a stop must get the same port (a Home Screen icon points at it),
            # but connections closed a moment ago linger in TIME_WAIT and would block the bind. SO_REUSEADDR
            # only lifts that: Linux and macOS still refuse a second listener on this address and port
            # (that needs SO_REUSEPORT, which stays off).
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        socketserver.TCPServer.server_bind(self)   # (HTTPServer's looks up host names, which can stall)
        self.server_name, self.server_port = self.server_address[:2]

    def process_request(self, request, client_address) -> None:
        # at most 16 connections at once: over that, the socket is closed at once (no thread is started)
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:  # noqa: BLE001
            self.slots.release()
            self.shutdown_request(request)

    def process_request_thread(self, request, client_address) -> None:
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()

    def handle_error(self, request, client_address) -> None:
        pass   # a phone dropping a connection is normal; never print secrets or tracebacks


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = P.SOCKET_TIMEOUT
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
        for k, v in P.HEADERS.items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if data:
            self.wfile.write(data)

    def _fail(self, status: int) -> None:
        self.close_connection = True
        self._send(status)

    def _serve(self) -> None:
        try:
            srv = self.server
            with _lock:
                live = _st["server"] is srv and not _st["stopping"]
                ip, port = _st["ip"], _st["port"]
            if not live:
                return self._fail(503)
            status, route = P.check_request(self.command, self.path, self.headers, ip, port)
            if status:
                return self._fail(status)
            if route.startswith("static:"):
                name, ctype = P.STATIC[route[7:]]
                data = _files.get(name)
                if data is None:
                    return self._fail(404)
                return self._send(200, data, ctype, cache="no-cache")
            if not _limits.allow(route, self.client_address[0]):
                return self._fail(429)
            n = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(n) if n else b""
            if len(raw) != n:
                return self._fail(400)
            fn = _ROUTES[route]
            status, body = fn(self, raw)
            if body is False:
                return   # (the handler sent its own reply: a picture)
            if body is None:
                return self._fail(status)
            self._send(status, body)
        except Exception as e:  # noqa: BLE001
            _log(f"request failed ({type(e).__name__})")
            try:
                self._fail(500)
            except Exception:  # noqa: BLE001
                pass

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _serve


# ====================================================================== API
def _api_hello(h, raw: bytes):
    return 200, {"c": _pair.hello()}


def _device(body: dict) -> str:
    d = body.get("device")
    return d if isinstance(d, str) and re.fullmatch(r"[0-9a-f]{32}", d) else ""


def _api_pair(h, raw: bytes):
    body = P.parse_json(raw)
    if body is None or not _device(body):
        return 400, None
    r = _pair.check_pair(body.get("c"), body.get("proof"))
    if not r["ok"]:
        if r.get("burned"):
            _main(lambda: _burned(bool(r.get("toast"))))
        return 401, None
    return _open(h, body, r["secret"], body["c"], P.label_for(h.headers.get("User-Agent"), body.get("label")), "")


def _api_resume(h, raw: bytes):
    body = P.parse_json(raw)
    if body is None or not _device(body):
        return 400, None
    r = _pair.check_resume(body.get("c"), body.get("sid"), body.get("proof"))
    if not r["ok"]:
        return 401, None
    return _open(h, body, r["key"], body["c"], r["label"], body["sid"])


def _open(h, body: dict, secret, c: str, label: str, rsid: str):
    device = _device(body)
    if _pair.needs_approval(device):
        if not _ask_third(label):
            return 403, None
    s = _pair.open_session(secret, c, device, label, rsid)
    handle = secrets.token_hex(4)
    with _lock:
        _handles[handle] = s.sid
        _st["activity"] = time.time()
    _main(lambda: _connected(label, handle))
    return 200, {"sid": s.sid}


def _api_state(h, raw: bytes):
    s = _pair.verify("GET", h.path, h.headers, raw)
    if s is None:
        return 401, None
    _, query = P.split_target(h.path)
    since = int(query[6:]) if query.startswith("since=") else None
    with _pair.lock:
        if s.polls >= P.MAX_POLLS:
            return 429, None
        s.polls += 1
    try:
        seq, state = _box.wait(since)
    finally:
        with _pair.lock:
            s.polls -= 1
            s.seen = time.time()   # a phone holding a poll open is a phone that's there
    with _lock:
        stopping = _st["stopping"] or _st["server"] is not h.server
    if stopping:
        return 200, {"seq": seq, "mode": "off"}
    if _pair.sessions.get(s.sid) is not s:   # disconnected from Anki meanwhile
        return 401, None
    out = dict(state)
    out["seq"] = seq
    return 200, out


def _api_cmd(h, raw: bytes):
    s = _pair.verify("POST", h.path, h.headers, raw)
    if s is None:
        return 401, None
    if not s.bucket.take():
        return 429, None
    cmd = P.parse_cmd(P.parse_json(raw))
    if cmd is None:
        return 400, None
    with _lock:
        _st["activity"] = time.time()
    if cmd["cmd"] == "remember":
        phones = _pair.remember(s)
        _save_remembered(phones)
        _main(_changed)
        return 200, {"ok": True, "why": ""}
    if cmd["cmd"] == "forget":
        phones = _pair.forget_phone(s)
        _save_remembered(phones)
        _main(_changed)
        return 200, {"ok": True, "why": ""}
    action = remote_actions.phone_action(cmd["cmd"], cmd["ease"])
    if action is None:
        return 400, None
    ok, res = _on_main_wait(lambda: _run(action, cmd, s.sid), 3.0)
    if not ok:
        return 200, {"ok": False, "why": "busy", "state": dict(_box.state)}
    return 200, res


def _api_decks(h, raw: bytes):
    s = _pair.verify("GET", h.path, h.headers, raw)
    if s is None:
        return 401, None
    if not s.bucket.take():
        return 429, None
    ok, res = _on_main_wait(_deck_list, 3.0)
    if not ok or res is None:
        return 200, {"ok": False, "why": "busy", "decks": []}
    return 200, res


def _api_deck(h, raw: bytes):
    s = _pair.verify("POST", h.path, h.headers, raw)
    if s is None:
        return 401, None
    if not s.bucket.take():
        return 429, None
    body = P.parse_deck(P.parse_json(raw))
    if body is None:
        return 400, None
    with _lock:
        _st["activity"] = time.time()
    ok, res = _on_main_wait(lambda: _choose_deck(body["did"]), 3.0)
    if not ok:
        return 200, {"ok": False, "why": "busy", "state": dict(_box.state)}
    return 200, res


def _api_media(h, raw: bytes):
    """One picture on the card the phone shows: signed, from the current card only, by its number."""
    s = _pair.verify("GET", h.path, h.headers, raw)
    if s is None:
        return 401, None
    if not s.media.take():
        return 429, None
    _, query = P.split_target(h.path)
    q = P.parse_media_query(query)
    if q is None:
        return 400, None
    cid, i = q
    with _lock:
        cur_cid, files, folder = _media["cid"], list(_media["files"]), _media["dir"]
    if not settings()["show_card"] or not cur_cid or cid != cur_cid or i >= len(files) or not folder:
        return 404, None
    data, ctype = read_media(folder, files[i])
    if data is None:
        return 404, None
    h._send(200, data, ctype)
    return 0, False


def _media_path(folder: str, name: str) -> str:
    """The picture's real path, or "": a plain file name only, right inside the folder (no links out of it)."""
    if P.media_name(name) != name:
        return ""
    try:
        base = os.path.realpath(folder)
        path = os.path.realpath(os.path.join(base, name))
        if os.path.dirname(path) != base or not os.path.isfile(path):
            return ""
    except (OSError, ValueError):
        return ""
    return path


def read_media(folder: str, name: str):
    """(bytes, content type) for a picture in the media folder, or (None, ""): a plain file name only, the
    real path right inside the folder (no links out of it), a picture type that matches its first bytes,
    at most 5 MB."""
    path = _media_path(folder, name)
    if not path:
        return None, ""
    try:
        if os.path.getsize(path) > P.MEDIA_MAX:
            return None, ""
        with open(path, "rb") as f:
            data = f.read(P.MEDIA_MAX + 1)
    except OSError:
        return None, ""
    ext = name.rsplit(".", 1)[-1].lower()
    if len(data) > P.MEDIA_MAX or not P.sniff_image(data, ext):
        return None, ""
    return data, P.IMG_TYPES[ext]


def picture_sizes(folder: str, names: list) -> list:
    """[w, h] (or None) for each picture, from its first bytes, remembered while the file stays the same."""
    out = []
    for name in names:
        path = _media_path(folder, name) if folder else ""
        size = None
        if path:
            try:
                stt = os.stat(path)
                key = (path, stt.st_mtime_ns, stt.st_size)
                if key in _sizes:
                    size = _sizes[key]
                else:
                    with open(path, "rb") as f:
                        head = f.read(262144)   # (a JPEG's size can sit behind a large EXIF block)
                    ext = name.rsplit(".", 1)[-1].lower()
                    size = P.image_size(head) if P.sniff_image(head, ext) else None
                    if len(_sizes) > 256:
                        _sizes.clear()
                    _sizes[key] = size
            except OSError:
                size = None
        out.append(size)
    return out


_ROUTES = {"hello": _api_hello, "pair": _api_pair, "resume": _api_resume, "state": _api_state, "cmd": _api_cmd,
           "decks": _api_decks, "deck": _api_deck, "media": _api_media}


def _tree_dict(node) -> dict:
    return {"id": getattr(node, "deck_id", 0), "name": getattr(node, "name", ""), "new": getattr(node, "new_count", 0),
            "learn": getattr(node, "learn_count", 0), "review": getattr(node, "review_count", 0),
            "collapsed": getattr(node, "collapsed", False), "children": [_tree_dict(c) for c in getattr(node, "children", [])]}


def _deck_list() -> dict:
    """Main thread: the deck tree as names and due counts."""
    if mw.col is None:
        return {"ok": False, "why": "not_now", "decks": []}
    tree = mw.col.sched.deck_due_tree()
    try:
        current = int(mw.col.decks.get_current_id())
    except Exception:  # noqa: BLE001
        current = 0
    return {"ok": True, "why": "", "decks": P.deck_rows(_tree_dict(tree)), "current": current}


def _choose_deck(did: int) -> dict:
    """Main thread: study `did` on the computer (its reviews when it has cards due, else its study page).
    Refused while a dialog is open, the same as every other remote command."""
    ctx = remote_actions.context()
    why = ""
    if ctx.get("modal"):
        why = "modal"
    elif mw.col is None or not mw.col.decks.get(did, default=False):
        why = "not_now"
    if why:
        return {"ok": False, "why": why, "state": _refresh_now()}
    try:
        mw.col.decks.select(did)
        counts = list(mw.col.sched.counts())[:3]
        if sum(counts) > 0:
            start = getattr(mw.col, "startTimebox", None)
            if callable(start):
                start()
            _st["phone_study"] = time.time()
            mw.moveToState("review")
        else:
            mw.moveToState("overview")
    except Exception as e:  # noqa: BLE001
        _log(f"deck switch failed ({type(e).__name__})")
        return {"ok": False, "why": "busy", "state": _refresh_now()}
    return {"ok": True, "why": "", "state": _refresh_now()}


def _run(action: str, cmd: dict, sid: str) -> dict:
    """Main thread: the command through remote_actions, then the fresh state."""
    if action == "start":
        _st["phone_study"] = time.time()   # (the study page's Start runs in the page: the review comes a moment later)
    r = remote_actions.run(action, "phone", cmd["cid"], cmd_id=f"{sid[:12]}:{cmd['id']}")
    why = remote_actions.phone_why(r.get("why") or "")
    st = _refresh_now()
    return {"ok": bool(r.get("ok")), "why": why, "state": st}


# ====================================================================== main thread helpers
def _main(fn) -> None:
    if threading.current_thread() is threading.main_thread():
        fn()
    else:
        mw.taskman.run_on_main(fn)


def _on_main_wait(fn, timeout: float):
    """From an HTTP thread: run fn on the main thread and wait for it. (False, None) after the timeout,
    and then it won't run at all if the main thread gets to it later."""
    box: dict = {}
    ev = threading.Event()

    def go() -> None:
        if box.get("cancelled"):
            return
        box["started"] = True
        try:
            box["v"] = (True, fn())
        except Exception as e:  # noqa: BLE001
            _log(f"command failed ({type(e).__name__})")
            box["v"] = (False, None)
        ev.set()

    mw.taskman.run_on_main(go)
    if not ev.wait(timeout):
        box["cancelled"] = True
        if box.get("started"):   # it started just now: let it finish
            ev.wait(2.0)
            return box.get("v", (False, None))
        return False, None
    return box["v"]


def _ask_third(label: str) -> bool:
    """A third phone: ask in Anki (Deny is the default, and it denies itself after 30 seconds)."""
    with _lock:
        if _st["asking"]:
            return False
        _st["asking"] = True
    ev = threading.Event()
    res = {"allow": False}

    def show() -> None:
        from aqt.qt import QMessageBox, QTimer

        box = QMessageBox(mw)
        box.setWindowTitle("Phone remote")
        box.setIcon(QMessageBox.Icon.Question)
        box.setTextFormat(_rich())
        box.setText(f"Another phone wants to connect: <b>{_esc(label)}</b>. Allow it?")
        deny = box.addButton("Deny", QMessageBox.ButtonRole.RejectRole)
        allow = box.addButton("Allow", QMessageBox.ButtonRole.AcceptRole)
        box.setDefaultButton(deny)
        box.setEscapeButton(deny)
        deny.setFocus()

        def done(*_a) -> None:
            res["allow"] = box.clickedButton() is allow
            ev.set()

        box.finished.connect(done)
        QTimer.singleShot(30000, lambda: (not ev.is_set()) and box.done(0))
        box.open()

    try:
        mw.taskman.run_on_main(show)
        ev.wait(33)
        return bool(res["allow"])
    finally:
        with _lock:
            _st["asking"] = False


def _rich():
    from aqt.qt import Qt

    return Qt.TextFormat.RichText


def _esc(s: str) -> str:
    import html

    return html.escape(str(s))


# ====================================================================== the state the phone sees (main thread)
_BIDI = re.compile(r"[⁦-⁩‎‏‪-‮]")


def _clean_label(s) -> str:
    s = _BIDI.sub("", str(s or ""))
    return "".join(ch for ch in s if unicodedata.category(ch)[0] != "C").strip()


def _snapshot() -> dict:
    with _lock:
        live = _st["server"] is not None and not _st["stopping"]
    if not live:
        _set_media(None, [])
        return {"mode": "off"}
    try:
        ctx = remote_actions.context()
    except Exception:  # noqa: BLE001
        ctx = remote_actions.blank_context()
    show = settings()["show_card"]
    extra: dict = {}
    card = None
    try:
        if ctx.get("state") == "review" and not ctx.get("finale") and not ctx.get("game"):
            rv = mw.reviewer
            v3 = getattr(rv, "_v3", None)
            if v3 is not None:
                try:
                    _idx, counts = v3.counts()
                    extra["progress"] = {"done": _done_today(), "left": int(sum(counts))}
                except Exception:  # noqa: BLE001
                    pass
                try:
                    labels = mw.col.sched.describe_next_states(v3.states)
                    extra["labels"] = [_clean_label(x) for x in labels]
                except Exception:  # noqa: BLE001
                    pass
            card = getattr(rv, "card", None)
            if card is not None:
                try:
                    extra["deck"] = mw.col.decks.name(card.current_deck_id())
                except Exception:  # noqa: BLE001
                    pass
                answer = ctx.get("side") == "answer"
                try:   # what Replay would play: Anki's own replay_audio() rules
                    tags = card.question_av_tags() if not answer else list(card.answer_av_tags())
                    if answer and not tags and card.replay_question_audio_on_answer_side():
                        tags = card.question_av_tags()
                    extra["audio"] = bool(tags)
                except Exception:  # noqa: BLE001
                    pass
                if show:
                    extra["q"] = card.question()
                    if answer:
                        extra["a"] = card.answer()
                    extra["noise"] = _card_noise(card)
        elif ctx.get("state") == "overview":
            try:
                extra["deck"] = mw.col.decks.current()["name"]
            except Exception:  # noqa: BLE001
                pass
            try:
                extra["due"] = list(mw.col.sched.counts())[:3]
            except Exception:  # noqa: BLE001
                pass
    except Exception as e:  # noqa: BLE001
        _log(f"couldn't read the card ({type(e).__name__})")
    files: list = []
    st = P.shape_state(ctx, extra, show, media_out=files)
    _set_media(st.get("cid") if "card" in st else None, files)
    if files and "card" in st:
        with _lock:
            folder = _media["dir"]
        st["card"]["sz"] = picture_sizes(folder, files)
    return st


def _card_noise(card) -> dict:
    """The card's tags and deck paths, when its template prints them ({{Tags}}, {{Deck}}, AnKing's tag panel): they
    put folder paths on the card, which the phone leaves out (phone_proto.clean_html). The note's fields come too:
    text that is in them is the card's own (a cloze answer made of tag words), never left out."""
    out: dict = {"tags": [], "decks": [], "fields": []}
    try:
        tm = card.template()
        tmpl = str(tm.get("qfmt") or "") + str(tm.get("afmt") or "")
    except Exception:  # noqa: BLE001
        tmpl = None   # (unknown: it may print either)
    try:
        note = card.note()
        out["fields"] = [str(f) for f in note.fields][:64]
        if tmpl is None or P.prints_field(tmpl, "Tags"):
            out["tags"] = [str(x) for x in note.tags][:60]
    except Exception:  # noqa: BLE001
        pass
    if tmpl is None or P.prints_field(tmpl, "Deck", "Subdeck"):
        for did in {getattr(card, "did", 0), getattr(card, "odid", 0), _current_did(card)}:
            if did:
                try:
                    out["decks"].append(mw.col.decks.name(did))
                except Exception:  # noqa: BLE001
                    pass
    return out


def _current_did(card) -> int:
    try:
        return int(card.current_deck_id())
    except Exception:  # noqa: BLE001
        return 0


def _set_media(cid, files: list) -> None:
    """The pictures the phone may fetch: only the ones on the card it is showing right now."""
    folder = ""
    if cid and files:
        try:
            folder = mw.col.media.dir()
        except Exception:  # noqa: BLE001
            folder = ""
    with _lock:
        _media.update(cid=cid if folder else None, files=list(files) if folder else [], dir=folder)


def _done_today() -> int:
    start = _st.get("review_start") or 0
    if not start:
        return 0
    try:
        return int(mw.col.db.scalar("select count() from revlog where id > ? and ease > 0", start) or 0)
    except Exception:  # noqa: BLE001
        return 0


def _refresh_now() -> dict:
    st = _snapshot()
    _box.set(st)
    return st


def _refresh(*_a) -> None:
    """Something changed: recompute the state soon (several hooks in a row become one read)."""
    if _st["server"] is None or _timers.get("soon"):
        return
    from aqt.qt import QTimer

    _timers["soon"] = True

    def go() -> None:
        _timers["soon"] = False
        if _st["server"] is not None:
            try:
                _refresh_now()
            except Exception as e:  # noqa: BLE001
                _log(f"state failed ({type(e).__name__})")

    QTimer.singleShot(40, go)


def _on_state_will_change(new_state: str, old_state: str) -> None:
    if new_state == "review" and old_state != "review":
        _st["review_start"] = int(time.time() * 1000)


def _on_state_did_change(new_state: str, old_state: str) -> None:
    _refresh()
    if running():
        _pill_update()
    if new_state != "review":
        return
    # a review starts: from the phone (it chose a deck or pressed Start a moment ago), or on the computer (the
    # phone's empty screen says "or open one in Anki"). Either way the phone that just joined is ready, so the
    # window steps aside. Review to review (the phone switching decks mid-review) counts only from the phone.
    by_phone = time.time() - _st["phone_study"] < 6
    if by_phone or old_state != "review":
        _st["phone_study"] = 0.0
        _study_started(by_phone)


def window_done(joined: int, dialog: bool, pairing: bool) -> bool:
    """Studying just started: may the Phone remote window close by itself? Only when it was open to
    connect a phone and one did (joined since it opened), and no other phone is part way through joining
    (pairing). A window opened while a phone was already connected stays: it's open for something else
    (another phone, a setting)."""
    return bool(dialog and joined > 0 and not pairing)


def study_note(by_phone: bool) -> str:
    """The pill's note as the window steps aside."""
    first = "Studying from your phone." if by_phone else "Your phone is ready."
    return first + " The green dot brings the Phone remote window back."


def _study_started(by_phone: bool) -> None:
    # (a phone on the code screen asks for a challenge every 25 s while the code is in use: web/phone/phone.js joining)
    if not window_done(_st["dialog_joined"], _st["dialog"], _pair.pending(30)):
        return
    from aqt.qt import QTimer

    def go() -> None:
        from . import phone_dialog

        if mw.state == "review" and phone_dialog.auto_close():
            _toast(study_note(by_phone))

    QTimer.singleShot(350, go)   # the review is on screen first, then the window steps aside


# ====================================================================== start and stop (main thread)
def running() -> bool:
    return _st["server"] is not None


is_running = running   # (the name Customize > Remote asks for: remote_input._phone_on)


def _load_files() -> None:
    _files.clear()
    for name, _ctype in P.STATIC.values():
        try:
            with open(os.path.join(PAGE_DIR, name), "rb") as f:
                _files[name] = f.read()
        except OSError:
            pass


def candidates() -> list:
    return phone_net.candidates()


def start(ip: str = "") -> bool:
    """Turn the remote on (main thread). ip: the address chosen under Wrong network?. False with
    _st["error"] set when it can't start."""
    with _lock:
        if _st["server"] is not None and (not ip or ip == _st["ip"]):
            return True
    if _st["server"] is not None:
        stop(quiet=True)
    if mw.col is None:
        return False
    cfg = settings()
    override = _test_address()
    cands = [override] if override else candidates()
    pick = P.choose(cands, cfg["iface"], ip)
    if pick is None:
        _st["error"] = NO_ADDRESS
        _changed()
        return False
    srv = None
    for p in P.ports_to_try(cfg["port"]):
        if p in P.FORBIDDEN_PORTS:
            continue
        try:
            srv = _Server((pick["ip"], p), _Handler)
            break
        except OSError:
            continue
    if srv is None:
        _st["error"] = NO_PORT
        _changed()
        return False
    global _pair, _box
    _load_files()
    now = time.time()
    with _lock:
        _pair = P.Pairing(remembered=_load_remembered())
        _box = P.StateBox()
        _handles.clear()
        _st.update(server=srv, ip=pick["ip"], port=srv.server_address[1], iface=pick["name"], error="",
                   started=now, activity=now, stopping=False)
    if mw.state == "review" and not _st.get("review_start"):
        _st["review_start"] = int(now * 1000)
    if _st["dialog"]:
        _pair.fresh()
    if cfg["iface"] != pick["name"] or cfg["port"] != _st["port"]:
        try:
            _save_settings(iface=pick["name"], port=_st["port"])
        except Exception:  # noqa: BLE001
            pass
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, name="lumen-phone", daemon=True).start()
    _start_timers()
    _refresh_now()
    _pill_update()
    _changed()
    return True


def stop(quiet: bool = False, toast: str = "") -> None:
    """Turn the remote off (main thread): the socket closes, every phone is dropped, the code is forgotten."""
    with _lock:
        srv = _st["server"]
        if srv is None:
            return
        _st["stopping"] = True
    _box.set({"mode": "off"})
    _box.kick()
    _stop_timers()
    with _lock:
        _st.update(server=None, ip="", port=0, stopping=False)
        _handles.clear()
    _pair.clear()

    def down() -> None:
        time.sleep(0.2)   # waiting polls answer "off" first
        try:
            srv.shutdown()
            srv.server_close()
        except Exception:  # noqa: BLE001
            pass

    threading.Thread(target=down, name="lumen-phone-stop", daemon=True).start()
    try:
        _pill_update()
    except Exception:  # noqa: BLE001
        pass
    if toast:
        _toast(toast)
    if not quiet:
        _changed()


def _test_address():
    """Tests only (a separate test state folder): LUMEN_TEST_PHONE_ADDR picks the address directly."""
    from . import vault

    ip = os.environ.get("LUMEN_TEST_PHONE_ADDR", "")
    if ip and vault.test_dir() and P.private_rank(ip) >= 0:
        return {"ip": ip, "name": "test", "label": f"Test · {ip}"}
    return None


# ---------------------------------------------------------------------- timers: auto-stop, the address, the screen
def _start_timers() -> None:
    from aqt.qt import QTimer

    _stop_timers()
    t = QTimer(mw)
    t.timeout.connect(_tick)
    t.start(15000)
    _timers["tick"] = t
    w = QTimer(mw)
    w.timeout.connect(_watch)
    w.start(1500)
    _timers["watch"] = w
    try:
        from PyQt6.QtNetwork import QNetworkInformation   # (Qt 6.1+; aqt.qt doesn't re-export it)

        if QNetworkInformation.instance() is None:
            QNetworkInformation.loadDefaultBackend()
        ni = QNetworkInformation.instance()
        if ni is not None and not _timers.get("ni"):
            ni.reachabilityChanged.connect(lambda *_a: QTimer.singleShot(1500, _check_address))
            _timers["ni"] = True
    except Exception:  # noqa: BLE001
        pass


def _stop_timers() -> None:
    for k in ("tick", "watch"):
        t = _timers.pop(k, None)
        if t is not None:
            try:
                t.stop()
                t.deleteLater()
            except RuntimeError:
                pass


def auto_stop_seconds() -> float:
    test = os.environ.get("LUMEN_TEST_PHONE_AUTOSTOP_S", "")
    from . import vault

    if test.isdigit() and vault.test_dir():
        return float(test)
    return settings()["auto_stop_min"] * 60.0


def _tick() -> None:
    if _st["server"] is None:
        return
    now = time.time()
    last = max(_st["activity"], _pair.last_seen(), _st["started"])
    if now - last >= auto_stop_seconds():
        mins = settings()["auto_stop_min"]
        stop(toast=f"Phone remote turned off after {mins} minutes without the phone.")
        return
    if now - _timers.get("addr_at", 0) >= 30:
        _check_address()


def _check_address() -> None:
    if _st["server"] is None or _test_address():
        return
    _timers["addr_at"] = time.time()
    cands = candidates()
    if any(c["ip"] == _st["ip"] for c in cands):
        return
    old_dialog = _st["dialog"]
    stop(quiet=True)
    if cands and start():
        if old_dialog:
            _pair.fresh(force=True)
        _toast(NET_CHANGED)
    else:
        _st["error"] = NO_ADDRESS
        _toast("Your network changed and Lumen couldn't find a home or office network, so the phone remote turned off.")
    _changed()


def _watch() -> None:
    """While on: keep the phone's view current (windows opening and closing have no hook), and keep
    the pairing code fresh while the window is open."""
    if _st["server"] is None:
        return
    if _st["dialog"] and _pair.fresh():
        _changed()
    elif not _st["dialog"] and not _pair.live_secrets():
        _pair.expire()
    if _pair.sessions:
        _refresh()


# ====================================================================== what the window shows
def listen(fn) -> None:
    if fn not in _listeners:
        _listeners.append(fn)


def unlisten(fn) -> None:
    if fn in _listeners:
        _listeners.remove(fn)


def _changed() -> None:
    def go() -> None:
        for fn in list(_listeners):
            try:
                fn()
            except Exception as e:  # noqa: BLE001
                _log(f"window update failed ({type(e).__name__})")

    _main(go)


def dialog_open(on: bool) -> None:
    _st["dialog"] = bool(on)
    if on:
        _st["dialog_joined"] = 0
    if on and running():
        _pair.fresh()


def base_url() -> str:
    return P.phone_url(_st["ip"], _st["port"]) if running() else ""


def ankiconnect_open() -> bool:
    """AnkiConnect is installed and listens beyond this computer."""
    try:
        if ANKICONNECT not in mw.addonManager.allAddons():
            return False
        cfg = mw.addonManager.getConfig(ANKICONNECT) or {}
        bind = str(cfg.get("webBindAddress", "127.0.0.1")).strip().lower()
        return bind not in ("127.0.0.1", "localhost", "::1", "")
    except Exception:  # noqa: BLE001
        return False


def view() -> dict:
    """Everything the Phone remote window shows. The QR (which carries the secret) only while it's open."""
    from . import qr

    cfg = settings()
    on = running()
    out = {"on": on, "error": _st["error"], "show_card": cfg["show_card"], "auto_stop_min": cfg["auto_stop_min"],
           "firewall_told": cfg["firewall_told"], "ankiconnect": ankiconnect_open(), "remembered": remembered_count(),
           "phones": [], "cands": [], "url": "", "code": "", "qr": "", "expires_in": 0, "ip": _st["ip"]}
    if not on:
        return out
    out["url"] = base_url().rstrip("/")
    out["phones"] = [{"h": h, "label": p["label"]} for p in _pair.phones() for h, sid in list(_handles.items()) if sid == p["sid"]]
    cands = _test_address() and [_test_address()] or candidates()
    if len(cands) > 1:
        out["cands"] = [{"ip": c["ip"], "label": c["label"]} for c in cands]
    secrets_ = _pair.live_secrets() if _st["dialog"] else []
    if secrets_:
        link = P.phone_url(_st["ip"], _st["port"], secrets_[0])
        try:
            out["qr"] = qr.svg(link, module=6, quiet=4, label="QR code for the phone remote")
        except Exception as e:  # noqa: BLE001
            _log(f"QR failed ({type(e).__name__})")
        out["code"] = P.format_code(secrets_[1])
        out["expires_in"] = int(_pair.expires_in())
    return out


def summary() -> dict:
    """For the Customize > Remote row."""
    on = running()
    return {"on": on, "label": "On" if on else "Off", "phones": len(_pair.phones()) if on else 0}


def set_show_card(on: bool) -> None:
    _save_settings(show_card=bool(on))
    if running():
        _refresh_now()
    _changed()


def set_auto_stop(minutes) -> None:
    try:
        m = int(minutes)
    except (TypeError, ValueError):
        return
    if m in P.AUTO_STOP_CHOICES:
        _save_settings(auto_stop_min=m)
        _changed()


def set_firewall_told() -> None:
    _save_settings(firewall_told=True)


def disconnect(handle: str) -> None:
    with _lock:
        sid = _handles.pop(handle, None)
    if sid:
        _pair.drop(sid)
        _box.kick()
        _changed()


# ====================================================================== toasts and the pill
def _connected(label: str, handle: str) -> None:
    if _st["dialog"]:
        _st["dialog_joined"] += 1
        _pair.fresh()   # the code was used: the window shows a new one for the next phone
    _push_pill({"toast": {"text": f"{label} connected", "bold": label, "action": "Disconnect", "h": handle}})
    _refresh()
    _changed()


def _burned(toast: bool) -> None:
    if _st["dialog"]:
        _pair.fresh(force=True)
    if toast:
        _toast(WRONG_CODES)
    _changed()


def _toast(text: str) -> None:
    if running() and _push_pill({"toast": {"text": text}}):
        return
    try:
        from aqt.utils import tooltip

        tooltip(text, period=6000)
    except Exception:  # noqa: BLE001
        pass


def _pill_state() -> dict:
    return {"on": running(), "review": getattr(mw, "state", "") == "review"}


def _push_pill(extra: dict | None = None) -> bool:
    web = getattr(mw, "web", None)
    if web is None or getattr(mw, "state", "") not in ("deckBrowser", "overview", "review"):
        return False
    msg = dict(_pill_state())
    msg.update(extra or {})
    js = (f"(function(m){{if(window.lumenPhonePill)return lumenPhonePill(m);"
          f"if(!m.on)return;var s=document.createElement('script');s.src={json.dumps(WEB + '/phonepill.js')};"
          f"s.onload=function(){{window.lumenPhonePill&&lumenPhonePill(m);}};document.head.appendChild(s);}})({json.dumps(msg)});")
    try:
        web.eval(js)
        return True
    except Exception:  # noqa: BLE001
        return False


def _pill_update() -> None:
    _push_pill()
    try:   # the top bar's Remote button: its green dot
        from . import topbar

        topbar.phone_live(running())
    except Exception:  # noqa: BLE001
        pass


def _on_content(web_content, context) -> None:
    if _st["server"] is None:
        return
    try:
        from aqt.deckbrowser import DeckBrowser
        from aqt.overview import Overview
        from aqt.reviewer import Reviewer

        if not isinstance(context, (DeckBrowser, Overview, Reviewer)):
            return
    except Exception:  # noqa: BLE001
        return
    st = _pill_state()
    st["review"] = isinstance(context, Reviewer)
    web_content.head += f"<script>window.LUMEN_PHONE={script_json(st)};</script>"
    web_content.js.append(f"{WEB}/phonepill.js")


def _on_js(handled, message: str, context):
    if not message.startswith("lumen:phone:"):
        return handled
    rest = message[len("lumen:phone:"):]
    if rest == "open":
        from . import phone_dialog

        phone_dialog.open_window()
    elif rest.startswith("drop:"):
        disconnect(rest[5:])
    return (True, None)


# ====================================================================== setup
def _on_profile_close() -> None:
    stop(quiet=True)
    _st["review_start"] = 0


def _at_exit() -> None:
    srv = _st.get("server")
    if srv is not None:
        try:
            srv.server_close()
        except Exception:  # noqa: BLE001
            pass


_set_up = False


def setup() -> None:
    """Registers hooks only: nothing listens until the user turns the remote on."""
    global _set_up
    if _set_up:
        return
    _set_up = True
    try:
        _card_reset_once()
    except Exception as e:  # noqa: BLE001  (a config that can't be written never stops the remote)
        _log(f"card reset skipped ({type(e).__name__})")
    remote_actions.setup()
    remote_actions.subscribe(_refresh)
    gui_hooks.reviewer_did_show_question.append(_refresh)
    gui_hooks.reviewer_did_show_answer.append(_refresh)
    gui_hooks.reviewer_did_answer_card.append(_refresh)
    gui_hooks.state_did_change.append(_on_state_did_change)
    gui_hooks.state_will_change.append(_on_state_will_change)
    gui_hooks.operation_did_execute.append(lambda *_a: _refresh())
    gui_hooks.webview_will_set_content.append(_on_content)
    gui_hooks.webview_did_receive_js_message.append(_on_js)
    gui_hooks.profile_will_close.append(_on_profile_close)
    atexit.register(_at_exit)
