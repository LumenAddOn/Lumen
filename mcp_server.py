"""Connect AI apps: Lumen's MCP server inside Anki, so AI apps on this computer can use Anki through Lumen.
Claude's desktop app gets an extension from Add to Claude (claude_extension: mcp_setup.claude_bundle, opened so
Claude asks to install it); Claude Code gets one terminal command; any other app that can run commands or make
web requests gets a message to paste into its chat (mcp_setup.message) and calls the server over HTTP.

Off until you turn it on (Profile, Connect AI apps). Then, while a profile is open, a small HTTP server listens
on 127.0.0.1 only (port 28462, or the next free one up to 28471; never 8765, AnkiConnect's). Every request
must carry the app key (kept in Lumen's private store; Make a new key replaces it). Web pages are refused
(Origin and Host checks, no CORS), bodies are capped, and requests are rate limited. JSON-RPC lives in
mcp_proto.py and the tool list in mcp_tools.py.

Threads: the HTTP thread never touches the collection or Qt. Each tool call is started on the main thread
(mw.taskman.run_on_main) as a QueryOp (reads) or a CollectionOp (changes); the HTTP thread waits for the
answer with a timeout, and the main thread never waits on it.

Changes need "Let apps make changes". Each one reuses the assistant's own preview and action code
(actions.preview, actions._do) unchanged, runs on exactly the cards that were previewed, is shown in Anki
first when "Ask me in Anki first" is on (mcp_ask.py), and becomes one undo step named after the app
("Claude: Tagged 12 notes"). The assistant's own undo list and behaviour are untouched: this module keeps
its own list of labels.

Note: knowledge's tag index cache has no lock; a read here and one of the assistant's can rebuild it at the
same moment. Both compute the same data and the last write wins, which is fine.
"""

from __future__ import annotations

import collections
import json
import os
import secrets
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from aqt import gui_hooks, mw

from . import mcp_proto, mcp_setup, mcp_tools
from .util import conf, set_conf

MAC = sys.platform == "darwin"
UNDO = "⌘Z" if MAC else "Ctrl+Z"

NO_PROFILE = "Anki is open but no profile is loaded. Ask the user to open their Anki profile."
BUSY = "Anki is busy right now (syncing, or a window there needs an answer). Try again in a moment."
CLOSING = "Anki is closing. Try again after it opens."
ERROR = "Something went wrong in Lumen. Try again, or ask the user to check Anki."
ONE_AT_A_TIME = "Another change is waiting for the user's OK in Anki. Try again after it."
TOO_MANY = "That's a lot of changes in a short time. Wait a few minutes, or ask the user."
SAID_NO = "The user said no in Anki. Nothing changed."
NO_ANSWER = "Nobody answered in Anki within 45 seconds, so nothing changed. Ask the user to look at Anki, then try again."
NO_SCRIPTS = ("Lumen doesn't let apps put scripts, frames or event handlers into cards. Use plain text or simple "
              "formatting (b, i, u, br, ul, li, img, a).")
IN_REVIEW = "The user is in the middle of a review session. Ask them before leaving it, or let them open it."

READ_TIMEOUT, PREVIEW_TIMEOUT, ASK_SECONDS, APPLY_TIMEOUT = 30, 30, 45, 30
PIN = ("move_cards", "add_tags", "remove_tags", "suspend_cards", "unsuspend_cards", "flag_cards", "set_due")

_lock = threading.RLock()
_st: dict = {"server": None, "port": 0, "error": "", "starting": False, "paused": False, "syncing": False,
             "closing": False, "fallback": False, "last": None, "pushed": 0.0,
             "bridge": ""}   # the Claude extension's token: new each start, kept only in the connection file
_pending: set = set()          # waits on the HTTP side; stop() answers them all with CLOSING
_labels: list[str] = []        # undo labels of changes made by connected apps (newest last)
_always: set[str] = set()      # apps allowed to change without asking, until the profile closes
_listeners: list = []
_change_lock = threading.Lock()
_change_times: collections.deque = collections.deque()
_inflight = threading.BoundedSemaphore(4)
_bucket = mcp_proto.Bucket()


def _log(text: str) -> None:
    try:
        print(f"Lumen (Connect AI apps): {text}", file=sys.stderr)
    except Exception:  # noqa: BLE001
        pass


# ====================================================================== settings and the key
def _on() -> bool:
    return bool(conf().get("ai_apps", False))


def _changes_on() -> bool:
    return bool(conf().get("ai_apps_changes", False))


def _ask_on() -> bool:
    return bool(conf().get("ai_apps_ask", True))


def _fixed_port() -> int:
    try:
        p = int(conf().get("ai_apps_port") or 0)
    except (TypeError, ValueError):
        return 0
    return p if 1024 <= p <= 65535 and p != mcp_setup.NEVER else 0


def _store_path() -> str:
    from . import vault

    return os.path.join(vault.secret_dir(), "mcp.json")


def _store() -> dict:
    from . import vault

    return vault.read(_store_path())


def _save_store(**changes) -> dict:
    from . import vault

    with _lock:
        d = _store()
        d.update(changes)
        d.setdefault("v", 1)
        vault.write(_store_path(), d)
        return d


def app_key(make: bool = True) -> str:
    k = str(_store().get("key") or "")
    if not k and make:
        k = secrets.token_urlsafe(32)
        _save_store(key=k, made=int(time.time()))
    return k


def new_key() -> None:
    _save_store(key=secrets.token_urlsafe(32), made=int(time.time()))


# ====================================================================== Add to Claude (Claude's desktop app)
def _here(*parts) -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), *parts)


def ext_path() -> str:
    from . import vault

    return os.path.join(vault.secret_dir(), mcp_setup.EXT_FILE)


def extension_bytes() -> bytes:
    """Lumen's Claude extension: the same file for everyone (no secret in it; tools/build.py makes the release copy)."""
    with open(_here("web", "mcpb", "index.js"), "rb") as f:
        js = f.read()
    with open(_here("web", "phone", "icon-512.png"), "rb") as f:
        icon = f.read()
    return mcp_setup.claude_bundle(mcp_setup.ext_version(mcp_tools.VERSION), mcp_tools.listing(), mcp_tools.SERVER_INFO,
                                   mcp_tools.INSTRUCTIONS, mcp_proto.HANDSHAKE_VERSIONS, js, icon)


def claude_extension() -> str:
    """Write the Claude extension next to Lumen's private store and return its path."""
    path = ext_path()
    tmp = path + ".part"
    with open(tmp, "wb") as f:
        f.write(extension_bytes())
    os.replace(tmp, path)
    return path


# ====================================================================== the connection file (the extension reads it)
def _write_connection(port: int, token: str) -> None:
    """Owner-only (0600 in a 0700 folder), written whole or not at all."""
    path = mcp_setup.connection_path()
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    try:
        os.chmod(folder, 0o700)
    except OSError:
        pass
    tmp = path + ".part"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "port": int(port), "token": token, "pid": os.getpid(), "lumen": mcp_tools.VERSION}, f)
    os.replace(tmp, path)


def _remove_connection(token: str) -> None:
    """Only ours (another Anki for this user may have written it since)."""
    path = mcp_setup.connection_path()
    try:
        with open(path, encoding="utf-8") as f:
            if json.load(f).get("token") != token:
                return
        os.unlink(path)
    except Exception:  # noqa: BLE001
        pass


def _open_path(path: str) -> bool:
    try:
        from aqt.qt import QDesktopServices, QUrl

        return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(path)))
    except Exception:  # noqa: BLE001
        _log_exc()
        return False


# ====================================================================== listeners (Profile's section)
def listen(cb) -> None:
    if cb not in _listeners:
        _listeners.append(cb)


def unlisten(cb) -> None:
    if cb in _listeners:
        _listeners.remove(cb)


def _changed() -> None:
    """Tell Profile (always on the main thread)."""
    def go() -> None:
        _st["pushed"] = time.time()
        for cb in list(_listeners):
            try:
                cb()
            except Exception:  # noqa: BLE001
                pass

    if threading.current_thread() is threading.main_thread():
        go()
    else:
        mw.taskman.run_on_main(go)


# ====================================================================== the HTTP server
class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"   # POSIX: lets a restart reuse a port in TIME_WAIT (never shares a live one)
    allow_reuse_port = False   # never SO_REUSEPORT (newer Pythons may turn it on): no one else may listen on this port too
    request_queue_size = 16

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: no other program may bind this port too
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        # TCPServer's bind, not HTTPServer's: that one looks up the host name (socket.getfqdn), which can
        # stall the main thread for seconds on some networks
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

    def handle_error(self, request, client_address) -> None:
        pass   # an app closing a connection early is normal; never print (it would show an Anki error)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 15
    server_version = "Lumen"
    sys_version = ""

    def log_message(self, *_a) -> None:
        pass

    def _send(self, status: int, body=None, extra: dict | None = None) -> None:
        data = b"" if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if data and self.command != "HEAD":
            self.wfile.write(data)

    def _serve(self) -> None:
        if not _inflight.acquire(blocking=False):
            self.close_connection = True
            return self._send(503, {"error": mcp_proto.BUSY}, {"Retry-After": "1"})
        try:
            srv = _st["server"]
            port = _st["port"]
            if srv is None or self.server is not srv:
                self.close_connection = True
                return self._send(503, {"error": CLOSING})
            keys = {"app": app_key(make=False), "bridge": _st["bridge"]}
            status, body, extra, kind = mcp_proto.check_request(self.command, self.path, self.headers,
                                                                self.headers.get("Content-Length"), port, keys, _bucket)
            if status:
                self.close_connection = True   # the body (if any) wasn't read
                return self._send(status, body, extra)
            n = int(self.headers.get("Content-Length"))
            raw = self.rfile.read(n) if n else b""
            ctx = {"client": mcp_proto.clean_client(self.headers.get("Lumen-Client")), "kind": kind,
                   "call": _call, "changes": _changes_on, "log": _log_exc}
            status, reply = mcp_proto.dispatch(raw, self.headers, ctx)
            self._send(status, reply)
        except Exception:  # noqa: BLE001
            _log_exc()
            try:
                self.close_connection = True
                self._send(500, {"error": mcp_proto.INTERNAL_TEXT})
            except Exception:  # noqa: BLE001
                pass
        finally:
            _inflight.release()

    do_POST = do_GET = do_DELETE = do_PUT = do_PATCH = do_OPTIONS = do_HEAD = _serve


def _log_exc() -> None:
    import traceback

    _log(traceback.format_exc(limit=6))


def _ports() -> list[int]:
    fixed = _fixed_port()
    if fixed:
        return [fixed]
    out = []
    try:
        last = int(_store().get("port") or 0)
    except (TypeError, ValueError):
        last = 0
    if last in mcp_setup.PORTS:
        out.append(last)
    out += [p for p in mcp_setup.PORTS if p not in out and p != mcp_setup.NEVER]
    return out


def running() -> bool:
    return _st["server"] is not None


def start() -> None:
    """Start listening (main thread). Does nothing if it's already running."""
    with _lock:
        if _st["server"] is not None:
            return
        _st.update(error="", closing=False, starting=True, fallback=False)
        app_key()   # made on first turn-on
        srv = None
        tried = _ports()
        for p in tried:
            try:
                srv = _Server(("127.0.0.1", p), _Handler)
                break
            except OSError:
                continue
        if srv is None:
            a, b = (tried[0], tried[-1]) if len(tried) > 1 else (tried[0], tried[0])
            _st.update(starting=False, error=(f"Couldn't start: ports {a} to {b} are all in use. Restart your computer, or set "
                                              "another port (ai_apps_port) in Tools, Add-ons, Lumen, Config." if a != b else
                                              f"Couldn't start: port {a} is in use. Restart your computer, or set another port "
                                              "(ai_apps_port) in Tools, Add-ons, Lumen, Config."))
            _changed()
            return
        port = srv.server_address[1]
        mcp_proto.forget_clients()
        _st.update(server=srv, port=port, starting=False, fallback=not _fixed_port() and port != mcp_setup.DEFAULT_PORT)
        try:
            if _store().get("port") != port:
                _save_store(port=port)   # the same address next time, so a message given out keeps working
        except Exception:  # noqa: BLE001
            pass
        token = secrets.token_urlsafe(32)
        try:
            _write_connection(port, token)
            _st["bridge"] = token
        except Exception:  # noqa: BLE001  (the extension can't connect; other apps still can)
            _st["bridge"] = ""
            _log_exc()
        threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, name="lumen-mcp", daemon=True).start()
    _changed()


def stop(quiet: bool = False) -> None:
    """Stop listening (main thread): every waiting call is answered "Anki is closing"."""
    with _lock:
        srv = _st["server"]
        if _st["bridge"]:
            _remove_connection(_st["bridge"])
        _st.update(server=None, starting=False, closing=True, bridge="")
        for done in list(_pending):
            try:
                done(False, CLOSING)
            except Exception:  # noqa: BLE001
                pass
        _pending.clear()
        try:
            from . import mcp_ask

            sheet = mcp_ask.current()
            if sheet is not None:
                sheet._finish("timeout")
        except Exception:  # noqa: BLE001
            pass
    if srv is not None:
        def down() -> None:
            try:
                srv.shutdown()
                srv.server_close()
            except Exception:  # noqa: BLE001
                pass

        threading.Thread(target=down, name="lumen-mcp-stop", daemon=True).start()
    if not quiet:
        _changed()


def restart() -> None:
    stop(quiet=True)
    if _on() and mw.col is not None:
        start()
    else:
        _changed()


def forget() -> None:
    """Lumen is being removed: stop, and take away the app key."""
    stop(quiet=True)
    try:
        os.unlink(_store_path())
    except OSError:
        pass


# ====================================================================== main-thread runner
def _guard(start, done, box) -> None:
    """Runs on the main thread: start(done, box) if Anki can take it now."""
    try:
        if _st["closing"] or _st["server"] is None:
            return done(False, CLOSING)
        if mw.col is None or getattr(mw, "state", "") == "profileManager":
            return done(False, NO_PROFILE)
        if _st["paused"]:
            return done(False, BUSY)
        start(done, box)
    except Exception:  # noqa: BLE001
        _log_exc()
        done(False, ERROR)


def _on_main_wait(start, timeout: float):
    """Called on an HTTP thread only: start(done, box) on the main thread, then wait for done(ok, value)."""
    box: dict = {}
    ev = threading.Event()

    def done(ok, value) -> None:
        if not ev.is_set():
            box["v"] = (ok, value)
            ev.set()
        _pending.discard(done)

    with _lock:
        if _st["closing"] or _st["server"] is None:
            return False, CLOSING
        _pending.add(done)
    mw.taskman.run_on_main(lambda: _guard(start, done, box))
    if not ev.wait(timeout):
        box["cancelled"] = True
        _pending.discard(done)
        return False, BUSY
    return box["v"]


def _plain_error(e) -> str:
    s = str(e).strip() or ERROR
    return s if len(s) < 600 else s[:600] + "…"


# ====================================================================== tools
def _call(name: str, args: dict, ctx: dict):
    """mcp_proto's backend (HTTP thread): (ok, value)."""
    label = mcp_proto.client_label(ctx.get("client"))
    _used(label)
    k = mcp_tools.kind(name)
    if k == "change":
        return _change(name, args, label)
    if k == "ui":
        return _on_main_wait(lambda done, box: _ui(name, args, done), 10)
    return _on_main_wait(lambda done, box: _read(name, args, done), READ_TIMEOUT)


def _used(label: str) -> None:
    _st["last"] = {"label": label, "at": time.time()}
    if time.time() - _st["pushed"] >= 5:
        _st["pushed"] = time.time()
        _changed()


def _r(res):
    """knowledge/assistant results: {"error": ...} is a tool error the model can read."""
    if isinstance(res, dict) and res.get("error"):
        return False, res if len(res) > 1 else str(res["error"])
    return True, res


def _read(name: str, a: dict, done) -> None:
    """Main thread: expand the search (it can read Browse's selection), then the work as a QueryOp."""
    from . import context

    a = dict(a)
    for key in ("query",):
        if isinstance(a.get(key), str) and a[key].strip():
            a[key] = context.expand(a[key])

    if name == "find_cards":
        def fn(col):
            from .assistant import session

            return session._run("find_cards", {"query": a["query"]})
    elif name == "get_cards":
        def fn(col):
            return _get_cards(col, a["query"], a.get("limit", 10), a.get("offset", 0))
    elif name == "list_decks":
        def fn(col):
            return _list_decks()
    elif name == "study_overview":
        def fn(col):
            return _overview()
    elif name in ("topic_stats", "weak_spots", "forecast", "search_tags", "tag_tree", "find_by_qid"):
        def fn(col):
            from . import knowledge

            return knowledge.run(name, a)
    elif name == "cram_status":
        def fn(col):
            from . import cram

            if not cram.supported(cram.anki_version()):
                return {"available": False, "why": "Cram needs Anki 23.12 or newer."}
            info = cram.home_info(col)
            return {"active": True, **info} if info else {"active": False}
    else:
        return done(False, f"Unknown tool {name}")

    from aqt.operations import QueryOp

    def ok(res) -> None:
        good, value = _r(res)
        done(good, value)

    QueryOp(parent=mw, op=fn, success=ok).failure(lambda e: done(False, _plain_error(e))).run_in_background()


def _get_cards(col, query: str, limit: int, offset: int) -> dict:
    from . import ai, knowledge
    from .actions import FLAGS
    from .util import strip

    cids = list(col.find_cards(query))
    page = cids[offset: offset + limit]
    out = []
    for cid in page:
        c = col.get_card(cid)
        try:
            q, ans = ai.card_qa(c)
        except Exception:  # noqa: BLE001
            q, ans = strip(c.question(), 400), ""
        n = c.note()
        out.append({"cid": int(cid), "nid": int(n.id), "deck": col.decks.name(c.odid or c.did),
                    "question": q[:400], "answer": ans[:400],
                    "tags": [knowledge._short(t) for t in n.tags if not t.startswith("!")][:10],
                    "state": ["new", "learning", "review", "relearning"][c.type] if c.queue != -1 else "suspended",
                    "interval_days": c.ivl, "lapses": c.lapses, "flag": FLAGS[c.user_flag()]})
    res = {"total": len(cids), "offset": offset, "cards": out}
    if offset + limit < len(cids):
        res["next_offset"] = offset + limit
    return res


def _list_decks() -> dict:
    from . import dashboard

    flat: list[dict] = []

    def walk(nodes, prefix: str) -> None:
        for d in nodes:
            full = f"{prefix}::{d['name']}" if prefix else d["name"]
            flat.append({"name": full, "id": d["id"], "new": d["new"], "learn": d["lrn"], "review": d["rev"],
                         "cards": d["cards"], "suspended": d["susp"], "filtered": d["filtered"]})
            walk(d.get("kids") or [], full)

    walk(dashboard._deck_tree_json(), "")
    return {"decks": flat[:500], "total": len(flat), "more": max(0, len(flat) - 500)}


def _overview() -> dict:
    from . import stats

    per_day = stats.daily_reviews(30)
    cur, best = stats.streak(per_day)
    ret, _ = stats.retention(30)
    fc = stats.forecast(2)
    return {"today": stats.today_summary(per_day), "daily_goal": conf().get("daily_goal", 150), "streak_days": cur,
            "best_streak": best, "retention_30d": ret, "due_today": fc[0] if fc else None,
            "due_tomorrow": fc[1] if len(fc) > 1 else None}


def _exact_deck(name: str):
    """(did, full name) for a deck that must already exist: exactly, or the one deck whose name ends with it.
    Never a fuzzy guess. Returns (None, message) when there's no such deck."""
    from . import actions

    try:
        did, full = actions._target(name)
    except actions.Ambiguous as e:
        return None, str(e) + "."
    if did:
        return int(did), full
    similar = []
    try:
        from .assistant import find

        similar = ["::".join(d["path"] + [d["name"]]) for d in find(str(name))["decks"]][:5]
    except Exception:  # noqa: BLE001
        pass
    return None, f"No deck called {actions.clean_deck_name(name) or name}." + (f" Similar decks: {', '.join(similar)}." if similar else "")


def _ui(name: str, a: dict, done) -> None:
    """Main thread: open something in Anki (nothing in the collection changes)."""
    from . import assistant, context

    if name == "open_in_browser":
        assistant.browse(context.expand(a["query"]))
        return done(True, {"result": "Opened Anki's Browse window with that search."})
    if mw.state == "review":
        return done(False, IN_REVIEW)
    if name == "open_deck":
        did, full = _exact_deck(a["deck"])
        if not did:
            return done(False, full)
        assistant.open_deck(did)
        return done(True, {"result": f"Opened {full}."})
    if name == "open_schedule":
        from . import takebreak

        deck = ""
        if a.get("deck"):
            did, full = _exact_deck(a["deck"])
            if not did:
                return done(False, full)
            deck = full
        res = takebreak.open_from_pip({"mode": "catch_up" if a["mode"] == "catch_up" else "going_away", "days": a["days"],
                                       "deck": deck})
        if res.get("error"):
            return done(False, str(res["error"]))
        what = (f"Catch up, spreading overdue reviews over {a['days']} days" if a["mode"] == "catch_up"
                else f"Postpone, moving reviews {a['days']} days later")
        return done(True, {"result": f"Opened Lumen's Schedule window on {what}" + (f" for {deck}" if deck else "")
                           + ". Nothing moves until the user presses its button."})
    return done(False, f"Unknown tool {name}")


# ====================================================================== changes
def _change(name: str, args: dict, app: str):
    """HTTP thread: check, preview, ask, apply. (ok, value)."""
    if not _changes_on():
        return False, mcp_proto.CHANGES_OFF
    if not _change_lock.acquire(blocking=False):
        return False, ONE_AT_A_TIME
    try:
        now = time.time()
        while _change_times and now - _change_times[0] > 600:
            _change_times.popleft()
        if len(_change_times) >= 60:
            return False, TOO_MANY
        ok, prep = _on_main_wait(lambda done, box: _prepare(name, args, done), PREVIEW_TIMEOUT)
        if not ok:
            return False, prep
        p, pinned = prep["preview"], prep["args"]
        if _ask_on() and app not in _always:
            ok, answer = _on_main_wait(lambda done, box: _ask(app, p, done, box), ASK_SECONDS + 5)
            if not ok:
                return False, answer
            if answer == "timeout":
                return False, NO_ANSWER
            if answer != "allow":
                return False, SAID_NO
        if not _changes_on():   # turned off while the app waited
            return False, mcp_proto.CHANGES_OFF
        _change_times.append(time.time())
        label = f"{app}: {p['summary']}"[:80]
        return _on_main_wait(lambda done, box: _apply(name, pinned, label, p, done, box), APPLY_TIMEOUT)
    finally:
        _change_lock.release()


def _prepare(name: str, args: dict, done) -> None:
    """Main thread: expand the search, find exact decks, then preview (and pin the cards) in a QueryOp."""
    from aqt.operations import QueryOp

    from . import actions, context

    a = dict(args)
    shown = None
    if name == "undo_last_change":
        top = mw.col.undo_status().undo or ""
        if top and top in _labels:
            return done(True, {"preview": {"title": f"Undo “{top}”", "detail": "Puts back what it changed.", "button": "Undo",
                                           "summary": f"Undid “{top}”", "top": top}, "args": {"top": top}})
        return done(False, "The last change in Anki wasn't made by a connected app" + (
            f": it was “{top}”. Ask the user to undo it in Anki if they want." if top else ", and there's nothing to undo."))
    if isinstance(a.get("query"), str):
        shown = context.shown(a["query"])
        a["query"] = context.expand(a["query"])
    if name in ("rename_deck", "rebuild_filtered_deck"):
        did, full = _exact_deck(a["deck"])
        if not did:
            return done(False, full)
        a["deck"] = full
    if name == "add_cards":
        a["cards"] = [{"front": c.get("front", ""), "back": c.get("back", "")} for c in a.get("cards") or []]
    texts = [a.get("text")] + [c.get(k) for c in a.get("cards") or [] for k in ("front", "back")]
    if any(isinstance(t, str) and mcp_proto.active_html(t) for t in texts):
        return done(False, NO_SCRIPTS)

    def fn(col):
        ok, p = actions.preview(name, a, shown)
        if not ok:
            return {"ok": False, "why": str(p)}
        pinned = dict(a)
        if name in PIN:
            cids = list(col.find_cards(a["query"]))
            if 1 <= len(cids) <= 50000:
                pinned["query"] = "cid:" + ",".join(str(int(c)) for c in cids)
        return {"ok": True, "preview": p, "args": pinned}

    def ok(res) -> None:
        if res.get("ok"):
            done(True, res)
        else:
            why = res.get("why") or ERROR
            done(False, why if why.endswith((".", "!", "?")) else why + ".")

    QueryOp(parent=mw, op=fn, success=ok).failure(lambda e: done(False, _plain_error(e))).run_in_background()


def _ask(app: str, p: dict, done, box) -> None:
    from . import mcp_ask

    def answered(answer: str, always: bool) -> None:
        if answer == "allow" and always:
            _always.add(app)
        done(True, answer)

    mcp_ask.ask(app, p, answered, cancelled=lambda: box.get("cancelled", False))


def _apply(name: str, a: dict, label: str, p: dict, done, box) -> None:
    """Main thread: one CollectionOp, one undo step."""
    from aqt.operations import CollectionOp

    from . import actions

    after: dict = {}
    if name == "undo_last_change":
        top = a["top"]

        def undo_op(col):
            if box.get("cancelled"):
                raise Exception("cancelled")
            if (col.undo_status().undo or "") != top:
                raise Exception("Something else was done in Anki since, so nothing was undone.")
            return col.undo()

        def undone(_out) -> None:
            if top in _labels:
                _labels.remove(top)
            _tip(f"Undid “{top}”")
            _changed()
            done(True, {"result": "done", "undone": top})

        CollectionOp(parent=mw, op=undo_op).success(undone).failure(lambda e: done(False, _plain_error(e))).run_in_background()
        return

    def op(col):
        if box.get("cancelled"):
            raise Exception("cancelled")
        entry = col.add_custom_undo_entry(label)
        actions._do(col, name, a, after)
        return col.merge_undo_entries(entry)

    def ok(_changes) -> None:
        _labels.append(label)
        del _labels[:-50]
        _tip(f"{label} · Undo with {UNDO}")
        _changed()
        res = {"result": "done", "summary": p["summary"],
               "undo": "The user can undo this in Anki with Ctrl+Z, or ask you to call undo_last_change."}
        rep = {k: v for k, v in (after.get("report") or {}).items() if k not in ("ask", "follow")}
        res.update(rep)
        if rep.get("suspended"):
            n = rep["suspended"]
            res["note"] = (f"{n} of these cards are suspended, so they won't come up in study. Ask the user whether to "
                           "unsuspend them (unsuspend_cards with query = suspended_query).")
        done(True, res)

    CollectionOp(parent=mw, op=op).success(ok).failure(lambda e: done(False, _plain_error(e))).run_in_background()


def _tip(text: str) -> None:
    try:
        import html

        from aqt.utils import tooltip

        tooltip(html.escape(text, quote=False), period=4500)   # Anki's tooltip is rich text; deck and tag names come from apps
    except Exception:  # noqa: BLE001
        pass


# ====================================================================== Profile: the Connect AI apps section
def _os() -> str:
    return "mac" if MAC else "win" if sys.platform.startswith("win") else "linux"


def _ago(t: float) -> str:
    s = max(0, int(time.time() - t))
    if s < 60:
        return "just now"
    if s < 3600:
        m = s // 60
        return f"{m} min ago"
    if s < 86400:
        h = s // 3600
        return f"{h} hour{'s' if h != 1 else ''} ago"
    d = s // 86400
    return f"{d} day{'s' if d != 1 else ''} ago"


def _port() -> int:
    """The port the server is on, or (while it's off) the one it will try first."""
    if _st["server"] is not None:
        return _st["port"]
    fixed = _fixed_port()
    if fixed:
        return fixed
    try:
        last = int(_store().get("port") or 0)
    except (TypeError, ValueError):
        last = 0
    return last if last in mcp_setup.PORTS else mcp_setup.DEFAULT_PORT


def view() -> dict:
    """What the Profile section shows. Never the key: the message has a mark where it goes."""
    last = _st["last"]
    port = _port()
    note = (f"Using port {port} because {mcp_setup.DEFAULT_PORT} was busy. If you gave an app the message before, "
            "copy it again." if _st["server"] is not None and _st["fallback"] else "")
    return {"on": _on(), "running": _st["server"] is not None, "starting": bool(_st["starting"]), "port": port,
            "portNote": note, "error": _st["error"] if _on() else "", "changes": _changes_on(), "ask": _ask_on(),
            "last": {"label": last["label"], "ago": _ago(last["at"])} if last else None, "os": _os(),
            "message": mcp_setup.message(port, mcp_setup.KEY_MARK), "mark": mcp_setup.KEY_MARK,
            "code": mcp_setup.claude_code_command(port, mcp_setup.KEY_MARK)}


def command(verb: str, arg: str = "", win=None):
    """Profile's buttons (lumen:profile:connect:<verb>[:<arg>]). Returns a small dict for the page, or None."""
    from . import brainflow

    if verb == "on":
        set_conf(ai_apps=True)
        if mw.col is not None:
            start()
        _changed()
    elif verb == "off":
        set_conf(ai_apps=False)
        stop()
    elif verb == "changes":
        set_conf(ai_apps_changes=arg == "1")
        _changed()
    elif verb == "ask":
        set_conf(ai_apps_ask=arg != "0")
        if arg != "0":
            _always.clear()
        _changed()
    elif verb == "copy":   # the message goes to the clipboard from here, so the key never has to enter the page
        if not _on():
            return {"ok": False}
        if _st["server"] is None and mw.col is not None:
            start()   # the message names the port the server is really on
        text = mcp_setup.claude_code_command(_port(), app_key()) if arg == "code" else mcp_setup.message(_port(), app_key())
        brainflow.copy_text(text)
        return {"ok": True}
    elif verb == "claude":   # Add to Claude: make the extension and open it, so Claude's desktop app asks to install it
        if not _on():
            return {"ok": False}
        if _st["server"] is None and mw.col is not None:
            start()   # the extension names the port the server is really on
        try:
            path = claude_extension()
        except Exception:  # noqa: BLE001
            _log_exc()
            return {"ok": False, "error": "Lumen couldn't make the extension. Try again."}
        return {"ok": True, "opened": _open_path(path)}
    elif verb == "claudefile":   # Show File: the folder with the extension, to drag it into Claude's Settings, Extensions
        path = ext_path()
        if not os.path.exists(path):
            return {"ok": False}
        return {"ok": _open_path(os.path.dirname(path))}
    elif verb == "reveal":   # Show: only now does the key go to the page
        return {"ok": True, "key": app_key()} if _on() else {"ok": False}
    elif verb == "newkey":
        new_key()
        _changed()
        return {"ok": True}
    return None


# ====================================================================== lifecycle
def _profile_open() -> None:
    _always.clear()
    if _on():
        try:
            start()
        except Exception:  # noqa: BLE001
            _log_exc()


def _profile_close() -> None:
    _always.clear()
    stop()


def _paused(on: bool) -> None:
    _st["paused"] = on


def _syncing(on: bool) -> None:
    _st["syncing"] = on


def setup() -> None:
    gui_hooks.profile_did_open.append(_profile_open)
    gui_hooks.profile_will_close.append(_profile_close)
    if hasattr(gui_hooks, "collection_will_temporarily_close"):
        gui_hooks.collection_will_temporarily_close.append(lambda *_a: _paused(True))
    if hasattr(gui_hooks, "collection_did_temporarily_close"):
        gui_hooks.collection_did_temporarily_close.append(lambda *_a: _paused(False))
    if hasattr(gui_hooks, "sync_will_start"):
        gui_hooks.sync_will_start.append(lambda *_a: _syncing(True))
    if hasattr(gui_hooks, "sync_did_finish"):
        gui_hooks.sync_did_finish.append(lambda *_a: _syncing(False))
