"""The Phone remote's rules, with no Anki and no network: request checks, pairing, signed
requests, rate limits, the state the phone sees, and which network address to use.

phone_server.py is the glue that runs these on a real socket inside Anki. Everything here is
plain Python (3.9) and is tested by tests/test_phone_remote.py.

Pairing, in short (spec 4.4):
1. Anki shows a QR link http://IP:PORT/#k=P with a 128-bit secret P, or a 12-character code.
   The part after # never leaves the phone.
2. The phone asks /api/hello for a one-time challenge C and proves it knows P (or the code) with
   HMAC-SHA256(P, "pair|" + C). P and the code are single use and last 5 minutes.
3. Both sides derive the session key K = HMAC-SHA256(P, "session|" + sid + "|" + C). Every later
   request is signed with K over method, path with query, a strictly increasing number and the body.
4. A remembered phone resumes with a fresh challenge and gets a fresh key for this run; the stored
   key never signs commands itself.

Never log P, codes, session ids, keys or signatures.
"""

from __future__ import annotations

import hashlib
import hmac
import html as _html
import ipaddress
import json
import re
import secrets
import threading
import time
from html.parser import HTMLParser

# ====================================================================== constants
PORTS = tuple(range(28480, 28490))
# never ours: Lumen MCP, AnkiConnect, Ankimote
FORBIDDEN_PORTS = frozenset(list(range(28462, 28472)) + [8765] + list(range(61300, 61500)))

SECRET_TTL = 300          # P and the typed code: 5 minutes, single use
CHALLENGE_TTL = 60        # /api/hello's challenge: 60 s, single use
MAX_CHALLENGES = 32
MAX_PHONES = 2            # a third needs Allow in Anki
SESSION_MAX = 12 * 3600
REMEMBER_DAYS = 30
MAX_REMEMBERED = 2
WRONG_PROOFS_BURN = 10    # wrong proofs in one pairing window: P and the code are replaced
BURN_TOAST_GAP = 600      # at most one "wrong code" toast per 10 minutes
MAX_BODY = 2048
LONG_POLL = 25.0
SOCKET_TIMEOUT = 30
MAX_CONNECTIONS = 16
MAX_POLLS = 2             # open long polls per session
CODE_LEN = 12
AUTO_STOP_CHOICES = (5, 15, 30, 60)
CARD_TEXT_MAX = 2000
CARD_HTML_TEXT_MAX = 6000  # characters of text per side in the card view (tags don't count)
MAX_IMAGES = 16            # pictures per card the phone may ask for
MEDIA_MAX = 5 * 1024 * 1024
MAX_DECKS = 600

CROCKFORD = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"

STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/phone.js": ("phone.js", "text/javascript; charset=utf-8"),
    "/phone.css": ("phone.css", "text/css; charset=utf-8"),
    "/manifest.webmanifest": ("manifest.webmanifest", "application/manifest+json"),
    "/icon-180.png": ("icon-180.png", "image/png"),
    "/icon-512.png": ("icon-512.png", "image/png"),
}
API = {
    ("GET", "/api/hello"): "hello",
    ("POST", "/api/pair"): "pair",
    ("POST", "/api/resume"): "resume",
    ("GET", "/api/state"): "state",
    ("POST", "/api/cmd"): "cmd",
    ("GET", "/api/decks"): "decks",
    ("POST", "/api/deck"): "deck",
    ("GET", "/api/media"): "media",
}
SIGNED = frozenset(("state", "cmd", "decks", "deck", "media"))
# the only queries allowed, by route (the query is part of what gets signed)
QUERIES = {"state": re.compile(r"since=[0-9]{1,17}"), "media": re.compile(r"c=[1-9][0-9]{0,18}&i=[0-9]{1,2}")}
OPEN_LIMITED = frozenset(("hello", "pair", "resume"))

CSP = ("default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
HEADERS = {
    "Content-Security-Policy": CSP,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "X-Frame-Options": "DENY",
}

# phone commands (spec 4.6), plus the two that manage this phone itself
REMOTE_CMDS = ("show_answer", "answer", "undo", "pause", "start", "back", "replay_audio")
SELF_CMDS = ("remember", "forget")
_CMD_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SID = re.compile(r"^[0-9a-f]{32}$")
_HEX64 = re.compile(r"^[0-9a-f]{64}$")
_SEQ = re.compile(r"^[1-9][0-9]{0,16}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


# ====================================================================== crypto
def _b(x) -> bytes:
    return x if isinstance(x, (bytes, bytearray)) else str(x).encode("utf-8")


def mac(key, msg) -> bytes:
    """HMAC-SHA256."""
    return hmac.new(_b(key), _b(msg), hashlib.sha256).digest()


def mac_hex(key, msg) -> str:
    return mac(key, msg).hex()


def pair_proof(secret: str, challenge: str) -> str:
    return mac_hex(secret, "pair|" + challenge)


def session_key(secret, sid: str, challenge: str) -> bytes:
    return mac(secret, "session|" + sid + "|" + challenge)


def resume_proof(key: bytes, challenge: str) -> str:
    return mac_hex(key, "resume|" + challenge)


def sign(key: bytes, method: str, target: str, seq, body: bytes = b"") -> str:
    return mac_hex(key, _b(f"{method}|{target}|{seq}|") + _b(body))


def new_secret() -> str:
    return secrets.token_urlsafe(16)   # 128 bits


def new_code() -> str:
    """12 Crockford base32 characters: 60 bits."""
    return "".join(secrets.choice(CROCKFORD) for _ in range(CODE_LEN))


def format_code(code: str) -> str:
    return "-".join(code[i:i + 4] for i in range(0, len(code), 4))


def normalize_code(text) -> str:
    """What a person typed, as the code: upper case, no dashes or spaces; O reads as 0, I and L as 1."""
    s = re.sub(r"[\s\-_.]", "", str(text or "")).upper()
    return s.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


# ====================================================================== request checks
def split_target(target: str) -> tuple:
    path, _, query = str(target or "").partition("?")
    return path, query


def check_request(method: str, target: str, headers, bound_ip: str, port: int) -> tuple:
    """(status, route). status 0 means go on; route is "static:<path>" or an API route name.
    In order: Host, Origin, the path list, then what a POST must look like."""
    want = f"{bound_ip}:{port}"
    hosts = _all(headers, "Host")
    if len(hosts) != 1 or hosts[0] != want:
        return 403, None
    origins = _all(headers, "Origin")
    if origins and (len(origins) != 1 or origins[0] != "http://" + want):
        return 403, None
    path, query = split_target(target)
    route = None
    if method == "GET" and path in STATIC and not query:
        route = "static:" + path
    elif (method, path) in API:
        route = API[(method, path)]
        if query and not (route in QUERIES and QUERIES[route].fullmatch(query)):
            route = None
        elif route == "media" and not query:
            route = None
    if route is None:
        return 404, None
    if _all(headers, "Transfer-Encoding"):
        return 400, None
    length = _all(headers, "Content-Length")
    if method == "POST":
        ctype = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            return 415, None
        if len(length) != 1 or not re.fullmatch(r"[0-9]{1,6}", length[0] or ""):
            return 411, None
        if int(length[0]) > MAX_BODY:
            return 413, None
    elif length and length != ["0"]:
        return 400, None
    return 0, route


def _all(headers, name: str) -> list:
    try:
        got = headers.get_all(name)
    except AttributeError:
        v = headers.get(name)
        got = None if v is None else [v]
    return [str(x) for x in (got or [])]


def parse_json(raw: bytes):
    try:
        v = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return v if isinstance(v, dict) else None


def parse_cmd(body) -> dict | None:
    """{id, cmd, cid?, ease?} checked strictly, or None."""
    if not isinstance(body, dict):
        return None
    cid_ = body.get("id")
    cmd = body.get("cmd")
    if not isinstance(cid_, str) or not _CMD_ID.match(cid_):
        return None
    if cmd not in REMOTE_CMDS and cmd not in SELF_CMDS:
        return None
    out = {"id": cid_, "cmd": cmd, "cid": None, "ease": None}
    if body.get("cid") is not None:
        c = body["cid"]
        if isinstance(c, bool) or not isinstance(c, int) or c <= 0 or c > 2 ** 63:
            return None
        out["cid"] = c
    if cmd == "answer":
        e = body.get("ease")
        if isinstance(e, bool) or not isinstance(e, int) or not 1 <= e <= 4:
            return None
        out["ease"] = e
    return out


def parse_deck(body) -> dict | None:
    """{id, did} for POST /api/deck, checked strictly, or None."""
    if not isinstance(body, dict):
        return None
    cid_, did = body.get("id"), body.get("did")
    if not isinstance(cid_, str) or not _CMD_ID.match(cid_):
        return None
    if isinstance(did, bool) or not isinstance(did, int) or did <= 0 or did > 2 ** 63:
        return None
    return {"id": cid_, "did": did}


def parse_media_query(query: str):
    """(cid, index) from "c=<cid>&i=<n>", or None."""
    m = re.fullmatch(r"c=([1-9][0-9]{0,18})&i=([0-9]{1,2})", query or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2))


# ====================================================================== rate limits
class Window:
    """At most `limit` events per `period` seconds for each key."""

    def __init__(self, limit: int, period: float = 60.0, clock=time.monotonic) -> None:
        self.limit, self.period, self.clock = limit, period, clock
        self._hits: dict = {}
        self._lock = threading.Lock()

    def allow(self, key="*") -> bool:
        now = self.clock()
        with self._lock:
            if len(self._hits) > 256:   # forget idle keys
                for k in [k for k, v in self._hits.items() if not v or v[-1] <= now - self.period]:
                    del self._hits[k]
            hits = [t for t in self._hits.get(key, []) if t > now - self.period]
            if len(hits) >= self.limit:
                self._hits[key] = hits
                return False
            hits.append(now)
            self._hits[key] = hits
            return True


class Bucket:
    """A token bucket: `rate` per second, holding at most `burst`."""

    def __init__(self, rate: float = 10.0, burst: float = 10.0, clock=time.monotonic) -> None:
        self.rate, self.burst, self.clock = rate, burst, clock
        self.tokens, self.t = burst, clock()

    def take(self) -> bool:
        now = self.clock()
        self.tokens = min(self.burst, self.tokens + (now - self.t) * self.rate)
        self.t = now
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


class Limits:
    """The open endpoints (hello, pair, resume): 5 a minute from one address, 20 a minute overall."""

    def __init__(self, clock=time.monotonic) -> None:
        self.per_ip = Window(5, 60, clock)
        self.overall = Window(20, 60, clock)

    def allow(self, route: str, ip: str) -> bool:
        if route not in OPEN_LIMITED:
            return True
        return self.per_ip.allow((route, ip)) and self.overall.allow(route)


# ====================================================================== who is it
_DEVICES = (("iPad", "iPad"), ("iPhone", "iPhone"), ("Android", "Android"))
_BROWSERS = (("SamsungBrowser", "Samsung"), ("EdgiOS", "Edge"), ("EdgA", "Edge"), ("Edg/", "Edge"),
             ("FxiOS", "Firefox"), ("Firefox", "Firefox"), ("CriOS", "Chrome"), ("Chrome", "Chrome"),
             ("Safari", "Safari"))
LABELS = frozenset([f"{d} {b}" for _, d in _DEVICES for b in ("Safari", "Chrome", "Firefox", "Edge", "Samsung")]
                   + [d for _, d in _DEVICES] + ["A phone"])


def label_for(user_agent: str, claimed=None) -> str:
    """A short name for the phone ("iPhone Safari"). The phone's own guess is used only when it is
    one of the known labels (an iPad asks for the desktop site and looks like a Mac to the server)."""
    if isinstance(claimed, str) and claimed in LABELS and claimed != "A phone":
        return claimed
    ua = str(user_agent or "")
    dev = next((name for key, name in _DEVICES if key in ua), "")
    if not dev:
        return "A phone"
    br = next((name for key, name in _BROWSERS if key in ua), "")
    return f"{dev} {br}".strip()


# ====================================================================== sessions and pairing
class Session:
    __slots__ = ("sid", "key", "label", "device", "created", "seen", "seq", "polls", "bucket", "media", "rsid")

    def __init__(self, sid: str, key: bytes, label: str, device: str, now: float, rsid: str = "") -> None:
        self.sid, self.key, self.label, self.device = sid, key, label, device
        self.created = self.seen = now
        self.seq = 0
        self.polls = 0
        self.bucket = Bucket()
        self.media = Bucket(rate=8.0, burst=24.0)   # pictures have their own bucket, so they never starve commands
        self.rsid = rsid   # the remembered phone this session came from, if any


class Pairing:
    """Secrets, challenges and sessions for one run of the remote. Thread-safe; the clock can be injected.
    `remembered` is a dict sid -> {"k": hex, "label": str, "expires": epoch}, kept by the caller (vault)."""

    def __init__(self, clock=time.time, remembered: dict | None = None) -> None:
        self.clock = clock
        self.lock = threading.RLock()
        self.secret = ""
        self.code = ""
        self.made = 0.0
        self.wrong = 0
        self.burned_toast_at = -1e18
        self.challenges: dict = {}
        self.sessions: dict = {}
        self.remembered: dict = dict(remembered or {})

    # ---------------------------------------------------- the secret on screen
    def fresh(self, force: bool = False) -> bool:
        """Make a new P and code if there are none, they expired, or force. True if they changed."""
        with self.lock:
            now = self.clock()
            if force or not self.secret or now - self.made >= SECRET_TTL:
                self.secret, self.code, self.made, self.wrong = new_secret(), new_code(), now, 0
                return True
            return False

    def expire(self) -> None:
        """No pairing until fresh() again (the window is closed and the old code ran out)."""
        with self.lock:
            self.secret = self.code = ""

    def live_secrets(self) -> list:
        with self.lock:
            if not self.secret or self.clock() - self.made >= SECRET_TTL:
                return []
            return [self.secret, self.code]

    def expires_in(self) -> float:
        with self.lock:
            return max(0.0, SECRET_TTL - (self.clock() - self.made)) if self.secret else 0.0

    # ---------------------------------------------------- challenges
    def hello(self) -> str:
        with self.lock:
            now = self.clock()
            for c in [c for c, t in self.challenges.items() if t <= now]:
                del self.challenges[c]
            while len(self.challenges) >= MAX_CHALLENGES:
                del self.challenges[next(iter(self.challenges))]
            c = secrets.token_urlsafe(16)
            self.challenges[c] = now + CHALLENGE_TTL
            return c

    def pending(self, within: float) -> bool:
        """A phone is part way through joining: it asked for a challenge in the last `within` seconds and
        hasn't used it yet (pairing or resuming uses it up at once)."""
        with self.lock:
            now = self.clock()
            return any(now - (t - CHALLENGE_TTL) < within for t in self.challenges.values() if t > now)

    def _take(self, c) -> bool:
        if not isinstance(c, str) or not _TOKEN.match(c):
            return False
        t = self.challenges.pop(c, None)
        return t is not None and t > self.clock()

    # ---------------------------------------------------- pairing
    def check_pair(self, c, proof) -> dict:
        """Step 1 of /api/pair: {"ok": True, "secret": s} or {"ok": False, "why": ..., "burned": bool}.
        A right proof uses up P and the code (new ones are made for the next phone)."""
        with self.lock:
            if not self._take(c):
                return {"ok": False, "why": "challenge", "burned": False}
            if not isinstance(proof, str) or not _HEX64.match(proof):
                return self._wrong()
            for s in self.live_secrets():
                if hmac.compare_digest(pair_proof(s, c), proof):
                    self.secret = self.code = ""
                    return {"ok": True, "secret": s}
            return self._wrong()

    def _wrong(self) -> dict:
        self.wrong += 1
        burned = toast = False
        if self.wrong >= WRONG_PROOFS_BURN and self.secret:
            self.secret = self.code = ""
            self.wrong = 0
            burned = True
            now = self.clock()
            if now - self.burned_toast_at >= BURN_TOAST_GAP:
                self.burned_toast_at = now
                toast = True
        return {"ok": False, "why": "proof", "burned": burned, "toast": toast}

    def needs_approval(self, device: str) -> bool:
        with self.lock:
            self.prune()
            others = {s.device for s in self.sessions.values() if s.device != device}
            return len(others) >= MAX_PHONES

    def open_session(self, secret, c: str, device: str, label: str, rsid: str = "") -> Session:
        with self.lock:
            # one session per phone: pairing again replaces the old one
            for sid in [sid for sid, s in self.sessions.items() if s.device == device]:
                del self.sessions[sid]
            sid = secrets.token_hex(16)
            s = Session(sid, session_key(secret, sid, c), label, device, self.clock(), rsid)
            self.sessions[sid] = s
            return s

    # ---------------------------------------------------- remembered phones
    def check_resume(self, c, rsid, proof) -> dict:
        with self.lock:
            if not self._take(c):
                return {"ok": False, "why": "challenge"}
            self.prune()
            rec = self.remembered.get(rsid) if isinstance(rsid, str) and _SID.match(rsid) else None
            if rec is None or not isinstance(proof, str) or not _HEX64.match(proof):
                return {"ok": False, "why": "unknown"}
            try:
                k = bytes.fromhex(rec.get("k", ""))
            except ValueError:
                return {"ok": False, "why": "unknown"}
            if not hmac.compare_digest(resume_proof(k, c), proof):
                return {"ok": False, "why": "proof"}
            return {"ok": True, "key": k, "label": rec.get("label") or "A phone"}

    def remember(self, sess: Session) -> dict:
        """Keep this phone for 30 days (at most 2; the oldest goes). Returns the new remembered dict."""
        with self.lock:
            if sess.rsid and sess.rsid in self.remembered:
                return dict(self.remembered)
            self.prune()
            self.remembered[sess.sid] = {"k": sess.key.hex(), "label": sess.label,
                                         "expires": int(self.clock() + REMEMBER_DAYS * 86400)}
            sess.rsid = sess.sid
            while len(self.remembered) > MAX_REMEMBERED:
                oldest = min(self.remembered, key=lambda k: self.remembered[k].get("expires", 0))
                del self.remembered[oldest]
            return dict(self.remembered)

    def forget_phone(self, sess: Session) -> dict:
        with self.lock:
            self.remembered.pop(sess.rsid, None)
            self.sessions.pop(sess.sid, None)
            return dict(self.remembered)

    def forget_all(self) -> None:
        with self.lock:
            self.remembered.clear()

    # ---------------------------------------------------- signed requests
    def verify(self, method: str, target: str, headers, body: bytes):
        """The session for a correctly signed, fresh request, or None (answer 401 with no body)."""
        sid = (headers.get("X-Lumen-Sid") or "").strip()
        seq = (headers.get("X-Lumen-Seq") or "").strip()
        sig = (headers.get("X-Lumen-Sig") or "").strip().lower()
        if not _SID.match(sid) or not _SEQ.match(seq) or not _HEX64.match(sig):
            return None
        with self.lock:
            self.prune()
            s = self.sessions.get(sid)
            if s is None:
                return None
            if not hmac.compare_digest(sign(s.key, method, target, seq, body), sig):
                return None
            n = int(seq)
            if n <= s.seq:   # a replay, or a request older than one already seen
                return None
            s.seq = n
            s.seen = self.clock()
            return s

    def prune(self) -> None:
        with self.lock:
            now = self.clock()
            for sid in [sid for sid, s in self.sessions.items() if now - s.created > SESSION_MAX]:
                del self.sessions[sid]
            for k in [k for k, r in self.remembered.items() if float(r.get("expires", 0)) <= now]:
                del self.remembered[k]

    def drop(self, sid: str) -> None:
        with self.lock:
            self.sessions.pop(sid, None)

    def phones(self) -> list:
        with self.lock:
            self.prune()
            return [{"sid": s.sid, "label": s.label, "since": s.created, "seen": s.seen}
                    for s in sorted(self.sessions.values(), key=lambda x: x.created)]

    def last_seen(self) -> float:
        with self.lock:
            return max([s.seen for s in self.sessions.values()] or [0.0])

    def clear(self) -> None:
        """The remote stopped: every session, challenge and secret goes (remembered phones stay)."""
        with self.lock:
            self.sessions.clear()
            self.challenges.clear()
            self.secret = self.code = ""


# ====================================================================== the state the phone sees
class StateBox:
    """The latest state and a counter that goes up when it changes; long polls wait on it."""

    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.seq = int(time.time()) % 100000 * 1000   # a new run never repeats a recent run's numbers
        self.state: dict = {"mode": "elsewhere"}
        self._json = ""
        self.kicks = 0

    def set(self, state: dict) -> bool:
        j = json.dumps(state, sort_keys=True)
        with self.cond:
            if j == self._json:
                return False
            self._json = j
            self.state = state
            self.seq += 1
            self.cond.notify_all()
            return True

    def kick(self) -> None:
        """Wake every waiting poll (a phone was disconnected, or the remote is stopping)."""
        with self.cond:
            self.kicks += 1
            self.cond.notify_all()

    def wait(self, since, timeout: float = LONG_POLL) -> tuple:
        """(seq, state): at once if the state moved past `since`, else when it changes, is kicked or times out."""
        end = time.monotonic() + timeout
        with self.cond:
            kicks = self.kicks
            while since is not None and self.seq == since and self.kicks == kicks:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.cond.wait(left)
            return self.seq, dict(self.state)


def mode_for(ctx: dict, running: bool = True) -> str:
    if not running:
        return "off"
    if ctx.get("finale"):
        return "finale"
    if ctx.get("game"):
        return "game"
    return {"review": "review", "overview": "overview", "deckBrowser": "decks"}.get(ctx.get("state"), "elsewhere")


def shape_state(ctx: dict, extra: dict, show_card: bool, running: bool = True, media_out: list | None = None) -> dict:
    """What /api/state returns (without seq). ctx: remote_actions.context(); extra: progress, labels,
    card (q/a html), audio, deck, due, read by the server on the main thread. media_out, when given,
    gets the card's picture file names in the order the card view numbers them (never sent)."""
    mode = mode_for(ctx, running)
    out = {"mode": mode}
    if mode == "off":
        return out
    can = ctx.get("can_undo")
    out["canUndo"] = True if can is None else bool(can)
    out["modal"] = bool(ctx.get("modal"))
    if mode == "review":
        side = ctx.get("side")
        if side in ("question", "answer"):
            out["side"] = side
        if ctx.get("cid"):
            out["cid"] = int(ctx["cid"])
        prog = extra.get("progress")
        if isinstance(prog, dict):
            out["progress"] = {"done": max(0, int(prog.get("done") or 0)), "left": max(0, int(prog.get("left") or 0))}
        labels = extra.get("labels")
        if isinstance(labels, (list, tuple)) and len(labels) == 4 and all(isinstance(x, str) for x in labels):
            out["labels"] = [x[:16] for x in labels]
        if extra.get("audio") and side in ("question", "answer"):
            out["audio"] = True   # (Replay plays it on the computer)
        if show_card and side in ("question", "answer"):
            out["card"] = card_view(extra.get("q") or "", extra.get("a") or "", side, media_out, extra.get("noise"))
    if mode == "overview":
        due = extra.get("due")
        if isinstance(due, (list, tuple)) and len(due) == 3:
            try:
                out["due"] = [max(0, int(x)) for x in due]
            except (TypeError, ValueError):
                pass
    # the deck's own name (the phone can switch decks, so it sees names anyway), never the folders above it:
    # a long AnKing path is noise on a phone, and cut at 120 characters it could lose the name itself
    if mode in ("review", "overview") and extra.get("deck"):
        out["deck"] = deck_leaf(str(extra["deck"]))[:120]
    return out


def deck_leaf(name: str) -> str:
    """"AnKing Test::Step 1::Cardio" -> "Cardio" (plain text)."""
    parts = [p for p in plain(name).split("::") if p.strip()]
    return parts[-1].strip() if parts else ""


def card_view(q_html: str, a_html: str, side: str, media_out: list | None = None, noise=None) -> dict:
    """The card for the phone: {"q": html, "a"?: html, "solo"?: True, "n": pictures}.
    Both sides go through clean_html() (an allowlist). "solo": the answer stands on its own (a cloze, or a
    back template without the question), so the phone shows only it on the answer side. noise: the card's
    tags and deck paths, which a template may print (they go: see clean_html), and the note's fields."""
    media = media_out if media_out is not None else []
    card: dict = {"q": clean_html(q_html, media, noise=noise)}
    if side == "answer":
        parts = _ANSWER_HR.split(a_html or "", maxsplit=1)
        if len(parts) == 2:
            card["a"] = clean_html(parts[1], media, noise=noise)
        else:
            card["a"] = clean_html(a_html or "", media, noise=noise)
            card["solo"] = True
    card["n"] = len(media)
    return card


# ====================================================================== card text: plain words only
_ANSWER_HR = re.compile(r"<hr[^>]*id\s*=\s*[\"']?answer[\"']?[^>]*>", re.I)
_AV = re.compile(r"\[sound:[^\]]*\]|\[anki:tts[^\]]*\].*?\[/anki:tts\]|\[\[type:[^\]]*\]\]|\[anki:play:[^\]]*\]",
                 re.I | re.S)


def answer_part(answer_html: str) -> str:
    parts = _ANSWER_HR.split(answer_html or "", maxsplit=1)
    return parts[1] if len(parts) == 2 else (answer_html or "")


class _Text(HTMLParser):
    SKIP = frozenset(("script", "style", "audio", "video", "object", "embed", "iframe", "svg", "math",
                      "template", "noscript", "canvas", "select", "button", "input", "textarea", "head", "title"))
    BREAK = frozenset(("br", "p", "div", "li", "tr", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "ul", "ol",
                       "table", "blockquote", "pre", "section", "article", "dt", "dd"))

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list = []
        self.skip = 0

    def handle_starttag(self, tag, attrs) -> None:
        if tag in self.SKIP:
            if tag not in ("input", "button"):
                self.skip += 1
            return
        if tag in self.BREAK:
            self.out.append("\n")

    def handle_startendtag(self, tag, attrs) -> None:
        if tag in self.BREAK:
            self.out.append("\n")

    def handle_endtag(self, tag) -> None:
        if tag in self.SKIP:
            if tag not in ("input", "button") and self.skip:
                self.skip -= 1
            return
        if tag in self.BREAK:
            self.out.append("\n")

    def handle_data(self, data) -> None:
        if not self.skip:
            self.out.append(data)


def plain(text: str) -> str:
    p = _Text()
    try:
        p.feed(str(text or ""))
        p.close()
    except Exception:   # noqa: BLE001  (a broken card never breaks the remote)
        return ""
    s = "".join(p.out)
    s = _html.unescape(s)   # (anything the parser left)
    s = re.sub(r"[ \t\r\f\v ]+", " ", s)
    s = re.sub(r" *\n[ \n]*", "\n", s)
    s = re.sub(r"\n{3,}", "\n\n", s)
    return s.strip()


def card_text(card_html: str, limit: int = CARD_TEXT_MAX) -> str:
    """A card's side as plain text: no tags, scripts, pictures or sound; at most 2,000 characters."""
    s = plain(_AV.sub(" ", str(card_html or "")))
    s = "".join(ch for ch in s if ch in "\n\t" or (ord(ch) >= 32 and not 0x7f <= ord(ch) < 0xa0))
    if len(s) > limit:
        s = s[:limit - 1].rstrip() + "…"
    return s


# ====================================================================== card html: an allowlist
IMG_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp",
             "avif": "image/avif", "bmp": "image/bmp"}
_KEEP = frozenset(("b", "strong", "i", "em", "u", "s", "sub", "sup", "br", "p", "div", "span", "ul", "ol", "li",
                   "table", "thead", "tbody", "tfoot", "tr", "td", "th", "hr", "blockquote", "pre", "code", "h1", "h2",
                   "h3", "h4", "small", "mark", "ruby", "rt", "rp", "img"))
_RENAME = {"strike": "s", "del": "s", "ins": "u", "h5": "h4", "h6": "h4", "center": "div", "section": "div",
           "article": "div", "header": "div", "footer": "div", "figure": "div", "figcaption": "div", "dl": "div",
           "dt": "div", "dd": "div", "details": "div", "summary": "div", "aside": "div", "main": "div", "nav": "div",
           "address": "div", "big": "span", "font": "span", "tt": "code", "kbd": "code", "samp": "code", "var": "i",
           "cite": "i", "dfn": "i", "q": "span", "abbr": "span", "label": "span"}
_VOID = frozenset(("br", "hr", "img", "wbr", "input", "meta", "link", "col", "area", "base", "source", "track", "param",
                   "embed", "keygen"))
_DROP = frozenset(("script", "style", "head", "title", "template", "noscript", "iframe", "frame", "frameset", "object",
                   "embed", "applet", "svg", "math", "audio", "video", "canvas", "select", "textarea", "button",
                   "input", "form", "map", "picture", "source", "track", "dialog", "xmp", "plaintext", "noembed",
                   "noframes", "portal", "slot"))
_CLASSES = frozenset(("cloze", "cloze-inactive"))
_HIDDEN = re.compile(r"display\s*:\s*none|visibility\s*:\s*hidden", re.I)
_SCHEME = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)
# a template's own tag and deck panels (AnKing's #tags-container, a "deck" or "breadcrumbs" line): on the computer
# a script turns them into small buttons or the note's CSS hides them; on the phone they'd be a wall of folder paths
_NOISE_NAME = re.compile(r"^(?:tags|deck|decks|subdeck|deck-?path|breadcrumbs?)(?:[-_]?(?:container|list|box|wrap(?:per)?|area|bar|name|path|title|line))?$",
                         re.I)
# output that already ends a line (a dropped button adds a break only after words that would run on)
_BREAKS = re.compile(r"^(?:<br>|<hr>|</(?:p|div|li|ul|ol|table|tr|blockquote|pre|h[1-4])>)$")
# what may sit around printed tags and deck paths in a line of their own ("Tags: a::b · c::d")
_NOISE_REST = re.compile(r"^(?:[\s,;|·•/›>»:#()\[\]-]|tags?|deck|subdeck)*$", re.I)
# an element of the cleaned card that holds the card's own words for sure: a cloze (its answer, or another cloze's
# text), and a table cell
_CLOZE_OUT = re.compile(r'^<[a-z0-9]+ class="cloze')
_CELL_OUT = re.compile(r"^<t[dh][\s>]")
_SPACES = re.compile(r"\s+")


def media_name(src) -> str:
    """A picture's file name in the collection's media folder, or "" when it isn't one Lumen will send:
    no web or data address, no folders, no hidden files, a picture type only."""
    from urllib.parse import unquote

    s = str(src or "").strip()
    if not s or _SCHEME.match(s) or s.startswith(("/", "\\", "//")):
        return ""
    s = unquote(s)
    if not s or len(s) > 200 or "/" in s or "\\" in s or s.startswith(".") or "\x00" in s or ":" in s:
        return ""
    if any(ord(ch) < 32 for ch in s):
        return ""
    ext = s.rsplit(".", 1)[-1].lower() if "." in s else ""
    return s if ext in IMG_TYPES else ""


def prints_field(template: str, *names: str) -> bool:
    """The card's template uses one of these special fields ({{Tags}}, {{text:Tags}}, {{#Deck}}...): only then can
    the card show them, so only then are they left out (phone_server._card_noise)."""
    alt = "|".join(re.escape(n) for n in names)
    return re.search(r"\{\{\s*[#^/]?\s*(?:[^{}:]*:)*\s*(?:" + alt + r")\s*\}\}", str(template or ""), re.I) is not None


def _noise_test(noise):
    """A test for text that is nothing but what a template printed about the card: its tags and deck paths, whole
    words (whitespace around them), maybe with a label or separators. It takes at least one path with "::", or every
    one of the note's plain tags (two or more), the way {{Tags}} prints them: so one ordinary word that happens to be
    a tag ("Paris") stays, and in a table cell only paths count. Text that is in the note's own fields is the card's
    content, never noise: a cloze answer or a table cell can be made of tag words ("left heart failure").
    noise: {"tags": [...], "decks": [...], "fields": [the note's fields, html]}, or just a list of tags."""
    if isinstance(noise, dict):
        tags, decks, fields = noise.get("tags") or [], noise.get("decks") or [], noise.get("fields") or []
    else:
        tags, decks, fields = noise or [], [], []
    tags = [str(x).strip() for x in tags if str(x).strip()][:80]
    decks = [str(x).strip() for x in decks if str(x).strip()][:8]
    items = sorted(set(tags + decks), key=len, reverse=True)
    if not items:
        return None
    plain = {x for x in tags if "::" not in x}
    pats = [(re.compile(r"(?<!\S)" + re.escape(x) + r"(?!\S)"), x) for x in items]
    own: list = []   # the fields' words run together (made the first time a line looks like noise)

    def in_fields(text: str) -> bool:
        if not own:
            raw = " ".join(str(f) for f in fields)[:400000]
            own.append(_SPACES.sub("", _html.unescape(re.sub(r"<[^>]*>", " ", raw))))
        key = _SPACES.sub("", text)
        return bool(key) and key in own[0]

    def test(text: str, cell: bool = False) -> bool:
        s = str(text or "")
        if not s.strip():
            return False
        paths, hit = 0, set()
        for pat, x in pats:
            s, k = pat.subn(" ", s)
            if k and "::" in x:
                paths += k
            elif k and x in plain:
                hit.add(x)
        if _NOISE_REST.match(s) is None:
            return False
        if not paths and (cell or len(plain) < 2 or hit != plain):
            return False
        return not in_fields(str(text))

    return test


class _Clean(HTMLParser):
    def __init__(self, media: list, limit: int, noise=None) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list = []
        self.stack: list = []      # open tags we wrote
        self.marks: list = []      # for each: where it starts in out and in text (to take it out again)
        self.text: list = []       # the words written so far
        self.skip: list = []       # [tag, depth] while inside something dropped
        self.media = media
        self.left = limit
        self.full = False
        self.noise = _noise_test(noise)
        self.dropped = 0           # lines of tags or deck paths left out so far

    def _close(self, t: str) -> None:
        """Close the innermost open tag. A block that turned out to hold only tags or deck paths goes, and so
        does one left empty (or holding just its "Tags:" label) now that they're gone; a picture or a cloze keeps
        it, and in one with a table cell only paths count."""
        o, w, d = self.marks.pop()
        words = "".join(self.text[w:])
        if self.noise is not None and not any(_CLOZE_OUT.match(x) for x in self.out[o:]) and (
                self.noise(words, cell=any(_CELL_OUT.match(x) for x in self.out[o:])) or (
                self.dropped > d and _NOISE_REST.match(words) and not any(x.startswith("<img") for x in self.out[o:]))):
            del self.out[o:]
            del self.text[w:]
            return
        self.out.append(f"</{t}>")

    def _attrs(self, tag: str, attrs) -> str:
        a = dict((k.lower(), v or "") for k, v in attrs if k)
        out = ""
        classes = [c for c in a.get("class", "").split() if c in _CLASSES]
        if classes and tag in ("span", "div", "p", "b", "strong", "i", "em", "u", "mark"):
            out += ' class="' + " ".join(dict.fromkeys(classes)) + '"'
        if tag in ("td", "th"):
            for k in ("colspan", "rowspan"):
                v = a.get(k, "")
                if v.isdigit() and 1 < int(v) <= 20:
                    out += f' {k}="{int(v)}"'
        return out

    def handle_starttag(self, tag, attrs) -> None:
        tag = tag.lower()
        if self.skip:
            if tag == self.skip[-1][0] and tag not in _VOID:
                self.skip[-1][1] += 1
            return
        if self.full:
            return
        a = dict((k.lower(), v or "") for k, v in attrs if k)
        hidden = "hidden" in a or _HIDDEN.search(a.get("style", "")) is not None
        noise = any(_NOISE_NAME.match(n) for n in [a.get("id", "").strip()] + a.get("class", "").split() if n)
        if tag in _DROP or hidden or noise:
            if tag == "button" and not (hidden or noise) and self.text and not _BREAKS.match(self.out[-1]):
                self.out.append("<br>")   # (a button labels what follows it: its words mustn't run into the line before)
            if tag not in _VOID:
                self.skip.append([tag, 1])
            return
        tag = _RENAME.get(tag, tag)
        if tag == "img":
            name = media_name(a.get("src"))
            # a name starting with _ is the note type's own file (a logo, a font sheet), not the card's
            if not name or name.startswith("_"):
                return
            if name not in self.media:
                if len(self.media) >= MAX_IMAGES:
                    return
                self.media.append(name)
            alt = _html.escape(_ctl(a.get("alt", ""))[:120], quote=True)
            self.out.append(f'<img data-i="{self.media.index(name)}" alt="{alt}">')
            return
        if tag not in _KEEP:
            return   # its words stay, the tag goes (a link, a font, a label...)
        if tag in ("br", "hr"):
            self.out.append(f"<{tag}>")
            return
        same = ("td", "th") if tag in ("td", "th") else (tag,)
        if tag in ("li", "p", "tr", "td", "th") and self.stack and self.stack[-1] in same:
            self._close(self.stack.pop())   # <li>a<li>b: the first one ends where the next begins
        self.marks.append((len(self.out), len(self.text), self.dropped))
        self.out.append(f"<{tag}{self._attrs(tag, attrs)}>")
        self.stack.append(tag)

    def handle_startendtag(self, tag, attrs) -> None:
        t = tag.lower()
        self.handle_starttag(tag, attrs)
        if t not in _VOID and not self.skip:
            self.handle_endtag(tag)   # <div/> opens and closes
        elif t not in _VOID and self.skip and self.skip[-1][0] == t:
            self.handle_endtag(tag)

    def handle_endtag(self, tag) -> None:
        tag = tag.lower()
        if self.skip:
            if tag == self.skip[-1][0]:
                self.skip[-1][1] -= 1
                if self.skip[-1][1] <= 0:
                    self.skip.pop()
            return
        tag = _RENAME.get(tag, tag)
        if tag not in self.stack:
            return   # a stray close tag
        while self.stack:
            t = self.stack.pop()
            self._close(t)
            if t == tag:
                break

    def handle_data(self, data) -> None:
        if self.skip or self.full:
            return
        text = _ctl(data)
        # {{Tags}} or {{Deck}} printed straight into the card (never inside a cloze: that's the card's own words)
        if self.noise is not None and not any(_CLOZE_OUT.match(self.out[m[0]]) for m in self.marks) and self.noise(
                text, cell=any(t in ("td", "th") for t in self.stack)):
            self.dropped += 1
            return
        if len(text) > self.left:
            text = text[:max(0, self.left - 1)].rstrip() + "…"
            self.full = True
        self.left -= len(text)
        self.text.append(text)
        self.out.append(_html.escape(text, quote=False))

    def result(self) -> str:
        while self.stack:
            self._close(self.stack.pop())
        return "".join(self.out)


def _ctl(s: str) -> str:
    return "".join(ch for ch in str(s) if ch in "\n\t" or (ord(ch) >= 32 and not 0x7f <= ord(ch) < 0xa0))


def clean_html(card_html: str, media: list | None = None, limit: int = CARD_HTML_TEXT_MAX, noise=None) -> str:
    """A card's side as safe HTML for the phone. Only the tags in _KEEP stay (bold, italics, lists, tables,
    line breaks...), with no attributes except the cloze classes and table spans; scripts, styles, frames,
    forms, sound and anything hidden go with their content; pictures become <img data-i="N"> with N an
    index into `media` (the file names, kept by the server). Text is escaped; at most `limit` characters.
    The folder paths a template prints go too: its tag and deck panels (by id or class), the note type's own
    pictures (_logo.png), and any line that is only the card's tags or deck path (`noise`: see _noise_test)."""
    media = media if media is not None else []
    p = _Clean(media, limit, noise)
    try:
        p.feed(_AV.sub(" ", str(card_html or "")))
        p.close()
    except Exception:   # noqa: BLE001  (a broken card never breaks the remote)
        return _html.escape(card_text(card_html), quote=False)
    out = re.sub(r"(\s*<br>\s*){3,}", "<br><br>", p.result()).strip()
    return re.sub(r"^(?:<br>\s*)+|(?:\s*<br>)+$", "", out)   # (a dropped tag line leaves its breaks behind)


def deck_rows(tree, limit: int = MAX_DECKS) -> list:
    """The deck list for the phone, flattened in order: [{"id", "n" (its own name), "d" (depth), "k" (has
    children), "c" (collapsed in Anki), "new", "lrn", "rev"}]. tree: nested {"id", "name", "new", "learn",
    "review", "collapsed", "children"} with a nameless root. Names and counts only."""
    rows: list = []

    def walk(node, depth: int) -> None:
        for ch in node.get("children") or []:
            if len(rows) >= limit:
                return
            try:
                did = int(ch.get("id") or 0)
            except (TypeError, ValueError):
                continue
            if did <= 0:
                continue
            kids = ch.get("children") or []
            rows.append({"id": did, "n": plain(str(ch.get("name") or ""))[:120] or "(no name)", "d": min(depth, 12),
                         "k": bool(kids), "c": bool(ch.get("collapsed")),
                         "new": _count(ch.get("new")), "lrn": _count(ch.get("learn")), "rev": _count(ch.get("review"))})
            walk(ch, depth + 1)

    walk(tree or {}, 0)
    return rows


def _count(v) -> int:
    try:
        return max(0, min(99999, int(v or 0)))
    except (TypeError, ValueError):
        return 0


def sniff_image(data: bytes, ext: str) -> bool:
    """The file's first bytes match its picture type (a renamed file isn't sent)."""
    head = bytes(data[:16])
    ext = ext.lower()
    if ext == "png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in ("jpg", "jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == "gif":
        return head.startswith((b"GIF87a", b"GIF89a"))
    if ext == "webp":
        return head.startswith(b"RIFF") and head[8:12] == b"WEBP"
    if ext == "avif":
        return head[4:12] in (b"ftypavif", b"ftypavis")
    if ext == "bmp":
        return head.startswith(b"BM")
    return False


def image_size(head: bytes):
    """[width, height] from a picture's first bytes (PNG, GIF, BMP, WebP, JPEG), or None. The phone sizes each
    picture's box before it arrives, so the card fits once and nothing moves when it loads."""
    b = bytes(head or b"")

    def be(i, n):
        return int.from_bytes(b[i:i + n], "big")

    def le(i, n):
        return int.from_bytes(b[i:i + n], "little")

    wh = None
    try:
        if b.startswith(b"\x89PNG\r\n\x1a\n") and b[12:16] == b"IHDR":
            wh = (be(16, 4), be(20, 4))
        elif b.startswith((b"GIF87a", b"GIF89a")):
            wh = (le(6, 2), le(8, 2))
        elif b.startswith(b"BM") and len(b) >= 26:
            wh = (le(18, 4), abs(int.from_bytes(b[22:26], "little", signed=True)))
        elif b.startswith(b"RIFF") and b[8:12] == b"WEBP":
            kind = b[12:16]
            if kind == b"VP8 " and b[23:26] == b"\x9d\x01\x2a":
                wh = (le(26, 2) & 0x3FFF, le(28, 2) & 0x3FFF)
            elif kind == b"VP8L" and b[20:21] == b"\x2f":
                bits = le(21, 4)
                wh = ((bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1)
            elif kind == b"VP8X":
                wh = (le(24, 3) + 1, le(27, 3) + 1)
        elif b.startswith(b"\xff\xd8"):
            i, turned = 2, False
            while i + 9 < len(b):
                if b[i] != 0xFF:
                    i += 1
                    continue
                m = b[i + 1]
                if m in (0xFF, 0x01) or 0xD0 <= m <= 0xD9:   # fill bytes and markers with no length
                    i += 1 if m == 0xFF else 2
                    continue
                if m == 0xE1 and b[i + 4:i + 10] == b"Exif\x00\x00":
                    turned = _exif_turned(b[i + 10:i + 2 + be(i + 2, 2)])
                if 0xC0 <= m <= 0xCF and m not in (0xC4, 0xC8, 0xCC):   # a start of frame: height, then width
                    wh = (be(i + 7, 2), be(i + 5, 2))
                    if turned:   # (a phone's portrait photo: stored sideways, shown upright)
                        wh = (wh[1], wh[0])
                    break
                i += 2 + be(i + 2, 2)
    except (IndexError, ValueError):
        return None
    if not wh or not (0 < wh[0] <= 30000 and 0 < wh[1] <= 30000):
        return None
    return [int(wh[0]), int(wh[1])]


def _exif_turned(tiff: bytes) -> bool:
    """A JPEG's EXIF says to show it turned a quarter (Orientation 5 to 8): browsers do, so its width and height
    swap on screen."""
    try:
        order = {b"II": "little", b"MM": "big"}.get(bytes(tiff[:2]))
        if order is None or int.from_bytes(tiff[2:4], order) != 42:
            return False
        ifd = int.from_bytes(tiff[4:8], order)
        n = int.from_bytes(tiff[ifd:ifd + 2], order)
        for k in range(min(n, 256)):
            e = ifd + 2 + 12 * k
            if e + 12 > len(tiff):
                break
            if int.from_bytes(tiff[e:e + 2], order) == 0x0112:   # Orientation, a SHORT
                return 5 <= int.from_bytes(tiff[e + 8:e + 10], order) <= 8
    except (IndexError, ValueError, TypeError):
        pass
    return False


# ====================================================================== which address
_SKIP_IFACE = re.compile(r"^(utun|tun|tap|wg|ppp|ipsec|tailscale|zt|docker|br-|veth|vmnet|vboxnet|vethernet|awdl|llw|anpi)",
                         re.I)
_SKIP_ANYWHERE = re.compile(r"tailscale|wireguard|vethernet|virtualbox|vmware|hyper-v|docker|zerotier|vpn|loopback", re.I)
_WIFI_NAME = re.compile(r"^(wl|wlan|wifi|wi-fi|ath|ra[0-9])|wi-?fi|wireless|802\.11|airport", re.I)
_PRIVATE = [ipaddress.ip_network(n) for n in ("192.168.0.0/16", "10.0.0.0/8", "172.16.0.0/12")]
_NEVER = [ipaddress.ip_network(n) for n in ("169.254.0.0/16", "100.64.0.0/10", "198.18.0.0/15", "127.0.0.0/8")]


def private_rank(ip: str) -> int:
    """0 for 192.168/16, 1 for 10/8, 2 for 172.16/12; -1 when it isn't a private IPv4 address Lumen uses."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return -1
    if a.version != 4 or any(a in n for n in _NEVER):
        return -1
    for i, n in enumerate(_PRIVATE):
        if a in n:
            return i
    return -1


def candidates(ifaces: list, route_ip: str = "") -> list:
    """Addresses the phone could use, best first. ifaces: [{"name", "human", "kind": "wifi" | "ethernet" |
    None, "up", "running", "loopback", "p2p", "ips": [...]}]. Each result: {"ip", "name", "label"}."""
    out = []
    for f in ifaces:
        name, human = str(f.get("name") or ""), str(f.get("human") or f.get("name") or "")
        if not f.get("up") or not f.get("running") or f.get("loopback") or f.get("p2p"):
            continue
        if _SKIP_IFACE.match(name) or _SKIP_IFACE.match(human) or _SKIP_ANYWHERE.search(human) or _SKIP_ANYWHERE.search(name):
            continue
        kind = f.get("kind")
        if kind not in ("wifi", "ethernet"):
            kind = "wifi" if (_WIFI_NAME.search(name) or _WIFI_NAME.search(human)) else ("ethernet" if kind is None else "other")
        for ip in f.get("ips") or []:
            r = private_rank(ip)
            if r < 0:
                continue
            label = {"wifi": "Wi-Fi", "ethernet": "Ethernet"}.get(kind, human or name)
            out.append({"ip": ip, "name": name, "label": f"{label} · {ip}",
                        "_k": (0 if ip == route_ip else 1, {"wifi": 0, "ethernet": 1}.get(kind, 2), r)})
    out.sort(key=lambda d: d["_k"])
    seen, res = set(), []
    for d in out:
        if d["ip"] in seen:
            continue
        seen.add(d["ip"])
        res.append({k: v for k, v in d.items() if k != "_k"})
    return res


def choose(cands: list, iface: str = "", ip: str = "") -> dict | None:
    """The address to use: the one asked for (by ip, then by remembered interface name), else the best."""
    if not cands:
        return None
    for d in cands:
        if ip and d["ip"] == ip:
            return d
    for d in cands:
        if iface and d["name"] == iface:
            return d
    return cands[0]


def ports_to_try(last=0) -> list:
    try:
        last = int(last or 0)
    except (TypeError, ValueError):
        last = 0
    out = [last] if last in PORTS else []
    return out + [p for p in PORTS if p not in out and p not in FORBIDDEN_PORTS]


def phone_url(ip: str, port: int, secret: str = "") -> str:
    base = f"http://{ip}:{port}/"
    return base + "#k=" + secret if secret else base


# ====================================================================== remembered phones on disk
def clean_remembered(data, now: float) -> dict:
    """The vault record, checked: {sid: {"k", "label", "expires"}}, unexpired, at most 2."""
    phones = (data or {}).get("phones") if isinstance(data, dict) else None
    out = {}
    if isinstance(phones, dict):
        for sid, r in phones.items():
            if not isinstance(sid, str) or not _SID.match(sid) or not isinstance(r, dict):
                continue
            k, label, exp = r.get("k"), r.get("label"), r.get("expires")
            if not isinstance(k, str) or not _HEX64.match(k) or not isinstance(exp, (int, float)) or exp <= now:
                continue
            out[sid] = {"k": k, "label": label if label in LABELS else "A phone", "expires": int(exp)}
    keep = sorted(out, key=lambda s: out[s]["expires"], reverse=True)[:MAX_REMEMBERED]
    return {s: out[s] for s in keep}


# ====================================================================== config
def settings(raw) -> dict:
    """The phone config with defaults (spec 4.9)."""
    d = raw if isinstance(raw, dict) else {}
    try:
        stop = int(d.get("auto_stop_min", 15))
    except (TypeError, ValueError):
        stop = 15
    try:
        port = int(d.get("port", 0) or 0)
    except (TypeError, ValueError):
        port = 0
    # the card goes over the Wi-Fi only on a plain yes: a missing, odd or broken value ("false", 1, null) is off
    return {"show_card": d.get("show_card") is True,
            "auto_stop_min": stop if stop in AUTO_STOP_CHOICES else 15,
            "iface": str(d.get("iface") or "")[:64],
            "port": port if port in PORTS else 0,
            "firewall_told": bool(d.get("firewall_told", False)),
            "card_reset_v1": d.get("card_reset_v1") is True}


def card_reset_once(raw) -> dict | None:
    """Lumen 1.1.0 starts every install with Show the card off, once. Returns the settings to save (show_card
    off, the marker set), or None when the marker is already there: after that the user's choice sticks."""
    s = settings(raw)
    if s["card_reset_v1"]:
        return None
    s["show_card"] = False
    s["card_reset_v1"] = True
    return s
