"""Signing in through your browser, instead of pasting a key.

A sign-in page (Sign in with ChatGPT, Sign in with OpenRouter) sends the browser
back to this computer when you approve. `Loopback` is the one-shot listener that
catches that redirect: it answers only on 127.0.0.1, only for the exact path (and
`state`) it was started with, shows a small "you're signed in" page, hands the
result to the main thread once, and stops. Nothing else on the machine or the web
can use it: a request with the wrong host, path or state is refused, and it gives
up after five minutes.

Also here: Sign in with OpenRouter (PKCE, no registration needed), which returns an
OpenRouter key that belongs to you; it's saved like a pasted key.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import os
import secrets
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Callable
from urllib.parse import parse_qs, urlencode, urlsplit

import requests
from aqt import mw

TIMEOUT = 600   # seconds to finish signing in the browser


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def pkce() -> tuple[str, str]:
    """(verifier, S256 challenge)"""
    verifier = b64url(secrets.token_bytes(32))
    return verifier, b64url(hashlib.sha256(verifier.encode("ascii")).digest())


def open_browser(url: str) -> None:
    """Your default browser. (In test mode, LUMEN_TEST_OPEN_BROWSER=1 fetches the URL and follows
    its redirects instead, standing in for a person approving in a browser.)"""
    from . import vault

    if os.environ.get("LUMEN_TEST_OPEN_BROWSER") == "1" and vault.test_mode():
        def follow() -> None:
            try:
                requests.get(url, timeout=(5, 20), allow_redirects=True)
            except requests.RequestException:
                pass
        threading.Thread(target=follow, daemon=True).start()
        return
    from aqt.utils import openLink

    openLink(url)


# the page your browser shows when it comes back; the script then takes the code out of the address bar
_SCRIPT = 'history.replaceState(null, "", "/done");'
_CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'sha256-"
        + base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode() + "'; frame-ancestors 'none'; base-uri 'none'")


def _page(ok: bool, title: str, body: str) -> bytes:
    mark = ("<svg viewBox='0 0 52 52' width='52' height='52'><circle cx='26' cy='26' r='24' fill='#34c759'/>"
            "<path d='M15 27l7 7 15-16' fill='none' stroke='#fff' stroke-width='4.5' stroke-linecap='round' stroke-linejoin='round'/></svg>"
            if ok else
            "<svg viewBox='0 0 52 52' width='52' height='52'><circle cx='26' cy='26' r='24' fill='#ff9f0a'/>"
            "<path d='M26 15v14M26 36.5v.5' fill='none' stroke='#fff' stroke-width='4.5' stroke-linecap='round'/></svg>")
    return (
        "<!doctype html><html lang='en'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(title)} · Lumen</title><style>"
        ":root{color-scheme:light dark;--bg:#f2f2f7;--card:#fff;--fg:#1d1d1f;--fg2:#6e6e73}"
        "@media (prefers-color-scheme:dark){:root{--bg:#000;--card:#1c1c1e;--fg:#f5f5f7;--fg2:#98989d}}"
        "body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);"
        "font:16px/1.45 -apple-system,BlinkMacSystemFont,'SF Pro Text','Inter','Segoe UI',system-ui,sans-serif;color:var(--fg)}"
        ".c{background:var(--card);border-radius:20px;padding:36px 40px;max-width:380px;text-align:center;"
        "box-shadow:0 1px 2px rgba(0,0,0,.06),0 18px 50px rgba(0,0,0,.10)}"
        "h1{font-size:22px;font-weight:700;letter-spacing:-.02em;margin:16px 0 6px}p{margin:0;color:var(--fg2)}"
        f"</style></head><body><div class='c'>{mark}<h1>{html.escape(title)}</h1><p>{html.escape(body)}</p></div>"
        f"<script>{_SCRIPT}</script></body></html>"
    ).encode("utf-8")


class _Server(HTTPServer):
    allow_reuse_address = False   # (on Windows SO_REUSEADDR would let two programs share a port)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):   # Windows: no other program may bind this port too
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address) -> None:
        pass   # a browser closing a connection early is normal; never print (it would show an Anki error)


class Loopback:
    """One sign-in's listener. start() → the redirect URL to give the sign-in page;
    wait(on_done) → on_done(params, None) or on_done(None, reason), once, on the main thread."""

    def __init__(self, path: str, state: str | None = None, ports: tuple[int, ...] = (0,)) -> None:
        self.path, self.state, self.ports = path, state, ports
        self.port = 0
        self._server: HTTPServer | None = None
        self._done = threading.Event()
        self._lock = threading.Lock()   # the browser's callback and a cancel can arrive together
        self._result: tuple[dict | None, str | None] = (None, "cancelled")
        self._cb: Callable | None = None

    # ------------------------------------------------ listening
    def start(self) -> str:
        me = self

        class Handler(BaseHTTPRequestHandler):
            timeout = 10   # an idle connection (a browser's speculative preconnect) can't hold the listener

            def log_message(self, *a) -> None:   # never print request lines (they carry codes)
                pass

            def _send(self, status: int, body: bytes, page: bool = False) -> None:
                self.send_response(status)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("X-Content-Type-Options", "nosniff")
                if page:
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Security-Policy", _CSP)
                else:
                    self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                url = urlsplit(self.path)
                # only the browser coming back to exactly this address (a page elsewhere on the web
                # can't reach it through another host name, and other paths are not ours)
                if (self.headers.get("Host") != f"127.0.0.1:{me.port}" or not hmac.compare_digest(url.path, me.path)
                        or me._done.is_set()):
                    return self._send(404, b"Not found")
                q = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items() if len(v) == 1}
                if me.state is not None and not hmac.compare_digest(q.get("state", ""), me.state):
                    return self._send(400, b"This sign-in link is out of date. Go back to Anki and start again.")
                if q.get("error"):
                    self._send(200, _page(False, "Sign-in didn't finish", "Go back to Anki and try again when you're ready."), page=True)
                else:   # Anki still checks what came back, so this page doesn't claim it worked yet
                    self._send(200, _page(True, "Go back to Anki", "Lumen is finishing up there. You can close this tab."), page=True)
                me._finish(q, None)

            def do_POST(self) -> None:
                self._send(405, b"Method not allowed")

        last: Exception | None = None
        for port in self.ports:
            try:
                self._server = _Server(("127.0.0.1", port), Handler)
                break
            except OSError as e:
                last = e
        if self._server is None:
            raise OSError(f"no free port for signing in ({last})")
        self._server.timeout = 0.5
        self.port = self._server.server_address[1]
        threading.Thread(target=self._serve, name="lumen-signin", daemon=True).start()
        return f"http://127.0.0.1:{self.port}{self.path}"

    def _serve(self) -> None:
        end = time.monotonic() + TIMEOUT
        srv = self._server
        try:
            while not self._done.is_set():
                if time.monotonic() > end:
                    self._finish(None, "timeout")
                    break
                try:
                    srv.handle_request()   # one request at most, then look at the clock again
                except Exception:   # a broken connection: keep listening
                    pass
        finally:
            try:
                srv.server_close()
            except Exception:
                pass

    def _finish(self, params: dict | None, error: str | None) -> None:
        with self._lock:
            if self._done.is_set():
                return
            self._result = (params, error)
            self._done.set()
            cb = self._cb
        if cb:
            mw.taskman.run_on_main(lambda: cb(*self._result))

    def wait(self, on_done: Callable[[dict | None, str | None], None]) -> None:
        with self._lock:
            self._cb = on_done
            already = self._done.is_set()   # already back (a very fast browser)
        if already:
            mw.taskman.run_on_main(lambda: on_done(*self._result))

    def cancel(self) -> None:
        self._finish(None, "cancelled")


# ====================================================================== OpenRouter
OPENROUTER_SITE = "https://openrouter.ai"
_or: dict = {"lb": None}


def _or_site() -> str:
    from . import vault

    return vault.test_url("LUMEN_TEST_OPENROUTER_AUTH") or OPENROUTER_SITE


def _or_api() -> str:
    from . import vault

    return vault.test_url("LUMEN_TEST_OPENROUTER_BASE") or OPENROUTER_SITE + "/api/v1"


def openrouter_sign_in(done: Callable[[str | None, str | None], None], on_url: Callable[[str], None] | None = None) -> None:
    """Sign in with OpenRouter: done(key, None) or done(None, why), on the main thread.
    OpenRouter sends back only a code, so a random one-time path (128 bits) keeps other pages out."""
    openrouter_cancel()
    verifier, challenge = pkce()
    lb = Loopback(f"/openrouter/{secrets.token_urlsafe(16)}")
    try:
        callback = lb.start()
    except OSError:
        done(None, "Couldn't start signing in on this computer. Try again in a moment.")
        return
    _or["lb"] = lb

    def back(params: dict | None, error: str | None) -> None:
        if _or.get("lb") is lb:
            _or["lb"] = None
        if error == "cancelled":
            return done(None, None)
        if error == "timeout":
            return done(None, "Sign-in timed out. Start again when you're ready.")
        code = (params or {}).get("code", "")
        if not code:
            return done(None, "OpenRouter didn't finish signing in. Try again.")

        def exchange() -> str:
            r = requests.post(f"{_or_api()}/auth/keys", timeout=(6, 30), allow_redirects=False,
                              headers={"User-Agent": "Lumen", "X-OpenRouter-Title": "Lumen"},
                              json={"code": code, "code_verifier": verifier, "code_challenge_method": "S256"})
            if not r.ok:
                raise RuntimeError(f"OpenRouter said no ({r.status_code}). Try signing in again.")
            key = (r.json() or {}).get("key") or ""
            if not key.startswith("sk-or-") and not _or_site().startswith("http://"):
                raise RuntimeError("OpenRouter didn't send a key. Try signing in again.")
            return key

        def finished(fut) -> None:
            try:
                done(fut.result(), None)
            except requests.RequestException:
                done(None, "Couldn't reach OpenRouter to finish signing in. Check your internet and try again.")
            except Exception as e:  # noqa: BLE001
                done(None, str(e))

        mw.taskman.run_in_background(exchange, finished, uses_collection=False)

    lb.wait(back)
    url = f"{_or_site()}/auth?" + urlencode({"callback_url": callback, "code_challenge": challenge,
                                             "code_challenge_method": "S256"})
    if on_url:
        on_url(url)   # "Didn't open? Copy the link"
    open_browser(url)


def openrouter_cancel() -> None:
    lb = _or.get("lb")
    if lb:
        _or["lb"] = None
        lb.cancel()
