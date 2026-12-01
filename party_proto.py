"""Party mode's network rules, with no Anki and no network: ports, routes, request checks, the room code,
what the phone may send, rate limits and the host's settings.

party_server.py runs these on a real socket inside Anki. Plain Python (3.9), tested by tests/test_party.py.
The request check follows phone_proto.check_request (same Host, Origin and body rules) with Party mode's
own tables; the security headers and rate-limit classes are the Phone remote's.

Joining, in short: the host's screen shows a QR link http://IP:PORT/#j=KEY (a 128-bit key after the #, which
a browser never sends in a request line) and a 6-digit room code. The phone sends the key or the code once,
in the join body, and gets a random per-player token back. Every later request carries that token in the
X-Lumen-Party header. A token can only read that player's view and answer the open question.

Never log keys, codes or tokens.
"""

from __future__ import annotations

import hmac
import re
import secrets
import time

from . import party_games as PG
from . import phone_proto as P

# ====================================================================== constants
PORTS = tuple(range(28490, 28500))
# never ours: the Phone remote, Lumen MCP, AnkiConnect, Ankimote
FORBIDDEN_PORTS = frozenset(list(P.PORTS) + list(range(28462, 28472)) + [8765] + list(range(61300, 61500)))

MAX_BODY = 1024
LONG_POLL = 25.0
SOCKET_TIMEOUT = 30
MAX_CONNECTIONS = 160     # 30 phones keep 2 or 3 connections each (a poll, an answer, idle keep-alives)
PER_ADDRESS = 24          # from one address: one device on the network can't take every connection
QUEUE = 64
MAX_POLLS = 2             # open long polls per player
WRONG_CODES_RESET = 20    # wrong codes or keys in a row (any address): a new code and key
TOAST_GAP = 600           # at most one "wrong codes" toast per 10 minutes
CODE_LEN = 6
MEDIA_CACHE_MAX = 20 * 1024 * 1024
DRAIN = 1.5               # on End: how long open polls get to return "ended"

TOKEN_HEADER = "X-Lumen-Party"
HEADERS = P.HEADERS
CSP = P.CSP

# path -> (file, content type, folder under web/)
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8", "party"),
    "/party.js": ("party.js", "text/javascript; charset=utf-8", "party"),
    "/party.css": ("party.css", "text/css; charset=utf-8", "party"),
    "/arcade.js": ("arcade.js", "text/javascript; charset=utf-8", "party"),
    "/icon-180.png": ("icon-180.png", "image/png", "phone"),
}
API = {
    ("GET", "/api/hello"): "hello",
    ("POST", "/api/join"): "join",
    ("GET", "/api/state"): "state",
    ("POST", "/api/answer"): "answer",
    ("GET", "/api/media"): "media",
    ("POST", "/api/leave"): "leave",
    ("POST", "/api/contest"): "contest",
    ("POST", "/api/vote"): "vote",
}
QUERIES = {"state": re.compile(r"since=[0-9]{1,17}"), "media": re.compile(r"q=[1-9][0-9]{0,8}&i=[0-9]{1,2}")}
NEEDS_QUERY = frozenset(("media",))
TOKEN_ROUTES = frozenset(("state", "answer", "media", "leave", "contest", "vote"))

_DEVICE = re.compile(r"^[0-9a-f]{32}$")
_KEY = re.compile(r"^[A-Za-z0-9_-]{16,64}$")


# ====================================================================== request checks
def check_request(method: str, target: str, headers, bound_ip: str, port: int) -> tuple:
    """(status, route). status 0 means go on; route is "static:<path>" or an API route name. Same order and
    rules as the Phone remote: Host, Origin, the path list and its queries, then what a body may look like."""
    want = f"{bound_ip}:{port}"
    hosts = P._all(headers, "Host")
    if len(hosts) != 1 or hosts[0] != want:
        return 403, None
    origins = P._all(headers, "Origin")
    if origins and (len(origins) != 1 or origins[0] != "http://" + want):
        return 403, None
    path, query = P.split_target(target)
    route = None
    if method == "GET" and path in STATIC and not query:
        route = "static:" + path
    elif (method, path) in API:
        route = API[(method, path)]
        if query and not (route in QUERIES and QUERIES[route].fullmatch(query)):
            route = None
        elif route in NEEDS_QUERY and not query:
            route = None
    if route is None:
        return 404, None
    if P._all(headers, "Transfer-Encoding"):
        return 400, None
    length = P._all(headers, "Content-Length")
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


parse_json = P.parse_json
split_target = P.split_target


def since_of(target: str):
    _, query = split_target(target)
    return int(query[6:]) if query.startswith("since=") else None


def parse_media_query(query: str):
    """(question id, picture index) from "q=<id>&i=<n>", or None."""
    m = re.fullmatch(r"q=([1-9][0-9]{0,8})&i=([0-9]{1,2})", query or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def parse_join(body) -> dict | None:
    """{key | code, name, device} checked for shape (the name's own rules are party_engine.clean_name)."""
    if not isinstance(body, dict):
        return None
    name, device = body.get("name"), body.get("device")
    if not isinstance(name, str) or len(name) > 200 or not isinstance(device, str) or not _DEVICE.match(device):
        return None
    key, code = body.get("key"), body.get("code")
    out = {"name": name, "device": device, "key": "", "code": ""}
    if isinstance(key, str) and key:
        if not _KEY.match(key):
            return None
        out["key"] = key
    if isinstance(code, str) and code:
        c = normalize_code(code)
        if not re.fullmatch(r"[0-9]{1,12}", c):
            return None
        out["code"] = c
    if not out["key"] and not out["code"]:
        return None
    return out


def _int(x, lo: int, hi: int) -> bool:
    return not isinstance(x, bool) and isinstance(x, int) and lo <= x <= hi


def parse_answer(body) -> dict | None:
    """{q, payload}: a typed answer {text}, a choice {choice}, a Clozle guess {guess}, a Match pair {pair: [a, b]},
    an arcade score {score, runs} or an arena turn {dir}. Ranges and meanings are party_engine's checks."""
    if not isinstance(body, dict):
        return None
    q = body.get("q")
    if not _int(q, 1, 10 ** 9 - 1):
        return None
    if "choice" in body:
        c = body["choice"]
        return {"q": q, "payload": {"choice": c}} if _int(c, 0, 7) else None
    if "guess" in body:
        g = body["guess"]
        return {"q": q, "payload": {"guess": g}} if isinstance(g, str) and len(g) <= 20 else None
    if "pair" in body:
        pr = body["pair"]
        if isinstance(pr, list) and len(pr) == 2 and all(_int(x, 0, 63) for x in pr):
            return {"q": q, "payload": {"pair": list(pr)}}
        return None
    if "score" in body:
        sc, runs = body["score"], body.get("runs", 0)
        if _int(sc, 0, PG.ARCADE_MAX) and _int(runs, 0, 999):
            return {"q": q, "payload": {"score": sc, "runs": runs}}
        return None
    if "dir" in body:
        d = body["dir"]
        return {"q": q, "payload": {"dir": d}} if d in PG.DIRS else None
    t = body.get("text")
    if not isinstance(t, str) or len(t) > 400:
        return None
    return {"q": q, "payload": {"text": t}}


def parse_contest(body) -> dict | None:
    """{q}: contest my answer to question q."""
    if not isinstance(body, dict) or not _int(body.get("q"), 1, 10 ** 9 - 1):
        return None
    return {"q": body["q"]}


def parse_vote(body) -> dict | None:
    """{c, yes}: my vote on contest c."""
    if not isinstance(body, dict) or not _int(body.get("c"), 1, 10 ** 9 - 1) or not isinstance(body.get("yes"), bool):
        return None
    return {"c": body["c"], "yes": body["yes"]}


# ====================================================================== the room code and the QR key
def new_code() -> str:
    return f"{secrets.randbelow(10 ** CODE_LEN):0{CODE_LEN}d}"


def new_key() -> str:
    return secrets.token_urlsafe(16)   # 128 bits


def normalize_code(text) -> str:
    """What a person typed: spaces, dashes and dots ignored."""
    return re.sub(r"[\s\-_.]", "", str(text or ""))


def format_code(code: str) -> str:
    """"482913" -> "482 913"."""
    return f"{code[:3]} {code[3:]}" if len(code) == 6 else code


def spoken_code(code: str) -> str:
    """For screen readers: "Room code 4 8 2 9 1 3"."""
    return "Room code " + " ".join(code)


def party_url(ip: str, port: int, key: str = "") -> str:
    base = f"http://{ip}:{port}/"
    return base + "#j=" + key if key else base


class Room:
    """The room code and QR key, and the count of wrong tries. Thread-safe enough: the server holds
    its own lock around check()."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.code = self.key = ""
        self.wrong = 0
        self.toast_at = -1e18
        self.fresh()

    def fresh(self) -> None:
        self.code, self.key, self.wrong = new_code(), new_key(), 0

    def check(self, key: str = "", code: str = "") -> dict:
        """{"ok": bool, "burned": bool, "toast": bool}. 20 wrong in a row: a new code and key."""
        ok = False
        if key and self.key and hmac.compare_digest(key.encode(), self.key.encode()):
            ok = True
        elif code and self.code and hmac.compare_digest(code.encode(), self.code.encode()):
            ok = True
        if ok:
            self.wrong = 0
            return {"ok": True, "burned": False, "toast": False}
        self.wrong += 1
        burned = toast = False
        if self.wrong >= WRONG_CODES_RESET:
            self.fresh()
            burned = True
            now = self.clock()
            if now - self.toast_at >= TOAST_GAP:
                self.toast_at = now
                toast = True
        return {"ok": False, "burned": burned, "toast": toast}


# ====================================================================== rate limits
class Limits:
    """hello: 30 a minute from one address. join: 10 a minute from one address, 120 a minute overall.
    Per player: answers 3 a second (Match pairs and arena turns, quick by nature, 10 a second), pictures 24 a
    minute."""

    def __init__(self, clock=time.monotonic) -> None:
        self.clock = clock
        self.hello = P.Window(30, 60, clock)
        self.join_ip = P.Window(10, 60, clock)
        self.join_all = P.Window(120, 60, clock)
        self.media = P.Window(24, 60, clock)
        self._answers: dict = {}

    def allow(self, route: str, ip: str) -> bool:
        if route == "hello":
            return self.hello.allow(ip)
        if route == "join":
            return self.join_ip.allow(ip) and self.join_all.allow("*")
        return True

    def answer(self, pid: str, fast: bool = False) -> bool:
        key = (pid, fast)
        b = self._answers.get(key)
        if b is None:
            if len(self._answers) > 256:
                self._answers.clear()
            r = 10.0 if fast else 3.0
            b = self._answers[key] = P.Bucket(rate=r, burst=r, clock=self.clock)
        return b.take()

    def picture(self, pid: str) -> bool:
        return self.media.allow(pid)


# ====================================================================== what the host sees about thin decks
_SKIP_TEXT = (("picture_only", "picture-only card"), ("io", "image occlusion card"), ("audio_only", "audio-only card"),
              ("picture_answer", "card with a picture as the answer", "cards with a picture as the answer"),
              ("multi", "card with the same blank in two places", "cards with the same blank in two places"),
              ("too_long", "very long card"))


def thin_details(skipped: dict) -> str:
    """"12 picture-only cards and 3 image occlusion cards were left out." (only the parts that aren't 0)"""
    parts = []
    for row in _SKIP_TEXT:
        n = int((skipped or {}).get(row[0]) or 0)
        if n <= 0:
            continue
        one = row[1]
        many = row[2] if len(row) > 2 else one + "s"
        parts.append(f"{n} {one if n == 1 else many}")
    if not parts:
        return ""
    text = parts[0] if len(parts) == 1 else ", ".join(parts[:-1]) + " and " + parts[-1]
    total = sum(int((skipped or {}).get(r[0]) or 0) for r in _SKIP_TEXT)
    return f"{text} {'was' if total == 1 else 'were'} left out."


def _n(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def thin_note(report: dict, deck: str, mode: str = "quiz") -> str:
    """A gentle word for the host when a deck is small (the game still plays), or ""."""
    usable, wanted = int(report.get("usable") or 0), int(report.get("wanted") or 0)
    rounds, repeats = int(report.get("rounds") or 0), int(report.get("repeats") or 0)
    if rounds <= 0:
        return ""
    if mode == "quiz":
        if rounds < wanted:
            return (f"{deck} has {_n(usable, 'card that works', 'cards that work')} for a party, so this game has {rounds} questions"
                    + (", each card asked a few different ways." if repeats else "."))
        if repeats:
            return f"{deck} has {_n(usable, 'card that works', 'cards that work')} for a party, so some come up again, asked a different way."
    elif mode == "clozle" and rounds < wanted:
        return f"{deck} has {_n(usable, 'one-word answer', 'one-word answers')} for Clozle, so this race has {_n(rounds, 'word', 'words')}."
    elif mode == "match" and repeats:
        return f"{deck} has {_n(usable, 'short pair', 'short pairs')} for Match, so they come back on later boards, in a new mix."
    return ""


def thin_report(report: dict, deck: str, mode: str = "quiz") -> dict | None:
    """None when the game can play (however small the deck); else what the sheet says. Only a deck with no
    cards that work stops a game; Clozle and Match offer the Quiz instead when they can't use a deck."""
    if int(report.get("rounds") or 0) > 0:
        return None
    details = thin_details(report.get("skipped") or {})
    if mode == "clozle":
        return {"playable": False, "usable": 0, "deck": deck, "details": "", "alt": "quiz",
                "title": f"{deck} has no one-word answers for Clozle.",
                "hint": "Clozle needs answers that are one word of 4 to 9 letters. The Quiz works with any cards."}
    if mode == "match":
        return {"playable": False, "usable": 0, "deck": deck, "details": "", "alt": "quiz",
                "title": f"{deck} doesn't have short questions and answers for Match.",
                "hint": "Match needs 2 or more cards with a short question and a short answer. The Quiz works with any cards."}
    return {"playable": False, "usable": 0, "deck": deck, "details": details,
            "title": f"No cards in {deck} work for a party yet.",
            "hint": "Try another deck or folder, or turn on Include cards I haven't studied yet."}


# ====================================================================== config
ROUNDS = (10, 20, 30)
PACES = ("quick", "normal", "relaxed")
ARCADE_GAMES = PG.ARCADE_GAMES + ("mix",)


def settings(raw) -> dict:
    """The "party" config with defaults."""
    d = raw if isinstance(raw, dict) else {}

    def _int(k, default=0):
        try:
            return int(d.get(k, default) or 0)
        except (TypeError, ValueError):
            return default

    rounds, port, deck = _int("rounds", 10), _int("port"), _int("last_deck")
    race, arcade = _int("race_rounds", 5), _int("arcade_rounds", 3)
    pace, mode, game = d.get("pace"), d.get("mode"), d.get("arcade_game")
    return {"rounds": rounds if rounds in ROUNDS else 10,
            "pace": pace if pace in PACES else "normal",
            "include_new": bool(d.get("include_new", False)),
            "approve": bool(d.get("approve", False)),
            "iface": str(d.get("iface") or "")[:64],
            "port": port if port in PORTS else 0,
            "firewall_told": bool(d.get("firewall_told", False)),
            "last_deck": deck if deck > 0 else 0,
            "mode": mode if mode in PG.MODES else "quiz",
            "race_rounds": race if race in PG.mode_rounds("clozle") else 5,
            "arcade_rounds": arcade if arcade in PG.mode_rounds("arcade") else 3,
            "arcade_game": game if game in ARCADE_GAMES else "mix"}


def rounds_for(cfg: dict) -> int:
    """How many rounds the chosen game plays."""
    mode = cfg.get("mode", "quiz")
    if mode in ("clozle", "match"):
        return cfg["race_rounds"]
    if mode in ("arcade", "arena"):
        return cfg["arcade_rounds"]
    return cfg["rounds"]


def over_cap(mode: str, players: int) -> str:
    """"" when this many players can play the game, else why not (for the Start button)."""
    m = PG.MODES.get(mode, PG.MODES["quiz"])
    if players > m["cap"]:
        return f"{m['name']} is for up to {m['cap']} players ({players} here)."
    return ""


def ports_to_try(last=0) -> list:
    try:
        last = int(last or 0)
    except (TypeError, ValueError):
        last = 0
    out = [last] if last in PORTS and last not in FORBIDDEN_PORTS else []
    return out + [p for p in PORTS if p not in out and p not in FORBIDDEN_PORTS]
