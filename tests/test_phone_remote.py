"""The Phone remote (phone_proto.py, phone_server.py), without Anki: python3 -I tests/test_phone_remote.py

The pure rules are checked directly. The server itself is then started for real on 127.0.0.1 with a
fake Anki around it (no Qt), and driven over HTTP: pairing, signed requests, replays, Host and Origin
checks, the path list, the connection cap, remembered phones and commands.
"""
import hashlib
import hmac
import http.client
import importlib.util
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {str(got)[:240]!r}, want {str(want)[:240]!r}")


def load(name, path, package=None):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    if package:
        mod.__package__ = package
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


P = load("phone_proto", os.path.join(ROOT, "phone_proto.py"))


class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


class H(dict):
    """Request headers like http.server's (get, get_all)."""

    def __init__(self, pairs=()):
        super().__init__()
        self.pairs = list(pairs)

    def get(self, k, d=None):
        for a, b in self.pairs:
            if a.lower() == k.lower():
                return b
        return d

    def get_all(self, k):
        got = [b for a, b in self.pairs if a.lower() == k.lower()]
        return got or None


# ====================================================================== HMAC (RFC 4231) and SHA-256
RFC4231 = [
    ("0b" * 20, b"Hi There".hex(), "b0344c61d8db38535ca8afceaf0bf12b881dc200c9833da726e9376c2e32cff7"),
    (b"Jefe".hex(), b"what do ya want for nothing?".hex(), "5bdcc146bf60754e6a042426089575c75a003f089d2739839dec58b964ec3843"),
    ("aa" * 20, "dd" * 50, "773ea91e36800e46854db8ebd09181a72959098b3ef8c122d9635514ced565fe"),
    ("0102030405060708090a0b0c0d0e0f10111213141516171819", "cd" * 50, "82558a389a443c0ea4cc819899f2083a85f0faa3e578f8077a2e3ff46729665b"),
    ("aa" * 131, b"Test Using Larger Than Block-Size Key - Hash Key First".hex(), "60e431591ee0b67f0d8a26aacbf5b77f8e0bc6213728c5140546040f0ee37f54"),
]
for k, m, want in RFC4231:
    check(f"RFC 4231 {want[:8]}", P.mac_hex(bytes.fromhex(k), bytes.fromhex(m)), want)
check("sha256 abc", hashlib.sha256(b"abc").hexdigest()[:8], "ba7816bf")

# the phone page's own SHA-256 and HMAC, through node when it's installed
node = shutil.which("node")
if node:
    extra = [(k, m, w) for k, m, w in RFC4231]
    sid, c = "0" * 32, "chal"
    sk = P.session_key("secret-P", sid, c)
    extra.append((b"secret-P".hex(), ("session|" + sid + "|" + c).encode().hex(), sk.hex()))
    extra.append((sk.hex(), b"POST|/api/cmd|17|{\"a\":1}".hex(), P.sign(sk, "POST", "/api/cmd", 17, b'{"a":1}')))
    r = subprocess.run([node, os.path.join(ROOT, "tests", "js", "phone_hmac.test.mjs"), json.dumps(extra)],
                       capture_output=True, text=True, timeout=120)
    check("phone.js SHA-256 and HMAC (node)", (r.returncode, r.stdout.strip()), (0, '{"ok":true,"fails":[]}'))
else:
    print("note: node not installed, phone.js crypto vectors skipped")

# ====================================================================== codes
code = P.new_code()
check("code is 12 Crockford characters", bool(re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{12}", code)), True)
check("format code", P.format_code("7KQ2M9XD4TPA"), "7KQ2-M9XD-4TPA")
check("normalize dashes and case", P.normalize_code(" 7kq2-m9xd-4tpa "), "7KQ2M9XD4TPA")
check("normalize O, I, L", P.normalize_code("o1il"), "0111")
check("secret is 128 bits", len(P.new_secret()), 22)
check("codes differ", P.new_code() != P.new_code(), True)

# ====================================================================== check_request
IP, PORT = "192.168.1.23", 28480
HOST = f"{IP}:{PORT}"


def req(method, path, *, host=HOST, origin=None, ctype=None, length=None, extra=()):
    pairs = [("Host", host)] if host is not None else []
    if origin is not None:
        pairs.append(("Origin", origin))
    if ctype is not None:
        pairs.append(("Content-Type", ctype))
    if length is not None:
        pairs.append(("Content-Length", str(length)))
    pairs += list(extra)
    return P.check_request(method, path, H(pairs), IP, PORT)


check("page ok", req("GET", "/"), (0, "static:/"))
check("phone.js ok", req("GET", "/phone.js"), (0, "static:/phone.js"))
check("icon ok", req("GET", "/icon-512.png"), (0, "static:/icon-512.png"))
check("hello ok", req("GET", "/api/hello"), (0, "hello"))
check("state ok", req("GET", "/api/state?since=41"), (0, "state"))
check("state no since", req("GET", "/api/state"), (0, "state"))
check("cmd ok", req("POST", "/api/cmd", ctype="application/json", length=20), (0, "cmd"))
check("charset ok", req("POST", "/api/pair", ctype="application/json; charset=utf-8", length=20), (0, "pair"))
check("resume ok", req("POST", "/api/resume", ctype="application/json", length=20), (0, "resume"))
for bad_host in ("192.168.1.23:28481", "192.168.1.23", "evil.example:28480", "localhost:28480", "[::1]:28480",
                 "192.168.1.23.:28480", "192.168.1.23:28480.", "192.168.1.23:28480 ", "", "192.168.1.230:28480"):
    check(f"Host {bad_host!r} refused", req("GET", "/", host=bad_host)[0], 403)
check("no Host refused", req("GET", "/", host=None)[0], 403)
check("two Hosts refused", P.check_request("GET", "/", H([("Host", HOST), ("Host", HOST)]), IP, PORT)[0], 403)
check("same Origin ok", req("GET", "/api/hello", origin="http://" + HOST)[0], 0)
for bad_origin in ("null", "http://evil.example", "https://" + HOST, "http://" + HOST + "/", "http://192.168.1.23:28481", ""):
    check(f"Origin {bad_origin!r} refused", req("GET", "/api/hello", origin=bad_origin)[0], 403)
for path in ("/mcp", "/mcp/", "/api/mcp", "/index.html", "/phone", "/../phone.js", "//phone.js", "/api/state?since=x",
             "/api/hello?x=1", "/?k=abc", "/favicon.ico", "/web/phone/phone.js", "http://192.168.1.23:28480/"):
    check(f"404 {path}", req("GET", path)[0], 404)
check("POST /mcp 404", req("POST", "/mcp", ctype="application/json", length=10)[0], 404)
check("GET /api/cmd 404", req("GET", "/api/cmd")[0], 404)
check("POST / 404", req("POST", "/", ctype="application/json", length=1)[0], 404)
check("HEAD 404", req("HEAD", "/")[0], 404)
check("OPTIONS 404", req("OPTIONS", "/api/cmd")[0], 404)
check("text/plain POST refused", req("POST", "/api/cmd", ctype="text/plain", length=5)[0], 415)
check("form POST refused", req("POST", "/api/pair", ctype="application/x-www-form-urlencoded", length=5)[0], 415)
check("no length refused", req("POST", "/api/cmd", ctype="application/json")[0], 411)
check("2 KB ok", req("POST", "/api/cmd", ctype="application/json", length=2048)[0], 0)
check("over 2 KB refused", req("POST", "/api/cmd", ctype="application/json", length=2049)[0], 413)
check("chunked refused", req("POST", "/api/cmd", ctype="application/json", length=5, extra=[("Transfer-Encoding", "chunked")])[0], 400)
check("GET with body refused", req("GET", "/api/hello", length=5)[0], 400)
check("Host checked before path", req("GET", "/mcp", host="evil:1")[0], 403)
# decks, choosing one, and a picture on the card
check("decks ok", req("GET", "/api/decks"), (0, "decks"))
check("deck ok", req("POST", "/api/deck", ctype="application/json", length=30), (0, "deck"))
check("media ok", req("GET", "/api/media?c=1700000000123&i=0"), (0, "media"))
for path in ("/api/media", "/api/media?i=0&c=1", "/api/media?c=1&i=0&x=1", "/api/media?c=1&i=100", "/api/media?c=0&i=0",
             "/api/media?c=1&i=-1", "/api/media?n=a.png", "/api/media?c=1&i=0/../x", "/api/decks?all=1", "/api/media/a.png",
             "/api/state?c=1&i=0", "/api/media?since=1"):
    check(f"404 {path}", req("GET", path)[0], 404)
check("GET /api/deck 404", req("GET", "/api/deck")[0], 404)
check("POST /api/decks 404", req("POST", "/api/decks", ctype="application/json", length=5)[0], 404)
check("text/plain deck refused", req("POST", "/api/deck", ctype="text/plain", length=5)[0], 415)
check("every new API route is signed", {"decks", "deck", "media"} <= P.SIGNED, True)
check("pictures load from blob: only (CSP)", ("img-src 'self' data: blob:" in P.CSP, "script-src 'self';" in P.CSP), (True, True))

# ====================================================================== commands
check("parse answer", P.parse_cmd({"id": "a1", "cmd": "answer", "cid": 5, "ease": 3}), {"id": "a1", "cmd": "answer", "cid": 5, "ease": 3})
check("parse show", P.parse_cmd({"id": "a1", "cmd": "show_answer"}), {"id": "a1", "cmd": "show_answer", "cid": None, "ease": None})
for bad in ({"id": "a1", "cmd": "answer", "ease": 5}, {"id": "a1", "cmd": "answer", "ease": True}, {"id": "a1", "cmd": "answer"},
            {"id": "a1", "cmd": "suspend"}, {"id": "a1", "cmd": "mark"}, {"id": "", "cmd": "undo"}, {"id": "x" * 65, "cmd": "undo"},
            {"id": "a b", "cmd": "undo"}, {"cmd": "undo"}, {"id": "a", "cmd": "undo", "cid": "5"}, {"id": "a", "cmd": "undo", "cid": True},
            {"id": "a", "cmd": "undo", "cid": -1}, [], None, "x"):
    check(f"parse refuses {str(bad)[:40]}", P.parse_cmd(bad), None)
check("parse deck", P.parse_deck({"id": "d1", "did": 1700000000001}), {"id": "d1", "did": 1700000000001})
for bad in ({"id": "d1"}, {"id": "d1", "did": "5"}, {"id": "d1", "did": True}, {"id": "d1", "did": 0}, {"id": "d1", "did": -3},
            {"id": "d1", "did": 2 ** 64}, {"did": 5}, {"id": "a b", "did": 5}, [], None):
    check(f"parse deck refuses {str(bad)[:40]}", P.parse_deck(bad), None)
check("media query", (P.parse_media_query("c=17&i=3"), P.parse_media_query("c=17&i=300"), P.parse_media_query("i=3&c=17"),
                      P.parse_media_query("c=017&i=3")), ((17, 3), None, None, None))
check("parse json object only", (P.parse_json(b"[1]"), P.parse_json(b"\xff"), P.parse_json(b'{"a":1}')), (None, None, {"a": 1}))

# ====================================================================== pairing
clk = Clock()
pa = P.Pairing(clock=clk)
check("no secret before fresh", pa.live_secrets(), [])
check("fresh makes one", pa.fresh(), True)
check("fresh keeps it", pa.fresh(), False)
secret, code = pa.secret, pa.code
c = pa.hello()
r = pa.check_pair(c, P.pair_proof(secret, c))
check("right proof", (r["ok"], r.get("secret")), (True, secret))
check("P single use", pa.live_secrets(), [])
c2 = pa.hello()
check("used P refused", pa.check_pair(c2, P.pair_proof(secret, c2))["ok"], False)
check("replayed challenge refused", pa.check_pair(c, P.pair_proof(secret, c))["why"], "challenge")
pa.fresh()
secret, code = pa.secret, pa.code
c = pa.hello()
check("typed code works in place of P", pa.check_pair(c, P.pair_proof(P.normalize_code(P.format_code(code).lower()), c))["ok"], True)
pa.fresh()
c = pa.hello()
check("wrong proof", pa.check_pair(c, P.pair_proof("nope", c))["ok"], False)
check("bad proof shape", pa.check_pair(pa.hello(), "zz")["ok"], False)
check("unknown challenge", pa.check_pair("x" * 22, P.pair_proof(pa.secret, "x" * 22))["why"], "challenge")
c = pa.hello()
clk.t += 61
check("challenge expires after 60 s", pa.check_pair(c, P.pair_proof(pa.secret, c))["why"], "challenge")
pa.fresh(force=True)
s0 = pa.secret
clk.t += 299
c = pa.hello()
check("P alive at 299 s", pa.check_pair(c, P.pair_proof(s0, c))["ok"], True)
pa.fresh(force=True)
s0 = pa.secret
clk.t += 301
c = pa.hello()
check("P expired after 5 minutes", pa.check_pair(c, P.pair_proof(s0, c))["ok"], False)
check("fresh after expiry makes a new one", (pa.fresh(), pa.secret != s0), (True, True))
# 10 wrong proofs burn P and the code; one toast per 10 minutes
pa.fresh(force=True)
s0 = pa.secret
results = [pa.check_pair(pa.hello(), "0" * 64) for _ in range(10)]
check("10th wrong proof burns", (results[8]["burned"], results[9]["burned"], results[9]["toast"]), (False, True, True))
c = pa.hello()
check("burned P refused", pa.check_pair(c, P.pair_proof(s0, c))["ok"], False)
pa.fresh()
results = [pa.check_pair(pa.hello(), "0" * 64) for _ in range(10)]
check("second burn soon after: no second toast", (results[9]["burned"], results[9]["toast"]), (True, False))
clk.t += 601
pa.fresh()
results = [pa.check_pair(pa.hello(), "0" * 64) for _ in range(10)]
check("after 10 minutes the toast can come again", results[9]["toast"], True)
# challenges are capped
for _ in range(100):
    pa.hello()
check("challenges capped", len(pa.challenges) <= P.MAX_CHALLENGES, True)

# sessions, keys and the phone limit
pa = P.Pairing(clock=clk)
pa.fresh()


def pair_phone(pa, device, secret=None):
    pa.fresh()
    secret = secret or pa.secret
    c = pa.hello()
    r = pa.check_pair(c, P.pair_proof(secret, c))
    assert r["ok"], r
    return pa.open_session(r["secret"], c, device, "iPhone Safari"), secret, c


s1, sec1, c1 = pair_phone(pa, "a" * 32)
check("session key derivation", s1.key, hmac.new(sec1.encode(), ("session|" + s1.sid + "|" + c1).encode(), hashlib.sha256).digest())
check("sid is 32 hex", bool(re.fullmatch(r"[0-9a-f]{32}", s1.sid)), True)
check("first phone needs no approval", pa.needs_approval("b" * 32), False)
s2, _, _ = pair_phone(pa, "b" * 32)
check("third phone needs approval", pa.needs_approval("c" * 32), True)
check("a known phone pairing again needs none", pa.needs_approval("a" * 32), False)
s1b, _, _ = pair_phone(pa, "a" * 32)
check("pairing again replaces the old session", (s1.sid in pa.sessions, s1b.sid in pa.sessions, len(pa.sessions)), (False, True, 2))


def signed_headers(s, method, target, seq, body=b"", sig=None):
    return H([("X-Lumen-Sid", s.sid), ("X-Lumen-Seq", str(seq)), ("X-Lumen-Sig", sig or P.sign(s.key, method, target, seq, body))])


t = "/api/state?since=5"
check("signed ok", pa.verify("GET", t, signed_headers(s2, "GET", t, 100), b"") is s2, True)
check("replayed seq refused", pa.verify("GET", t, signed_headers(s2, "GET", t, 100), b""), None)
check("older seq refused", pa.verify("GET", t, signed_headers(s2, "GET", t, 99), b""), None)
check("next seq ok", pa.verify("GET", t, signed_headers(s2, "GET", t, 101), b"") is s2, True)
check("query tamper refused", pa.verify("GET", "/api/state?since=6", signed_headers(s2, "GET", t, 102), b""), None)
check("path tamper refused", pa.verify("POST", "/api/cmd", signed_headers(s2, "POST", "/api/pair", 103, b"{}"), b"{}"), None)
check("method tamper refused", pa.verify("POST", t, signed_headers(s2, "GET", t, 104), b""), None)
body = b'{"id":"a","cmd":"undo"}'
check("body tamper refused", pa.verify("POST", "/api/cmd", signed_headers(s2, "POST", "/api/cmd", 105, body), body.replace(b"undo", b"start")), None)
check("bad sig refused", pa.verify("GET", t, signed_headers(s2, "GET", t, 106, sig="0" * 64), b""), None)
hdr = signed_headers(s2, "GET", t, 107)
hdr.pairs[0] = ("X-Lumen-Sid", s1b.sid)
check("seq signed for another sid refused", pa.verify("GET", t, hdr, b""), None)
check("missing headers refused", pa.verify("GET", t, H([]), b""), None)
check("seq not a number refused", pa.verify("GET", t, H([("X-Lumen-Sid", s2.sid), ("X-Lumen-Seq", "1e5"), ("X-Lumen-Sig", "0" * 64)]), b""), None)
check("a failed check doesn't move seq", pa.verify("GET", t, signed_headers(s2, "GET", t, 102), b"") is s2, True)
check("unknown sid refused", pa.verify("GET", t, H([("X-Lumen-Sid", "f" * 32), ("X-Lumen-Seq", "5"), ("X-Lumen-Sig", "0" * 64)]), b""), None)
clk.t += P.SESSION_MAX + 1
check("12 hours: session gone", pa.verify("GET", t, signed_headers(s2, "GET", t, 200), b""), None)

# remembered phones
clk = Clock()
pa = P.Pairing(clock=clk)
s1, _, _ = pair_phone(pa, "a" * 32)
rem = pa.remember(s1)
check("remembered", (list(rem), rem[s1.sid]["k"], rem[s1.sid]["expires"]), ([s1.sid], s1.key.hex(), int(clk.t + 30 * 86400)))
saved = P.clean_remembered({"phones": rem}, clk.t)
check("clean_remembered keeps it", saved, rem)
# a new run (Anki restarted): the old session is gone; resume makes a fresh key
pa2 = P.Pairing(clock=clk, remembered=saved)
t = "/api/state"
check("old session refused after a restart", pa2.verify("GET", t, signed_headers(s1, "GET", t, 999), b""), None)
c = pa2.hello()
r = pa2.check_resume(c, s1.sid, P.resume_proof(s1.key, c))
check("resume ok", (r["ok"], r.get("label")), (True, "iPhone Safari"))
s3 = pa2.open_session(r["key"], c, "a" * 32, r["label"], s1.sid)
check("resumed key is new", (s3.key != s1.key, s3.key == hmac.new(s1.key, ("session|" + s3.sid + "|" + c).encode(), hashlib.sha256).digest()), (True, True))
check("request signed with the old key refused", pa2.verify("GET", t, H([("X-Lumen-Sid", s3.sid), ("X-Lumen-Seq", "5"), ("X-Lumen-Sig", P.sign(s1.key, "GET", t, 5))]), b""), None)
check("resumed session works", pa2.verify("GET", t, signed_headers(s3, "GET", t, 5), b"") is s3, True)
c = pa2.hello()
check("resume wrong proof", pa2.check_resume(c, s1.sid, P.resume_proof(b"x" * 32, c))["ok"], False)
c = pa2.hello()
check("resume replayed challenge", (pa2.check_resume(c, s1.sid, P.resume_proof(s1.key, c))["ok"],
                                    pa2.check_resume(c, s1.sid, P.resume_proof(s1.key, c))["ok"]), (True, False))
pa2.forget_all()
c = pa2.hello()
check("resume a forgotten phone fails", pa2.check_resume(c, s1.sid, P.resume_proof(s1.key, c))["ok"], False)
clk.t += 31 * 86400
check("remembered phones expire after 30 days", P.clean_remembered({"phones": rem}, clk.t), {})
pa3 = P.Pairing(clock=clk)
a, _, _ = pair_phone(pa3, "a" * 32)
pa3.remember(a)
clk.t += 1
b, _, _ = pair_phone(pa3, "b" * 32)
pa3.remember(b)
clk.t += 1
pa3.sessions.clear()
c_, _, _ = pair_phone(pa3, "c" * 32)
rem3 = pa3.remember(c_)
check("at most 2 remembered (the oldest goes)", sorted(rem3), sorted([b.sid, c_.sid]))
check("forget this phone", sorted(pa3.forget_phone(c_)), [b.sid])
bad_records = {"phones": {"x": {"k": "a" * 64, "expires": 9e12}, "f" * 32: {"k": "zz", "expires": 9e12},
                          "e" * 32: {"k": "a" * 64, "expires": 9e12, "label": "<b>x</b>"}}}
check("clean_remembered drops bad records, cleans labels", P.clean_remembered(bad_records, 0),
      {"e" * 32: {"k": "a" * 64, "label": "A phone", "expires": int(9e12)}})

# ====================================================================== rate limits
mono = Clock(100.0)
lim = P.Limits(clock=mono)
check("5 hellos a minute from one address", [lim.allow("hello", "1.1.1.1") for _ in range(6)], [True] * 5 + [False])
check("another address still ok", lim.allow("hello", "2.2.2.2"), True)
check("pair counts apart from hello", lim.allow("pair", "1.1.1.1"), True)
check("signed routes not limited here", all(lim.allow("cmd", "1.1.1.1") for _ in range(50)), True)
mono.t += 61
check("a minute later ok again", lim.allow("hello", "1.1.1.1"), True)
lim = P.Limits(clock=mono)
got = [lim.allow("hello", f"10.0.0.{i // 4}") for i in range(30)]
check("20 a minute overall", got.count(True), 20)
b = P.Bucket(clock=mono)
check("10 commands burst", [b.take() for _ in range(11)], [True] * 10 + [False])
mono.t += 0.15
check("refills at 10 a second", (b.take(), b.take()), (True, False))

# ====================================================================== labels
UA = {
    "iphone": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
    "ios_chrome": "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) CriOS/120.0 Mobile/15E148 Safari/604.1",
    "android": "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36",
    "samsung": "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/23.0 Chrome/115.0 Mobile Safari/537.36",
    "firefox": "Mozilla/5.0 (Android 14; Mobile; rv:121.0) Gecko/121.0 Firefox/121.0",
    "edge": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Mobile Safari/537.36 EdgA/120.0",
    "desktop": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36",
}
check("labels", [P.label_for(UA[k]) for k in ("iphone", "ios_chrome", "android", "samsung", "firefox", "edge", "desktop")],
      ["iPhone Safari", "iPhone Chrome", "Android Chrome", "Android Samsung", "Android Firefox", "Android Edge", "A phone"])
check("phone's claimed label used when known", P.label_for(UA["desktop"], "iPad Safari"), "iPad Safari")
check("made-up label ignored", P.label_for(UA["iphone"], "<img src=x onerror=1>"), "iPhone Safari")

# ====================================================================== which address
WIFI = {"name": "wlan0", "human": "wlan0", "kind": "wifi", "up": True, "running": True, "ips": ["192.168.1.23"]}
ETH = {"name": "eth0", "human": "eth0", "kind": "ethernet", "up": True, "running": True, "ips": ["10.0.0.5"]}
DOCKER = {"name": "docker0", "human": "docker0", "kind": "ethernet", "up": True, "running": True, "ips": ["172.17.0.1"]}
TS = {"name": "tailscale0", "human": "tailscale0", "kind": None, "up": True, "running": True, "ips": ["100.101.1.2"]}
UTUN = {"name": "utun3", "human": "utun3", "kind": None, "up": True, "running": True, "p2p": True, "ips": ["10.8.0.2"]}
LL = {"name": "en5", "human": "en5", "kind": "ethernet", "up": True, "running": True, "ips": ["169.254.3.4"]}
CGNAT = {"name": "wwan0", "human": "wwan0", "kind": None, "up": True, "running": True, "ips": ["100.64.0.9"]}
HOTSPOT = {"name": "en0", "human": "Wi-Fi", "kind": None, "up": True, "running": True, "ips": ["172.20.10.3"]}
LO = {"name": "lo", "human": "lo", "kind": None, "up": True, "running": True, "loopback": True, "ips": ["127.0.0.1"]}
DOWN = {"name": "wlan1", "human": "wlan1", "kind": "wifi", "up": False, "running": False, "ips": ["192.168.9.9"]}
VETH = {"name": "vEthernet (WSL)", "human": "vEthernet (WSL)", "kind": "ethernet", "up": True, "running": True, "ips": ["172.25.0.1"]}
PUBLIC = {"name": "eth1", "human": "eth1", "kind": "ethernet", "up": True, "running": True, "ips": ["203.0.113.5", "fe80::1"]}
everything = [LO, DOCKER, TS, UTUN, LL, CGNAT, ETH, WIFI, DOWN, VETH, PUBLIC]
cands = P.candidates(everything)
check("only Wi-Fi and Ethernet survive", [d["ip"] for d in cands], ["192.168.1.23", "10.0.0.5"])
check("labels for Wrong network?", [d["label"] for d in cands], ["Wi-Fi · 192.168.1.23", "Ethernet · 10.0.0.5"])
check("the route's address comes first", P.candidates(everything, "10.0.0.5")[0]["ip"], "10.0.0.5")
check("iPhone hotspot (172.20.10.x) by name", P.candidates([HOTSPOT, DOCKER])[0]["ip"], "172.20.10.3")
check("192.168 before 10 before 172", [d["ip"] for d in P.candidates([
    {"name": "e1", "kind": "ethernet", "up": True, "running": True, "ips": ["172.16.0.2"]},
    {"name": "e2", "kind": "ethernet", "up": True, "running": True, "ips": ["10.1.1.1"]},
    {"name": "e3", "kind": "ethernet", "up": True, "running": True, "ips": ["192.168.0.4"]}])], ["192.168.0.4", "10.1.1.1", "172.16.0.2"])
check("no private address: nothing", P.candidates([LO, TS, LL, CGNAT, PUBLIC, DOCKER]), [])
check("choose: none", P.choose([]), None)
check("choose: remembered interface", P.choose(cands, iface="eth0")["ip"], "10.0.0.5")
check("choose: asked address", P.choose(cands, iface="eth0", ip="192.168.1.23")["ip"], "192.168.1.23")
check("choose: unknown falls back to best", P.choose(cands, iface="gone")["ip"], "192.168.1.23")
check("private_rank", [P.private_rank(x) for x in ("192.168.1.1", "10.2.3.4", "172.31.0.1", "172.32.0.1", "127.0.0.1", "0.0.0.0", "::1", "x")],
      [0, 1, 2, -1, -1, -1, -1, -1])
check("ports: last one first", P.ports_to_try(28483)[:2], [28483, 28480])
check("ports: all ten", sorted(P.ports_to_try(0)), list(range(28480, 28490)))
check("ports: a stray port ignored", P.ports_to_try(8765)[0], 28480)

# MCP isolation: the phone range never touches Lumen MCP's, AnkiConnect's or Ankimote's
mcp_setup = load("mcp_setup_probe", os.path.join(ROOT, "mcp_setup.py"))
check("no overlap with MCP ports", set(P.PORTS) & set(mcp_setup.PORTS), set())
check("never 8765", 8765 in P.PORTS, False)
check("not Ankimote's", set(P.PORTS) & set(range(61300, 61500)), set())

# ====================================================================== state and card text
ctx = {"state": "review", "side": "answer", "cid": 77, "finale": False, "game": False, "modal": False, "can_undo": True}
extra = {"progress": {"done": 12, "left": 88}, "labels": ["<10m", "1d", "3d", "8d"],
         "q": "<div>What is <b>2+2</b>?</div><script>alert(1)</script><img src=x.png>[sound:a.mp3]",
         "a": "<div>What is 2+2?</div><hr id=answer><div>Four</div><style>p{}</style>", "deck": "Math::Basics"}
st = P.shape_state(ctx, extra, True)
check("review state", {k: st[k] for k in ("mode", "side", "cid", "progress", "labels", "canUndo")},
      {"mode": "review", "side": "answer", "cid": 77, "progress": {"done": 12, "left": 88}, "labels": ["<10m", "1d", "3d", "8d"], "canUndo": True})
check("card as clean html", st["card"], {"q": '<div>What is <b>2+2</b>?</div><img data-i="0" alt="">', "a": "<div>Four</div>", "n": 1})
check("deck: its own name only, never the folders above it", st["deck"], "Basics")
st = P.shape_state(ctx, extra, False)
check("card off: no card, the deck name still (deck switching shows names)", ("card" in st, st.get("deck")), (False, "Basics"))
LONG_DECK = "AnKing Step Deck::" + "Very long folder name " * 8 + "::Cardiology::Class III antiarrhythmics"
check("deck: a path past 120 characters still keeps the name", P.shape_state(ctx, {"deck": LONG_DECK}, False)["deck"], "Class III antiarrhythmics")
check("deck leaf: odd names", [P.deck_leaf(x) for x in ("A::B", "A::::B ", "Only", "", "A::<b>B</b>")], ["B", "B", "Only", "", "B"])
files = []
st = P.shape_state(dict(ctx, side="question"), extra, True, media_out=files)
check("question side: no answer", st["card"], {"q": '<div>What is <b>2+2</b>?</div><img data-i="0" alt="">', "n": 1})
check("picture names go to the server, never the phone", (files, "x.png" in json.dumps(st)), (["x.png"], False))
st = P.shape_state(ctx, {"q": "{{c1::x}}", "a": 'The <span class="cloze" data-cloze="Paris">Paris</span> is <b>big</b>'}, True)
check("answer without the question part is shown on its own (cloze)", st["card"],
      {"q": "{{c1::x}}", "a": 'The <span class="cloze">Paris</span> is <b>big</b>', "solo": True, "n": 0})
check("audio flag (Replay)", (P.shape_state(ctx, {"audio": True}, False).get("audio"), "audio" in P.shape_state(ctx, {}, False)), (True, False))
check("overview due counts", P.shape_state({"state": "overview"}, {"due": [3, 1, 40], "deck": "D"}, False)["due"], [3, 1, 40])
check("bad due counts dropped", "due" in P.shape_state({"state": "overview"}, {"due": [3, "x", 4]}, False), False)
check("can_undo unknown means allowed", P.shape_state(dict(ctx, can_undo=None), {}, False)["canUndo"], True)
check("finale", P.shape_state(dict(ctx, finale=True), extra, True), {"mode": "finale", "canUndo": True, "modal": False})
check("game", P.shape_state(dict(ctx, game=True), {}, False)["mode"], "game")
check("decks", P.shape_state({"state": "deckBrowser"}, {}, False)["mode"], "decks")
check("overview", P.shape_state({"state": "overview"}, {"deck": "D"}, True), {"mode": "overview", "canUndo": True, "modal": False, "deck": "D"})
check("no deck name on the deck list screen", "deck" in P.shape_state({"state": "deckBrowser"}, {"deck": "D"}, True), False)
check("elsewhere", P.shape_state({"state": "profileManager"}, {}, False)["mode"], "elsewhere")
check("off", P.shape_state(ctx, extra, True, running=False), {"mode": "off"})
check("modal shown", P.shape_state(dict(ctx, modal=True), {}, False)["modal"], True)
check("bad labels dropped", "labels" in P.shape_state(ctx, {"labels": ["a", "b"]}, False), False)
check("strip: tags and entities", P.card_text("a&nbsp;&amp;&lt;b&gt;<br>c<p>d</p>"), "a &<b>\nc\nd")
check("strip: tts and type answer", P.card_text("x[anki:tts lang=en_US]say[/anki:tts] [[type:Back]] [anki:play:q:0] y"), "x y")
check("strip: iframe, svg, audio, video", P.card_text("<iframe>i</iframe><svg><text>s</text></svg><audio>a</audio><video>v</video>ok"), "ok")
check("strip: event handlers can't survive", P.card_text('<div onclick="x">hi</div><a href="javascript:1">l</a>'), "hi\nl")
check("strip: control characters", P.card_text("a\x00b\x1bc\u0085d"), "abcd")
check("2,000 characters at most", len(P.card_text("x" * 5000)), 2000)
check("cap ends with an ellipsis", P.card_text("x" * 5000)[-1], "…")
check("answer part", P.answer_part("<p>q</p><hr id='answer'>A"), "A")
check("answer without hr", P.answer_part("only"), "only")

# ====================================================================== the card's html: an allowlist
def clean(h, media=None):
    return P.clean_html(h, media if media is not None else [])


check("keeps the basics", clean("<b>a</b><i>b</i><u>c</u><em>d</em><strong>e</strong><sub>1</sub><sup>2</sup><br><p>p</p><div>d</div>"),
      "<b>a</b><i>b</i><u>c</u><em>d</em><strong>e</strong><sub>1</sub><sup>2</sup><br><p>p</p><div>d</div>")
check("lists and tables", clean("<ul><li>a<li>b</ul><ol><li>c</ol><table><tr><td colspan=2 rowspan=99>x</td><th>y</th></tr></table>"),
      '<ul><li>a</li><li>b</li></ul><ol><li>c</li></ol><table><tr><td colspan="2">x</td><th>y</th></tr></table>')
check("cloze kept, its answer attribute dropped", clean('<span class="cloze foo" data-cloze="Paris" data-ordinal="1" style="color:red">[...]</span>'),
      '<span class="cloze">[...]</span>')
check("cloze-inactive kept", clean('<span class="cloze-inactive" data-ordinal="2">x</span>'), '<span class="cloze-inactive">x</span>')
check("other classes, ids and styles dropped", clean('<div id="a" class="front big" style="font-size:90px" title="t" lang="en">x</div>'), "<div>x</div>")
check("renamed tags", clean("<del>a</del><strike>b</strike><ins>c</ins><font color=red>d</font><center>e</center><h6>f</h6>"),
      "<s>a</s><s>b</s><u>c</u><span>d</span><div>e</div><h4>f</h4>")
check("unknown tags: words stay", clean("<a href='javascript:alert(1)'>link</a> <label>l</label><foo>bar</foo>"), "link <span>l</span>bar")
check("text escaped", clean("1 &lt; 2 &amp;&amp; 3 &gt; 2 <x"), "1 &lt; 2 &amp;&amp; 3 &gt; 2")
check("hidden parts stay hidden (hints)", clean('<a class=hint href="#" onclick="x">Show hint</a><div id=hint1 class=hint style="display: none">secret</div>after'),
      "Show hintafter")
check("hidden nested", clean('<div style="display:none"><div>a</div>b</div><div hidden>c</div>ok'), "ok")
check("sound, tts and type-in tags go", clean("x[sound:a.mp3][anki:tts lang=en]hi[/anki:tts][[type:Back]][anki:play:q:0]y"), "x    y")
check("text cap", len(re.sub("<[^>]+>", "", clean("<b>" + "x" * 9000 + "</b>"))) <= P.CARD_HTML_TEXT_MAX, True)
check("stray close tags ignored, open ones closed", clean("</b></div>a<b>b<i>c"), "a<b>b<i>c</i></b>")
check("mis-nested closes cleanly", clean("<b><i>x</b>y</i>"), "<b><i>x</i></b>y")

# ---------------------------------------------------------------------- folder paths a template prints: never on the phone
AK_TAGS = ["!AK_UpdateTags::Step1decks::Zanki-Step-Decks::Zanki-Respiratory::Respiratory-Pathology", "#AK_Step1_v12::#AMBOSS::HematOnco",
           "#AK_Step1_v12::#B&B::01_Biochem::08_Hepatitis_8"]
NOISE = AK_TAGS + ["AnKing Test::Step 1::Cardio", "AnKing Test", "Paris"]


def cleann(h, media=None):
    return P.clean_html(h, media if media is not None else [], noise=NOISE)


AK_FRONT = ('<style>.card{}</style><div id="tags-container">' + " ".join(AK_TAGS) + '</div><div class="card">One complication of '
            '<span class="cloze" data-ordinal="1">[...]</span> is AIHA</div><button>Reveal Next</button><button>Toggle All</button>'
            '<a href="https://www.ankingmed.com"><img src="_AnKingIconSmall.png" alt="The AnKing" id="pic"></a>')
m = []
check("AnKing: the tag panel, the buttons and the logo go; the card stays", (P.clean_html(AK_FRONT, m), m),
      ('<div>One complication of <span class="cloze">[...]</span> is AIHA</div>', []))
check("AnKing: same without knowing the tags (the panel goes by its id)", cleann(AK_FRONT), '<div>One complication of <span class="cloze">[...]</span> is AIHA</div>')
for attr in ('id="tags"', 'class="tags"', 'id="tags_container"', 'class="deck-name"', 'id="deck"', 'class="breadcrumbs"', 'class="subdeck"',
             'class="x tag-list"'.replace("tag-list", "tags-list"), 'id="DeckPath"'):
    check(f"a tag or deck panel goes ({attr})", clean(f"<div {attr}>Biology::Cells</div>keep"), "keep")
check("a class that only contains the word stays", clean('<div class="tagsy">x</div><div class="mytags">y</div><span class="tag">z</span>'),
      "<div>x</div><div>y</div><span>z</span>")
check("{{Tags}} printed bare goes", cleann(" ".join(AK_TAGS) + "<br><br>The question"), "The question")
check("{{Deck}} in a line of its own goes", cleann("<div>AnKing Test::Step 1::Cardio</div>Q"), "Q")
check("a labelled line goes with its label", cleann("<p><b>Deck:</b> AnKing Test::Step 1::Cardio</p><div>Tags: " + AK_TAGS[1] + "</div>Q"), "Q")
check("an emptied list item goes, the rest stays", cleann("<ul><li>" + AK_TAGS[0] + "</li><li>keep</li></ul>"), "<ul><li>keep</li></ul>")
check("one ordinary word that is also a tag stays", cleann("<div>Paris</div><div>AnKing Test</div>"), "<div>Paris</div><div>AnKing Test</div>")
check("two tags alone are the tags line", cleann("<div>Paris " + AK_TAGS[1] + "</div>x"), "x")
check("a path inside a sentence stays", cleann("<div>The deck AnKing Test::Step 1::Cardio has 3 cards</div>"),
      "<div>The deck AnKing Test::Step 1::Cardio has 3 cards</div>")
check("code with :: stays", cleann("std::vector&lt;int&gt; and a::b"), "std::vector&lt;int&gt; and a::b")
check("a picture keeps its block", cleann('<div>' + AK_TAGS[0] + '<img src="a.png"></div>'), '<div><img data-i="0" alt=""></div>')
check("a dropped button keeps its neighbours apart", clean("pneumoniae<button>Sketchy</button>Watch it<button>Pixorize</button>Review it<button>x</button>"),
      "pneumoniae<br>Watch it<br>Review it")
check("a button after a block adds no blank line", clean("<div>Extra</div><button>First Aid</button><div>FA p.142</div>"), "<div>Extra</div><div>FA p.142</div>")
check("buttons in a row: one break", clean("IgM<button>Reveal Next</button><button>Toggle All</button><div>Extra</div>"), "IgM<br><div>Extra</div>")
check("no noise given: nothing extra goes", clean("<div>AnKing Test::Step 1::Cardio</div>"), "<div>AnKing Test::Step 1::Cardio</div>")
check("tags matched as whole words only", cleann("<div>xParis yParis</div>"), "<div>xParis yParis</div>")
check("note-type pictures (_name) go, the card's stay", (clean('<img src="_logo.png"><img src="heart.png">', m := []), m),
      ('<img data-i="0" alt="">', ["heart.png"]))
# what the note itself says stays: a cloze answer or a table cell can be made of the note's own tag words
TAGW = ["left", "heart", "failure"]
check("a cloze answer made of the note's tags stays", P.clean_html('The cause is <span class="cloze">left heart failure</span>.', [], noise=TAGW),
      'The cause is <span class="cloze">left heart failure</span>.')
check("a cloze that is the whole block stays", P.clean_html('<div><span class="cloze">left heart failure</span></div>', [], noise=TAGW),
      '<div><span class="cloze">left heart failure</span></div>')
check("a table cell made of the note's tags stays",
      P.clean_html("<table><tr><td>Drug</td><td>Aspirin Clopidogrel</td></tr></table>", [], noise=["Aspirin", "Clopidogrel"]),
      "<table><tr><td>Drug</td><td>Aspirin Clopidogrel</td></tr></table>")
check("a one-cell table of tag words stays", P.clean_html("<table><tr><td>Aspirin - Clopidogrel</td></tr></table>", [], noise=["Aspirin", "Clopidogrel"]),
      "<table><tr><td>Aspirin - Clopidogrel</td></tr></table>")
check("a table's Tags row of paths still goes, whole", cleann("<table><tr><td>Tags</td><td>" + " ".join(AK_TAGS[1:]) + "</td></tr><tr><td>x</td><td>y</td></tr></table>"),
      "<table><tr><td>x</td><td>y</td></tr></table>")
check("some of the note's tags in a line are words, not the tags line", P.clean_html("<div>heart failure</div>", [], noise=TAGW), "<div>heart failure</div>")
check("every plain tag in a line of its own: the {{Tags}} line goes", P.clean_html("<div>Q</div><div>left heart failure</div>", [], noise=TAGW), "<div>Q</div>")
NF = {"tags": TAGW, "decks": [], "fields": ["Q", "Which cause? <b>left</b> heart&nbsp;failure"]}
check("...unless the note's own fields say it (across markup and entities)", P.clean_html("<div>Q</div><div>left heart failure</div>", [], noise=NF),
      "<div>Q</div><div>left heart failure</div>")
check("a labelled tags line isn't in the fields: it goes", P.clean_html("<div>Tags: left heart failure</div><div>Q</div>", [], noise=NF), "<div>Q</div>")
check("paths that aren't in the fields go as before", P.clean_html("<div>" + AK_TAGS[1] + "</div>Q", [], noise={"tags": AK_TAGS, "fields": ["Q"]}), "Q")
check("decks: a path goes, a top-level deck's name stays",
      P.clean_html("<div>Step 1::Cardio</div><div>Pharmacology</div>Q", [], noise={"decks": ["Step 1::Cardio", "Pharmacology"], "fields": ["Q"]}),
      "<div>Pharmacology</div>Q")
check("template: which special fields it uses", [P.prints_field(t, "Tags") for t in (
    "{{Tags}}", "{{text:Tags}}", "{{clickable::Tags}}", "{{#Tags}}x{{/Tags}}", "{{ Tags }}", "{{MyTags}}", "{{Tags 2}}", "{{Front}}", "Tags", "")],
      [True, True, True, True, True, False, False, False, False, False])
check("template: decks", [P.prints_field(t, "Deck", "Subdeck") for t in ("{{Deck}}", "{{Subdeck}}", "{{hint:Deck}}", "{{Decks}}", "{{Tags}}")],
      [True, True, True, False, False])
st = P.shape_state(ctx, {"q": AK_FRONT.replace('class="card"', 'class="x"'), "a": AK_FRONT + "<hr id=answer>Extra: <i>more</i>",
                         "noise": NOISE, "deck": "AnKing Test::Step 1::Cardio"}, True)
check("shape_state: the card without the tags, the deck by name", (st["card"]["a"], st["deck"]), ("Extra: <i>more</i>", "Cardio"))
check("no folder path anywhere in the state", "::" in json.dumps(st), False)
XSS = [
    "<script>alert(1)</script>", "<SCRIPT SRC=//evil/x.js></SCRIPT>", "<img src=x onerror=alert(1)>", "<img src=a.png onerror=alert(1)>",
    "<svg onload=alert(1)><circle/></svg>", "<svg><script>alert(1)</script></svg>", "<iframe src=javascript:alert(1)></iframe>",
    "<body onload=alert(1)>", "<div onmouseover=alert(1)>x</div>", "<a href=javascript:alert(1)>x</a>", "<object data=x.swf></object>",
    "<embed src=x>", "<style>@import 'javascript:alert(1)';</style>", "<link rel=stylesheet href=//evil>", "<meta http-equiv=refresh content='0;url=//evil'>",
    "<math><mtext><table><mglyph><style><img src=x onerror=alert(1)>", "<noscript><p title=\"</noscript><img src=x onerror=alert(1)>\">",
    "<scr<script>ipt>alert(1)</script>", "<img src=\"jav&#x09;ascript:alert(1).png\">", "<div style=\"background:url(javascript:alert(1))\">x</div>",
    "<form action=//evil><input name=x></form>", "<base href=//evil/>", "<template><img src=x onerror=1></template>",
    "<!--<img src=x onerror=1>-->", "<![CDATA[<img src=x onerror=1>]]>", "<video><source onerror=alert(1)></video>", "<audio src=x onerror=1>",
    "<details open ontoggle=alert(1)>x</details>", "<input autofocus onfocus=alert(1)>", "<button formaction=javascript:1>b</button>",
    "<img src=\"data:image/svg+xml,<svg onload=alert(1)>\">", "<a href=\"&#106;avascript:alert(1)\">x</a>", "<p style=\"x:expression(alert(1))\">p</p>",
    "<xmp><img src=x onerror=1></xmp>", "<select><option><img src=x onerror=1></select>", "<textarea><img src=x onerror=1></textarea>",
    "<img/src=x/onerror=alert(1)>", "<IMG SRC=\"x.PNG\" ONERROR=\"alert(1)\">",
]
for v in XSS:
    out = clean(v)
    tags = re.findall(r"<\s*/?\s*([a-zA-Z0-9]+)", out)
    attrs = re.findall(r"\s([a-zA-Z-]+)=", out)
    bad = [t for t in tags if t.lower() not in P._KEEP] + [a for a in attrs if a not in ("class", "colspan", "rowspan", "data-i", "alt")]
    check(f"XSS {v[:50]!r}: only allowed tags and attributes", bad, [])
    check(f"XSS {v[:50]!r}: no handlers or scripts", re.search(r"(?i)\bon[a-z]+=|javascript:|<script|<svg|<iframe|<style|src=", out), None)
m = []
check("pictures numbered, names kept aside", (clean('<img src="a b.png"><img src="c.JPG" alt="A &quot;cat&quot;"><img src="a b.png">', m), m),
      ('<img data-i="0" alt=""><img data-i="1" alt="A &quot;cat&quot;"><img data-i="0" alt="">', ["a b.png", "c.JPG"]))
m = []
clean("".join(f'<img src="p{i}.png">' for i in range(40)), m)
check("at most 16 pictures", len(m), P.MAX_IMAGES)
for src in ("../x.png", "%2e%2e%2fx.png", "a/b.png", "a\\b.png", "/etc/x.png", "//evil/x.png", "http://e/x.png", "https://e/x.png",
            "file:///x.png", "data:image/png;base64,AAAA", ".hidden.png", "x.svg", "x.html", "x", "x.png\x00.txt", "C:x.png", "", "x.mp3"):
    check(f"media name refused {src!r}", P.media_name(src), "")
check("media names allowed", [P.media_name(x) for x in ("a.png", "b c.JPEG", "%E2%9C%93.gif", "x.webp")], ["a.png", "b c.JPEG", "✓.gif", "x.webp"])
check("sniff", (P.sniff_image(b"\x89PNG\r\n\x1a\n....", "png"), P.sniff_image(b"<svg>", "png"), P.sniff_image(b"\xff\xd8\xff\xe0", "jpg"),
                P.sniff_image(b"GIF89a", "gif"), P.sniff_image(b"RIFF\0\0\0\0WEBPVP8 ", "webp"), P.sniff_image(b"<html>", "gif")),
      (True, False, True, True, True, False))

# picture sizes from the first bytes (the phone sizes each box before the picture arrives)
import struct  # noqa: E402
PNG_HEAD = b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 640, 360) + b"\x08\x06\x00\x00\x00"
GIF_HEAD = b"GIF89a" + struct.pack("<HH", 32, 17)
BMP_HEAD = b"BM" + b"\x00" * 16 + struct.pack("<ii", 300, -200)
JPEG_HEAD = (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9 + b"\xff\xe1" + struct.pack(">H", 8) + b"Exif\x00\x00"
             + b"\xff\xc2" + struct.pack(">HBHH", 17, 8, 480, 800) + b"\x03")
WEBP_X = b"RIFF\x00\x00\x00\x00WEBPVP8X" + struct.pack("<I", 10) + b"\x10\x00\x00\x00" + (1023).to_bytes(3, "little") + (767).to_bytes(3, "little")
WEBP_L = b"RIFF\x00\x00\x00\x00WEBPVP8L" + struct.pack("<I", 5) + b"\x2f" + struct.pack("<I", (99) | (49 << 14))
WEBP_Y = b"RIFF\x00\x00\x00\x00WEBPVP8 " + struct.pack("<I", 10) + b"\x00\x00\x00\x9d\x01\x2a" + struct.pack("<HH", 641, 359)
check("image size: png, gif, bmp, jpeg (behind EXIF, progressive), webp three ways",
      [P.image_size(x) for x in (PNG_HEAD, GIF_HEAD, BMP_HEAD, JPEG_HEAD, WEBP_X, WEBP_L, WEBP_Y)],
      [[640, 360], [32, 17], [300, 200], [800, 480], [1024, 768], [100, 50], [641, 359]])
def exif_jpeg(orient, order="II", w=480, h=320):
    """A JPEG head whose EXIF says how to turn it (a phone camera's portrait photo is stored sideways, Orientation 6)."""
    e = "<" if order == "II" else ">"
    ifd = struct.pack(e + "H", 2) + struct.pack(e + "HHI", 0x010F, 2, 4) + b"Cam\x00" + struct.pack(e + "HHIHH", 0x0112, 3, 1, orient, 0) + b"\x00" * 4
    tiff = order.encode() + struct.pack(e + "HI", 42, 8) + ifd
    app1 = b"Exif\x00\x00" + tiff
    return (b"\xff\xd8\xff\xe0" + struct.pack(">H", 16) + b"JFIF\x00" + b"\x00" * 9 + b"\xff\xe1" + struct.pack(">H", len(app1) + 2) + app1
            + b"\xff\xc0" + struct.pack(">HBHH", 17, 8, h, w) + b"\x03")


check("image size: a photo turned by its EXIF has the size it's shown at",
      [P.image_size(exif_jpeg(o)) for o in (1, 3, 5, 6, 7, 8)] + [P.image_size(exif_jpeg(6, "MM")), P.image_size(exif_jpeg(8, "MM"))],
      [[480, 320], [480, 320], [320, 480], [320, 480], [320, 480], [320, 480], [320, 480], [320, 480]])
check("image size: broken EXIF is ignored", [P.image_size(x) for x in (exif_jpeg(6).replace(b"II*\x00", b"XX*\x00"),
                                                                   exif_jpeg(6).replace(b"II*\x00\x08", b"II*\x00\xf0"))],
      [[480, 320], [480, 320]])
check("image size: unknown, cut short or silly", [P.image_size(x) for x in (b"", b"<svg>", b"\xff\xd8\xff", PNG_HEAD[:20], b"GIF89a\x00\x00\x05\x00",
                                                                          b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 99999, 5))],
      [None] * 6)

# ====================================================================== the deck list
tree = {"children": [
    {"id": 1, "name": "Default", "new": 0, "learn": 0, "review": 0, "children": []},
    {"id": 2, "name": "Bio<b>logy</b>", "new": 5, "learn": 2, "review": 30, "collapsed": True, "children": [
        {"id": 3, "name": "Cells", "new": 5, "learn": 0, "review": 10, "children": [
            {"id": 4, "name": "Organelles", "new": 1, "learn": 0, "review": "x", "children": []}]}]},
    {"id": 0, "name": "bad", "children": []}]}
rows = P.deck_rows(tree)
check("deck rows: flattened in order with depth", [(r["id"], r["n"], r["d"], r["k"], r["c"]) for r in rows],
      [(1, "Default", 0, False, False), (2, "Biology", 0, True, True), (3, "Cells", 1, True, False), (4, "Organelles", 2, False, False)])
check("deck rows: names and counts only", sorted(rows[1]), ["c", "d", "id", "k", "lrn", "n", "new", "rev"])
check("deck rows: counts", [(r["new"], r["lrn"], r["rev"]) for r in rows], [(0, 0, 0), (5, 2, 30), (5, 0, 10), (1, 0, 0)])
check("deck rows: capped", len(P.deck_rows({"children": [{"id": i + 1, "name": str(i)} for i in range(900)]})), P.MAX_DECKS)

# StateBox long poll
box = P.StateBox()
box.set({"mode": "decks"})
seq0 = box.seq
check("same state: no change", box.set({"mode": "decks"}), False)
t0 = time.monotonic()
check("since older: at once", box.wait(seq0 - 1, 5)[0], seq0)
check("timeout returns the same", box.wait(seq0, 0.2)[0], seq0)
threading.Timer(0.2, lambda: box.set({"mode": "overview"})).start()
got = box.wait(seq0, 5)
check("wakes on change", (got[0], got[1]["mode"]), (seq0 + 1, "overview"))
threading.Timer(0.2, box.kick).start()
t0 = time.monotonic()
got = box.wait(box.seq, 5)
check("kick wakes a poll", time.monotonic() - t0 < 2, True)

# settings
check("settings defaults", P.settings(None), {"show_card": False, "auto_stop_min": 15, "iface": "", "port": 0, "firewall_told": False,
                                           "card_reset_v1": False})
check("settings bad values", P.settings({"auto_stop_min": 7, "port": 8765, "show_card": 1}),
      {"show_card": False, "auto_stop_min": 15, "iface": "", "port": 0, "firewall_told": False, "card_reset_v1": False})
# Show the card: on only for a real true. Missing, broken or odd values (the card would go over the Wi-Fi) are off
for raw in (None, {}, [], "x", {"show_card": None}, {"show_card": "true"}, {"show_card": "false"}, {"show_card": 1}, {"show_card": "1"},
            {"show_card": [True]}, {"show_card": {}}, {"show_card": False}):
    check(f"show_card off for {raw!r}", P.settings(raw)["show_card"], False)
check("show_card on for true", P.settings({"show_card": True})["show_card"], True)
shipped = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))["phone"]
check("config.json ships show_card off, reset not done", (shipped["show_card"], shipped["card_reset_v1"]), (False, False))
check("config.json phone keys = settings keys", sorted(shipped), sorted(P.settings(None)))
# the one-time reset (Lumen 1.1.0): off once, with the marker; then the user's choice sticks
check("reset: an install with it on", P.card_reset_once({"show_card": True, "auto_stop_min": 30, "port": 28483}),
      {"show_card": False, "auto_stop_min": 30, "iface": "", "port": 28483, "firewall_told": False, "card_reset_v1": True})
check("reset: no phone settings yet", P.card_reset_once(None)["show_card"], False)
check("reset: a broken phone setting", P.card_reset_once("oops")["card_reset_v1"], True)
check("reset: done before, on stays on", P.card_reset_once({"show_card": True, "card_reset_v1": True}), None)
check("reset: done before, off stays off", P.card_reset_once({"show_card": False, "card_reset_v1": True}), None)
check("reset: an odd marker counts as not done", P.card_reset_once({"show_card": True, "card_reset_v1": "yes"})["show_card"], False)
check("settings good values", (P.settings({"auto_stop_min": 60, "port": 28482})["auto_stop_min"], P.settings({"port": 28482})["port"]), (60, 28482))

# a phone part way through joining (it asked for a challenge and hasn't used it yet)
clk = Clock()
pj = P.Pairing(clock=clk)
check("pending: nobody", pj.pending(20), False)
c_ = pj.hello()
check("pending: a phone just asked", pj.pending(20), True)
clk.t += 25
check("pending: long ago doesn't count", pj.pending(20), False)
c_ = pj.hello()
pj.fresh()
pj.check_pair(c_, P.pair_proof(pj.secret, c_))
check("pending: pairing used it up", pj.pending(20), False)

# ====================================================================== the real server, with a fake Anki
STATE_DIR = tempfile.mkdtemp(prefix="lumen-phone-test-")
os.environ["LUMEN_TEST_STATE_DIR"] = STATE_DIR


class Hook(list):
    def append(self, fn):
        super().append(fn)

    def remove(self, fn):
        if fn in self:
            super().remove(fn)


class FakeTaskman:
    def run_on_main(self, fn):
        threading.Thread(target=fn, daemon=True).start()


class FakeAddons:
    cfg = {"phone": {"firewall_told": True}}

    def addonFromModule(self, _n):
        return "lumen"

    def getConfig(self, _n):
        return json.loads(json.dumps(self.cfg))

    def writeConfig(self, _n, c):
        self.cfg = c

    def allAddons(self):
        return []


fake_mw = types.SimpleNamespace(taskman=FakeTaskman(), addonManager=FakeAddons(), state="review", col=object(), web=None,
                                pm=types.SimpleNamespace(base=STATE_DIR))
aqt = types.ModuleType("aqt")
aqt.mw = fake_mw
aqt.gui_hooks = types.SimpleNamespace(**{n: Hook() for n in (
    "reviewer_did_show_question", "reviewer_did_show_answer", "reviewer_did_answer_card", "state_did_change", "state_will_change",
    "operation_did_execute", "webview_will_set_content", "webview_did_receive_js_message", "profile_will_close", "main_window_did_init")})
sys.modules["aqt"] = aqt
anki = types.ModuleType("anki")
anki_utils = types.ModuleType("anki.utils")
anki_utils.strip_html = lambda s: re.sub("<[^>]+>", "", s)
sys.modules["anki"] = anki
sys.modules["anki.utils"] = anki_utils
pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg
sys.modules["lumen.phone_proto"] = P
P.__package__ = "lumen"
RA = load("lumen.remote_actions", os.path.join(ROOT, "remote_actions.py"), "lumen")
load("lumen.util", os.path.join(ROOT, "util.py"), "lumen")
load("lumen.vault", os.path.join(ROOT, "vault.py"), "lumen")
load("lumen.phone_net", os.path.join(ROOT, "phone_net.py"), "lumen")
S = load("lumen.phone_server", os.path.join(ROOT, "phone_server.py"), "lumen")

# Show the card starts off once per install (setup() runs it), and the window's switch follows the setting
FakeAddons.cfg = {"phone": {"firewall_told": True, "show_card": True, "port": 28484}, "other": 1}
sys.modules["lumen.util"].invalidate_conf()
S._card_reset_once()
check("server reset: turned off, marker set, rest kept", (fake_mw.addonManager.cfg["phone"]["show_card"], fake_mw.addonManager.cfg["phone"]["card_reset_v1"],
      fake_mw.addonManager.cfg["phone"]["port"], fake_mw.addonManager.cfg["phone"]["firewall_told"], fake_mw.addonManager.cfg["other"]), (False, True, 28484, True, 1))
check("server reset: the window's switch shows off", S.view()["show_card"], False)
S.set_show_card(True)
S._card_reset_once()
check("server reset: only once, the user's choice sticks", (S.settings()["show_card"], S.view()["show_card"]), (True, True))
check("server reset: a saved setting keeps the marker", fake_mw.addonManager.cfg["phone"]["card_reset_v1"], True)
FakeAddons.cfg = {"phone": {"firewall_told": True}}
fake_mw.addonManager.cfg = FakeAddons.cfg
sys.modules["lumen.util"].invalidate_conf()
S._card_reset_once()
check("server reset: a fresh install starts off", (S.settings()["show_card"], S.view()["show_card"]), (False, False))
fake_mw.addonManager.cfg = FakeAddons.cfg = {"phone": {"firewall_told": True}}
sys.modules["lumen.util"].invalidate_conf()
srv_setup = open(os.path.join(ROOT, "phone_server.py"), encoding="utf-8").read().split("def setup() -> None:")[1].split("\ndef ")[0]
check("setup() runs the reset once at start", "_card_reset_once()" in srv_setup, True)

ran = []
SCREEN = {"state": "review", "side": "question", "cid": 1700000000123}


def fake_run(action, source, cid=None, *, cmd_id=None, **_k):
    ran.append((action, source, cid, cmd_id))
    if cid is not None and cid != SCREEN["cid"]:
        return {"ok": False, "why": "stale_card", "verb": "ignore", "state": {}}
    if action == "show_answer":
        SCREEN["side"] = "answer"
    elif action in ("again", "hard", "good", "easy"):
        SCREEN["side"], SCREEN["cid"] = "question", SCREEN["cid"] + 1
    return {"ok": True, "why": "", "verb": action, "state": {}}


RA.run = fake_run
RA.context = lambda: dict(RA.blank_context(), **SCREEN)
S._snapshot = lambda: P.shape_state(RA.context(), {"progress": {"done": 1, "left": 2}}, False, S._st["server"] is not None)
S._refresh = lambda *_a: S._refresh_now()
S._pill_update = lambda: None
S._start_timers = lambda: None
S._stop_timers = lambda: None
orig_connected = S._connected
S._connected = lambda label, h: None
S._main = lambda fn: fn()


def start_server(port_hint=0):
    """phone_server.start() would choose a LAN address; here: 127.0.0.1 on a free port, same server class."""
    srv = S._Server(("127.0.0.1", 0), S._Handler)
    S._load_files()
    S._pair = P.Pairing(remembered=S._load_remembered())
    S._box = P.StateBox()
    S._st.update(server=srv, ip="127.0.0.1", port=srv.server_address[1], stopping=False, started=time.time(), activity=time.time(), dialog=True)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.1}, daemon=True).start()
    S._refresh_now()
    return srv


def web(method, path, body=None, headers=None, host=None):
    port = S._st["port"]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    h = {"Host": host or f"127.0.0.1:{port}"}
    h.update(headers or {})
    data = None
    if body is not None:
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    conn.request(method, path, body=data, headers=h)
    r = conn.getresponse()
    raw = r.read()
    out = (r.status, dict((k.lower(), v) for k, v in r.getheaders()), raw)
    conn.close()
    return out


srv = start_server()
port = S._st["port"]

st_, hd, raw = web("GET", "/")
check("page served", (st_, hd.get("content-type"), b"/phone.js" in raw), (200, "text/html; charset=utf-8", True))
check("CSP header", hd.get("content-security-policy"), P.CSP)
check("security headers", (hd.get("x-content-type-options"), hd.get("referrer-policy"), hd.get("permissions-policy")),
      ("nosniff", "no-referrer", "camera=(), microphone=(), geolocation=()"))
check("no CORS headers", [k for k in hd if k.startswith("access-control")], [])
check("server header has no version", hd.get("server"), "Lumen")
check("page has no user data", re.search(rb"[0-9]{13}|#k=", raw), None)
check("viewport allows zoom", (b"maximum-scale" in raw, b"user-scalable" in raw), (False, False))
check("no inline script", re.search(rb"<script(?![^>]*\bsrc=)", raw), None)
st_, hd, _ = web("GET", "/mcp")
check("/mcp 404 empty", (st_, hd.get("content-length")), (404, "0"))
check("POST /mcp 404", web("POST", "/mcp", {"jsonrpc": "2.0"})[0], 404)
check("wrong Host 403", web("GET", "/", host=f"evil.example:{port}")[0], 403)
check("foreign Origin 403", web("GET", "/api/hello", headers={"Origin": "http://evil.example"})[0], 403)
check("null Origin 403", web("GET", "/api/hello", headers={"Origin": "null"})[0], 403)
st_, hd, raw = web("GET", "/api/hello")
check("hello", (st_, hd.get("cache-control"), "c" in json.loads(raw)), (200, "no-store", True))

# pair with the typed code over HTTP
S._pair.fresh(force=True)
code = S._pair.code
c = json.loads(web("GET", "/api/hello")[2])["c"]
dev = "d" * 32
r = web("POST", "/api/pair", {"c": c, "proof": P.pair_proof(code, c), "device": dev, "label": "iPhone Safari"})
check("pair with the typed code", r[0], 200)
sid = json.loads(r[2])["sid"]
K = P.session_key(code, sid, c)
seqn = [int(time.time() * 1e6)]


def signed(method, path, body=None, seq=None, key=None, sid_=None):
    raw = b"" if body is None else json.dumps(body).encode()
    if seq is None:
        seqn[0] += 1
        seq = seqn[0]
    hdr = {"X-Lumen-Sid": sid_ or sid, "X-Lumen-Seq": str(seq), "X-Lumen-Sig": P.sign(key or K, method, path, seq, raw)}
    st, hd, out = web(method, path, raw if body is not None else None, hdr)
    return st, (json.loads(out) if out else None), seq


st_, j, _ = signed("GET", "/api/state")
check("state after pairing", (st_, j["mode"], j["side"], j["cid"], j["canUndo"]), (200, "review", "question", 1700000000123, True))
check("no card text by default", "card" in j, False)
st_, j, seq_used = signed("POST", "/api/cmd", {"id": "c1", "cmd": "show_answer", "cid": 1700000000123})
check("show answer", (st_, j["ok"], j["why"], j["state"]["side"]), (200, True, "", "answer"))
check("ran through remote_actions as the phone", ran[-1][:3], ("show_answer", "phone", 1700000000123))
check("replayed command refused 401", signed("POST", "/api/cmd", {"id": "c1", "cmd": "show_answer", "cid": 1700000000123}, seq=seq_used)[0], 401)
st_, j, _ = signed("POST", "/api/cmd", {"id": "c2", "cmd": "answer", "ease": 3, "cid": 1700000000123})
check("answer Good", (j["ok"], j["state"]["cid"], j["state"]["side"]), (True, 1700000000124, "question"))
st_, j, _ = signed("POST", "/api/cmd", {"id": "c3", "cmd": "answer", "ease": 1, "cid": 1700000000123})
check("stale card refused", (j["ok"], j["why"]), (False, "stale_card"))
check("bad command 400", signed("POST", "/api/cmd", {"id": "c4", "cmd": "suspend"})[0], 400)
st_, j, _ = signed("POST", "/api/cmd", {"id": "c5", "cmd": "undo"})
check("undo", (st_, ran[-1][0], ran[-1][3].endswith(":c5")), (200, "undo", True))
check("wrong key 401", signed("GET", "/api/state", key=b"x" * 32)[0], 401)
check("forged sid 401", signed("GET", "/api/state", sid_="e" * 32)[0], 401)
# long poll: answers when the state changes
since = signed("GET", "/api/state")[1]["seq"]
threading.Timer(0.3, lambda: (SCREEN.update(side="answer"), S._refresh_now())).start()
t0 = time.monotonic()
st_, j, _ = signed("GET", f"/api/state?since={since}")
check("long poll wakes on change", (st_, j["side"], j["seq"] > since, time.monotonic() - t0 < 5), (200, "answer", True, True))
# show the card setting
S._snapshot = lambda: P.shape_state(RA.context(), {"q": "<b>Q</b>", "a": "<hr id=answer>A"}, S.settings()["show_card"], True)
S.set_show_card(True)
st_, j, _ = signed("GET", "/api/state")
st_, j, _ = signed("GET", f"/api/state?since={j['seq'] - 1}")
check("card text when on", j.get("card"), {"q": "<b>Q</b>", "a": "A", "n": 0})

# ---------------------------------------------------------------------- pictures on the card: signed, current card only
MEDIA_DIR = os.path.join(STATE_DIR, "collection.media")
os.makedirs(MEDIA_DIR, exist_ok=True)
PNG = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 4
for name, data in (("good.png", PNG), ("fake.png", b"<script>alert(1)</script>"), ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * (P.MEDIA_MAX + 10)),
                   ("pic.JPG", b"\xff\xd8\xff\xe0" + b"j" * 50)):
    with open(os.path.join(MEDIA_DIR, name), "wb") as f:
        f.write(data)
with open(os.path.join(STATE_DIR, "outside.png"), "wb") as f:
    f.write(PNG)
try:
    os.symlink(os.path.join(STATE_DIR, "outside.png"), os.path.join(MEDIA_DIR, "link.png"))
    have_link = True
except (OSError, NotImplementedError):
    have_link = False
check("read_media: a picture", S.read_media(MEDIA_DIR, "good.png"), (PNG, "image/png"))
check("read_media: jpeg by its bytes", S.read_media(MEDIA_DIR, "pic.JPG")[1], "image/jpeg")
check("read_media: wrong bytes for the type", S.read_media(MEDIA_DIR, "fake.png"), (None, ""))
check("read_media: over 5 MB", S.read_media(MEDIA_DIR, "big.png"), (None, ""))
check("read_media: no way out of the folder", [S.read_media(MEDIA_DIR, n)[0] for n in ("../outside.png", "/etc/passwd", "..", ".", "")], [None] * 5)
check("read_media: a missing file", S.read_media(MEDIA_DIR, "none.png"), (None, ""))
if have_link:
    check("read_media: a link pointing out of the folder", S.read_media(MEDIA_DIR, "link.png"), (None, ""))
with open(os.path.join(MEDIA_DIR, "sized.png"), "wb") as f:
    f.write(PNG_HEAD + b"\x00" * 64)
check("picture sizes: read from the file, only real pictures inside the folder",
      S.picture_sizes(MEDIA_DIR, ["sized.png", "fake.png", "none.png", "../outside.png"] + (["link.png"] if have_link else [])),
      [[640, 360], None, None, None] + ([None] if have_link else []))
check("picture sizes: remembered", any(k[0].endswith("sized.png") for k in S._sizes), True)


class FakeDecks:
    names = {1: "Default", 2: "Biology", 3: "Biology::Cells"}
    selected = []

    def get(self, did, default=True):
        return {"id": did, "name": self.names[did]} if did in self.names else None

    def select(self, did):
        self.selected.append(did)

    def get_current_id(self):
        return self.selected[-1] if self.selected else 1

    def name(self, did):
        return self.names.get(did, "?")


def node(did, name, n, l, r, kids=(), collapsed=False):
    return types.SimpleNamespace(deck_id=did, name=name, new_count=n, learn_count=l, review_count=r, collapsed=collapsed, children=list(kids))


class FakeSched:
    def deck_due_tree(self):
        return node(0, "", 0, 0, 0, [node(1, "Default", 0, 0, 0), node(2, "Biology", 4, 1, 9, [node(3, "Cells", 4, 0, 2)], True)])

    def counts(self):
        return (0, 0, 0) if FakeDecks.selected and FakeDecks.selected[-1] == 1 else (4, 1, 9)


moved, timebox = [], []
fake_mw.col = types.SimpleNamespace(media=types.SimpleNamespace(dir=lambda: MEDIA_DIR), decks=FakeDecks(), sched=FakeSched(),
                                    startTimebox=lambda: timebox.append(1))
fake_mw.moveToState = lambda st, *a: moved.append(st)
cid0 = SCREEN["cid"]
S._set_media(cid0, ["good.png", "fake.png", "big.png", "link.png", "../outside.png", "pic.JPG"])


def signed_raw(path, seq_sign_path=None):
    seqn[0] += 1
    hdr = {"X-Lumen-Sid": sid, "X-Lumen-Seq": str(seqn[0]), "X-Lumen-Sig": P.sign(K, "GET", seq_sign_path or path, seqn[0], b"")}
    return web("GET", path, None, hdr)


st_, hd, raw = signed_raw(f"/api/media?c={cid0}&i=0")
check("media: the picture, signed", (st_, hd.get("content-type"), raw == PNG, hd.get("cache-control"), hd.get("x-content-type-options")),
      (200, "image/png", True, "no-store", "nosniff"))
check("media: CSP on it too", hd.get("content-security-policy"), P.CSP)
check("media: jpeg", signed_raw(f"/api/media?c={cid0}&i=5")[1].get("content-type"), "image/jpeg")
check("media: refused files", [signed_raw(f"/api/media?c={cid0}&i={i}")[0] for i in (1, 2, 3, 4)], [404] * 4)
check("media: past the card's pictures", signed_raw(f"/api/media?c={cid0}&i=9")[0], 404)
check("media: another card", signed_raw(f"/api/media?c={cid0 + 1}&i=0")[0], 404)
check("media: unsigned", web("GET", f"/api/media?c={cid0}&i=0")[0], 401)
check("media: signature for another query", signed_raw(f"/api/media?c={cid0}&i=5", seq_sign_path=f"/api/media?c={cid0}&i=0")[0], 401)
check("media: no query 404", web("GET", "/api/media")[0], 404)
S.set_show_card(False)
check("media: card off, no pictures", signed_raw(f"/api/media?c={cid0}&i=0")[0], 404)
S.set_show_card(True)
S._set_media(None, [])
check("media: nothing on screen", signed_raw(f"/api/media?c={cid0}&i=0")[0], 404)

# ---------------------------------------------------------------------- decks: the list and choosing one
st_, j, _ = signed("GET", "/api/decks")
check("decks: names and counts", (st_, j["ok"], [(r["id"], r["n"], r["d"], r["new"], r["lrn"], r["rev"]) for r in j["decks"]]),
      (200, True, [(1, "Default", 0, 0, 0, 0), (2, "Biology", 0, 4, 1, 9), (3, "Cells", 1, 4, 0, 2)]))
check("decks: nothing else", (sorted(j), sorted(j["decks"][1])), (["current", "decks", "ok", "why"], ["c", "d", "id", "k", "lrn", "n", "new", "rev"]))
check("decks: unsigned 401", web("GET", "/api/decks")[0], 401)
st_, j, _ = signed("POST", "/api/deck", {"id": "k1", "did": 3})
check("deck: study it (cards due: straight to the review)", (st_, j["ok"], FakeDecks.selected[-1], moved[-1], len(timebox)), (200, True, 3, "review", 1))
st_, j, _ = signed("POST", "/api/deck", {"id": "k2", "did": 1})
check("deck: nothing due goes to its study page", (j["ok"], moved[-1]), (True, "overview"))
st_, j, _ = signed("POST", "/api/deck", {"id": "k3", "did": 99})
check("deck: unknown deck refused", (j["ok"], j["why"], FakeDecks.selected[-1]), (False, "not_now", 1))
SCREEN["modal"] = True
n_moved = len(moved)
st_, j, _ = signed("POST", "/api/deck", {"id": "k4", "did": 2})
check("deck: a dialog open in Anki, refused politely", (j["ok"], j["why"], len(moved)), (False, "modal", n_moved))
SCREEN.pop("modal")
check("deck: bad body 400", signed("POST", "/api/deck", {"id": "k5", "did": "2"})[0], 400)
check("deck: unsigned 401", web("POST", "/api/deck", {"id": "k6", "did": 2})[0], 401)
check("deck: a phone that starts studying is noted (the window may step aside)", 0 < time.time() - S._st["phone_study"] < 30, True)

# ---------------------------------------------------------------------- the Phone remote window steps aside when its phone starts studying
check("window rule: a phone joined while it was open, none half way", [S.window_done(1, True, False), S.window_done(0, True, False),
      S.window_done(2, False, False), S.window_done(1, True, True)], [True, False, False, False])
closed, toasts = [], []
qt_ = types.ModuleType("aqt.qt")
qt_.QTimer = types.SimpleNamespace(singleShot=lambda ms, fn: fn())
sys.modules["aqt.qt"] = qt_
dlg_ = types.ModuleType("lumen.phone_dialog")
dlg_.auto_close = lambda: closed.append(1) or True
sys.modules["lumen.phone_dialog"] = dlg_
orig_toast, S._toast = S._toast, toasts.append
S._pair.challenges.clear()
S.dialog_open(True)
fake_mw.state = "review"
S._st["phone_study"] = 0.0
S._on_state_did_change("review", "overview")
check("window: a deck started on the computer before any phone joined leaves it (still connecting)", closed, [])
S._st["phone_study"] = time.time()
S._on_state_did_change("review", "overview")
check("window: open for something else (no phone joined since it opened) stays", (closed, S._st["phone_study"]), ([], 0.0))
orig_connected("iPhone Safari", "h1")
check("window: a phone joined while it was open", S._st["dialog_joined"], 1)
S._pair.hello()
S._st["phone_study"] = time.time()
S._on_state_did_change("review", "overview")
check("window: another phone half way through joining keeps it (started from the phone)", closed, [])
S._st["phone_study"] = 0.0
S._on_state_did_change("review", "overview")
check("window: another phone half way through joining keeps it (started on the computer)", closed, [])
S._pair.challenges.clear()
S._on_state_did_change("overview", "deckBrowser")
check("window: the computer only opening a deck's page leaves it", closed, [])
S._st["phone_study"] = time.time() - 20   # (a phone's choice long ago: this start is the computer's)
S._on_state_did_change("review", "overview")
check("window: the phone it was opened for joined, then a deck started on the computer: it goes, with its own note",
      (closed, toasts, S._st["phone_study"]), ([1], [S.study_note(False)], 0.0))
check("window: that note doesn't say the phone started it", ("from your phone" in toasts[0], "green dot" in toasts[0]), (False, True))
S._on_state_did_change("review", "review")
check("window: review to review on the computer (only once per start)", closed, [1])
S._st["phone_study"] = time.time()
S._on_state_did_change("review", "overview")
check("window: the phone it was opened for starts studying: it goes, with a note", (closed, toasts[1:], "green dot" in toasts[-1]),
      ([1, 1], [S.study_note(True)], True))
check("window: the phone's note", S.study_note(True).startswith("Studying from your phone."), True)
S._on_state_did_change("review", "review")
check("window: only once per start", closed, [1, 1])
S._st["phone_study"] = time.time()
S._on_state_did_change("review", "review")
check("window: the phone switching decks mid-review counts", closed, [1, 1, 1])
S.dialog_open(True)
check("window: opened again, it waits for a new phone", S._st["dialog_joined"], 0)
S._on_state_did_change("review", "overview")
check("window: opened again with that phone connected, a deck started on the computer leaves it", closed, [1, 1, 1])
S.dialog_open(False)
S._st["phone_study"] = 0.0
S._toast = orig_toast
# a phone typing the code asks for a challenge when the code screen shows and every 25 s while it's in use
# (web/phone/phone.js joining): the window's "part way through joining" (pending(30)) sees it all along
clk = Clock()
pj = P.Pairing(clock=clk)
seen = []
for t_ in range(0, 150):
    if t_ % 25 == 0:
        pj.hello()
    seen.append(pj.pending(30))
    clk.t += 1
check("joining: a phone typing the code counts the whole time", all(seen), True)
clk.t += 31
check("joining: a phone that stopped no longer counts", pj.pending(30), False)
check("joining: the server's window and the page's rounds agree",
      ("_pair.pending(30)" in open(os.path.join(ROOT, "phone_server.py"), encoding="utf-8").read(),
       "join.timer = setTimeout(joining, 25000);" in open(os.path.join(ROOT, "web/phone/phone.js"), encoding="utf-8").read()), (True, True))


# what a card's template prints decides what the phone may leave out: a Cloze or Basic note never prints its tags
class _NoiseNote:
    tags = ["left", "heart", "failure"]
    fields = ["The most common cause of right heart failure is {{c1::left heart failure}}.", ""]


class _NoiseCard:
    did, odid = 3, 0

    def __init__(self, qfmt, afmt=""):
        self.t = {"qfmt": qfmt, "afmt": afmt}

    def template(self):
        return self.t

    def note(self):
        return _NoiseNote()

    def current_deck_id(self):
        return 3


class _NoTemplateCard(_NoiseCard):
    def template(self):
        raise AttributeError("template")


n0 = S._card_noise(_NoiseCard("{{cloze:Text}}", "{{cloze:Text}}<br>{{Back Extra}}"))
check("card noise: a template that prints neither: no tags, no decks, the fields", (n0["tags"], n0["decks"], len(n0["fields"])), ([], [], 2))
n1 = S._card_noise(_NoiseCard("{{Front}}", "{{FrontSide}}<div>{{Tags}}</div>"))
check("card noise: {{Tags}} on the back: the tags", (n1["tags"], n1["decks"]), (["left", "heart", "failure"], []))
n2 = S._card_noise(_NoiseCard("<div class=x>{{Deck}}</div>{{Front}}"))
check("card noise: {{Deck}}: the deck's path", (n2["tags"], n2["decks"]), ([], ["Biology::Cells"]))
n3 = S._card_noise(_NoTemplateCard(""))
check("card noise: template unknown: tags and decks both", (n3["tags"], n3["decks"]), (["left", "heart", "failure"], ["Biology::Cells"]))
cz_a = 'The most common cause of right heart failure is <span class="cloze">left heart failure</span>.'
check("cloze note tagged with its answer's words: the answer is on the phone (any template)",
      [P.card_view("x", cz_a, "answer", [], n)["a"] for n in (n0, n1, n3)], [cz_a] * 3)
check("a {{Tags}} template's tags line still goes when it isn't the note's text",
      P.card_view("Q<div>cardio pharm</div>", "", "question", [], dict(n1, tags=["cardio", "pharm"]))["q"], "Q")
# remember, restart, resume
st_, j, _ = signed("POST", "/api/cmd", {"id": "r1", "cmd": "remember"})
check("remember", (st_, j["ok"], list(S._load_remembered())), (200, True, [sid]))
old_sid, old_K = sid, K
S.stop(quiet=True)
time.sleep(0.5)
try:
    socket.create_connection(("127.0.0.1", port), timeout=2).close()
    check("socket closed after stop", "connected", "refused")
except OSError:
    check("socket closed after stop", True, True)
srv = start_server()
port = S._st["port"]
check("old session refused after restart", signed("GET", "/api/state", key=old_K, sid_=old_sid)[0], 401)
c = json.loads(web("GET", "/api/hello")[2])["c"]
r = web("POST", "/api/resume", {"c": c, "sid": old_sid, "proof": P.resume_proof(old_K, c), "device": dev})
check("resume", r[0], 200)
sid = json.loads(r[2])["sid"]
K = P.session_key(old_K, sid, c)
check("resumed session works", signed("GET", "/api/state")[0], 200)
c = json.loads(web("GET", "/api/hello")[2])["c"]
check("resume with a bad proof", web("POST", "/api/resume", {"c": c, "sid": old_sid, "proof": "0" * 64, "device": dev})[0], 401)
S.forget_all_phones()
c = json.loads(web("GET", "/api/hello")[2])["c"]
check("resume a forgotten phone", web("POST", "/api/resume", {"c": c, "sid": old_sid, "proof": P.resume_proof(old_K, c), "device": dev})[0], 401)
# rate limit on the open endpoints (5 a minute from one address)
S._limits = P.Limits()
codes = [web("GET", "/api/hello")[0] for _ in range(7)]
check("hello rate limited", codes, [200] * 5 + [429] * 2)
S._limits = P.Limits()
# body size and content type over the wire
check("text/plain 415", web("POST", "/api/pair", b"{}", {"Content-Type": "text/plain"})[0], 415)
check("big body 413", web("POST", "/api/pair", b"{" + b" " * 3000 + b"}")[0], 413)
# a wrong proof storm burns the code
S._pair.fresh(force=True)
before = S._pair.code
for i in range(10):
    S._limits = P.Limits()
    c = json.loads(web("GET", "/api/hello")[2])["c"]
    web("POST", "/api/pair", {"c": c, "proof": "0" * 64, "device": dev})
check("10 wrong proofs: a new code", S._pair.code not in ("", before), True)
# connection cap: 16 held open, the 17th is closed at once
held = []
for _ in range(P.MAX_CONNECTIONS):
    s = socket.create_connection(("127.0.0.1", port), timeout=5)
    s.sendall(b"GET / HTTP/1.1\r\n")   # an unfinished request keeps its thread busy
    held.append(s)
time.sleep(0.4)
extra_sock = socket.create_connection(("127.0.0.1", port), timeout=5)
extra_sock.sendall(b"GET / HTTP/1.1\r\nHost: 127.0.0.1:%d\r\n\r\n" % port)
try:
    data = extra_sock.recv(100)
    check("17th connection closed at once", data, b"")
except (ConnectionResetError, socket.timeout) as e:
    check("17th connection closed at once", type(e).__name__, "ConnectionResetError")
extra_sock.close()
for s in held:
    s.close()
time.sleep(0.4)
check("after the cap clears, requests work", web("GET", "/")[0], 200)
# stopping answers waiting polls with "off"
since = signed("GET", "/api/state")[1]["seq"]
threading.Timer(0.3, lambda: S.stop(quiet=True)).start()
st_, j, _ = signed("GET", f"/api/state?since={since}")
check("stop answers polls with off", (st_, j and j.get("mode")), (200, "off"))
time.sleep(0.4)

# turning it back on right after a stop gets the same port, even with a just-closed connection in
# TIME_WAIT (a Home Screen icon points at that port); a second listener on it is still refused
srv_a = S._Server(("127.0.0.1", 0), S._Handler)
port_a = srv_a.server_address[1]
threading.Thread(target=srv_a.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
c_ = socket.create_connection(("127.0.0.1", port_a), timeout=5)
c_.sendall(b"GET /nothing HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
try:
    while c_.recv(4096):
        pass
except OSError:
    pass
c_.close()
try:
    S._Server(("127.0.0.1", port_a), S._Handler).server_close()
    check("a second listener on the same port is refused", "bound", "refused")
except OSError:
    check("a second listener on the same port is refused", "refused", "refused")
srv_a.shutdown()
srv_a.server_close()
try:
    srv_b = S._Server(("127.0.0.1", port_a), S._Handler)
    check("same port again right after a stop", srv_b.server_address[1], port_a)
    srv_b.server_close()
except OSError as e:
    check("same port again right after a stop", repr(e), port_a)

# ====================================================================== static checks
for name in ("phone_proto.py", "phone_net.py", "phone_server.py", "phone_dialog.py", "qr.py"):
    src = open(os.path.join(ROOT, name), encoding="utf-8").read()
    check(f"{name}: future annotations", "from __future__ import annotations" in src, True)
    check(f"{name}: no MCP imports", re.search(r"import .*mcp|from \.mcp|mcp_", src), None)
    check(f"{name}: never 0.0.0.0", re.search(r"[\"']0\.0\.0\.0[\"']|INADDR_ANY", src), None)
    check(f"{name}: no em or en dashes", ("\u2014" in src, "\u2013" in src), (False, False))
    check(f"{name}: no match statement", any(line.lstrip().startswith("match ") for line in src.splitlines()), False)
for name in ("web/phone/index.html", "web/phone/phone.js", "web/phone/phone.css", "web/phonedlg.js", "web/phonedlg.css", "web/phonepill.js",
             "tests/harness_phone.py"):
    src = open(os.path.join(ROOT, name), encoding="utf-8").read()
    check(f"{name}: no em or en dashes", ("\u2014" in src, "\u2013" in src), (False, False))
srv_src = open(os.path.join(ROOT, "phone_server.py"), encoding="utf-8").read()
check("server binds the chosen address only", re.findall(r"_Server\(\((.*?),", srv_src), ['pick["ip"]'])
check("server never IPv6", ("AF_INET6" in srv_src, "::" in re.sub(r"'::1'|\"::1\"", "", srv_src)), (False, False))
check("phone_proto stdlib only", sorted(set(re.findall(r"^(?:from|import) (\w+)", open(os.path.join(ROOT, "phone_proto.py")).read(), re.M))),
      ["__future__", "hashlib", "hmac", "html", "ipaddress", "json", "re", "secrets", "threading", "time"])
check("server: never sets SO_REUSEPORT", "socket.SO_REUSEPORT" in srv_src, False)
# aqt.qt doesn't re-export QtNetwork (QNetworkInterface, QNetworkInformation): import them from PyQt6
for name in ("phone_net.py", "phone_server.py"):
    src = open(os.path.join(ROOT, name), encoding="utf-8").read()
    check(f"{name}: QtNetwork classes not from aqt.qt", re.search(r"from aqt\.qt import [^\n]*QNetwork|from aqt\.qt import [^\n]*QAbstractSocket", src), None)
dlg_js = open(os.path.join(ROOT, "web/phonedlg.js"), encoding="utf-8").read()
check("phonedlg.js waits for Anki's bridge before ready", re.search(r'typeof pycmd === "function"\) send\("ready"\)', dlg_js) is not None, True)
page = open(os.path.join(ROOT, "web/phone/phone.js"), encoding="utf-8").read()
check("phone.js never uses innerHTML", "innerHTML" in page, False)
check("phonedlg.js: Show the card checked only from the setting", re.findall(r'id="pd-card"\'\s*\+\s*\(([^)]*)\)', dlg_js), ['v.show_card ? " checked" : ""'])

# ---------------------------------------------------------------------- the phone page: the header, Swipe or Buttons
html_ = open(os.path.join(ROOT, "web/phone/index.html"), encoding="utf-8").read()
css_ = open(os.path.join(ROOT, "web/phone/phone.css"), encoding="utf-8").read()
head_ = html_.split('<header class="top" id="top">')[1].split("</header>")[0]
check("header: the deck's name, the dot, the connection and the count only", re.findall(r'id="([\w-]+)"', head_),
      ["deck-btn", "deck-name", "dot", "conn", "prog", "gear"])
check("no parent path anywhere on the page", ("deck-path" in html_, "deck-path" in page, ".path" in css_), (False, False, False))
check("header name: one line with an ellipsis", re.search(r"\.deckname \{[^}]*white-space: nowrap; overflow: hidden; text-overflow: ellipsis;", css_) is not None, True)
check("header: the name comes from deckHeader (the leaf)", re.search(r'\$\("deck-name"\)\.textContent = hd\.name', page) is not None, True)
check("header: the spoken label is the name too", re.search(r'setAttribute\("aria-label", \[headLabel', page) is not None and "parents" not in page.split("function deckHeader")[1].split("}")[0], True)
check("search results show the folder, not the path (whereFor)", ("whereFor(items.map(" in page, 'path.slice(0, r.d).join' in page), (True, False))
check("toast: a long deck name can't run off screen", re.search(r"#toast-text \{[^}]*text-overflow: ellipsis", css_) is not None, True)
check("settings: Answer with, Swipe first and checked", re.findall(r'data-answer="(\w+)" aria-checked="(\w+)"', html_), [("swipe", "true"), ("buttons", "false")])
check("settings: the old switch is gone", ("o-swipe" in html_, "opts.swipe" in page), (False, False))
check("swipe mode: the four buttons are off screen (screen readers keep them)",
      re.search(r"body\.ans-swipe #v-answer:not\(:focus-within\) \{[^}]*clip: rect\(0 0 0 0\)", css_) is not None, True)
check("swipe mode: the controls make room for the card", re.search(r'body\.ans-swipe\[data-mode="review"\] \.controls \{\s*height: auto;', css_) is not None, True)
check("buttons mode: the card never moves (canSwipe needs Swipe)", re.search(r'function canSwipe\(\) \{ return opts\.answer === "swipe" &&', page) is not None, True)
check("buttons mode: the drag only runs when canSwipe", re.search(r"if \(!canSwipe\(\)\) return;\s*drag\(", page) is not None, True)
check("swipe mode: the hand option folds away", re.search(r'fold\.classList\.toggle\("shut", swipe\)', page) is not None, True)
check("stored options go through migrateOpts", re.search(r'var opts = migrateOpts\(store\("lumen\.o"\)\);', page) is not None, True)
check("swipe mode: a table in the card follows the card's touch rule", (re.search(r"body\.swipeable \.card \.face table \{ touch-action: none; \}", css_) is not None,
      re.search(r"body\.swipeable \.card\.scrolls \.face table \{ touch-action: pan-y; \}", css_) is not None), (True, True))
check("swipe mode: from a scrolling card's end, only a card that was resting there, never on a flick",
      (re.search(r"if \(\(dy > 0 && rest\.top\) \|\| \(dy < 0 && rest\.end\)\)", page) is not None,
       re.search(r"\(!edge && Math\.abs\(proj\) >= th", page) is not None, "if (edge) return EDGE.line;" in page), (True, True, True))
check("very large text (and a phone on its side): the swipe map goes two by two",
      re.search(r"\.xl \.swipemap, \.sz-land \.swipemap \{ display: grid;", css_) is not None, True)
check("very large text: the row layout on every screen, Swipe too", 'hand = xl ? "both" : opts.answer === "swipe" ? "swipe" : opts.hand' in page, True)
check("the guide: the card makes room above it", ("coachLift(v)" in page, "var(--lift, 0px)" in css_), (True, True))
check("the Home Screen tip waits for the guide", re.search(r'if \(!\$\("coach"\)\.hidden\) \{ tipLater = true; return; \}', page) is not None, True)
check("reduce motion: the mode change is instant", re.search(r"if \(reduced\(\) \|\| \$\(\"s-remote\"\)\.hidden", page) is not None, True)
# ---------------------------------------------------------------------- the keyboard, the tour, the whole card
vp_ = re.search(r'<meta name="viewport" content="([^"]+)"', html_).group(1)
check("viewport: the keyboard overlays the page (the same model everywhere), zoom still allowed",
      ("interactive-widget=resizes-visual" in vp_, "maximum-scale" in vp_, "user-scalable" in vp_), (True, False, False))
check("keyboard: sheets ride on it", re.search(r"\.sheet \{\s*position: fixed; z-index: 8; left: 0; right: 0; bottom: var\(--kb, 0px\);", css_) is not None, True)
check("keyboard: sheets fit the visible height", ("max-height: calc(var(--vv-h, 100%)" in css_, "#decks { height: calc(var(--vv-h, 100%)" in css_), (True, True))
check("keyboard: the remote behind keeps its height", re.search(r"html\.kb #s-remote \{ bottom: auto; height: var\(--app-h", css_) is not None, True)
check("keyboard: the code panel stays in the visible area", re.search(r"html\.kb \.center \{ position: fixed;[^}]*top: var\(--vv-top", css_) is not None, True)
check("keyboard: layouts by the screen without the keyboard (no height media queries for the remote)",
      re.findall(r"@media \([^)]*(?:max|min)-height[^{]*\{", css_.split("/* ---------------------------------------------------------------- the tour")[0]), [])
check("keyboard: no vh units for the remote's parts", re.findall(r"[0-9.]+d?vh\)?;", css_.split("/* ---------------------------------------------------------------- the tour")[0].split("body {")[1].replace("100vh; min-height: 100dvh", "")), [])
check("keyboard: phone.js reads the visual viewport", ('visualViewport' in page, 'vv.addEventListener("resize", viewport)' in page), (True, True))
check("fields: Enter keys say what they do", (re.search(r'id="code-in"[^>]*enterkeyhint="go"', html_.replace("\n", " ")) is not None,
      re.search(r'id="decks-search"[^>]*enterkeyhint="search"', html_) is not None), (True, True))
check("tour: in the page, five kinds of page", re.findall(r'class="tpage" data-k="(\w+)"', html_), ["tap", "swipe", "buttons", "undo", "top", "home"])
check("tour: skippable, and again from Settings", ('id="tour-skip"' in html_, 'id="tour-again"' in html_, '"lumen.tour"' in page), (True, True, True))
check("tour: its pictures hold still with Reduce motion", re.search(r"@media \(prefers-reduced-motion: reduce\) \{[^@]*\.tpage\.on \* \{ animation: none !important; \}", css_) is not None, True)
check("tour: then Remember this phone? (the first connection only)", ("setTimeout(welcome, 600)" in page, "if (tour.first)" in page), (True, True))
check("whole card: the faces scale with --fit (em, not rem)", (".face { font-size: 1.1875em;" in css_, "font-size: calc(1rem * var(--fit, 1))" in css_), (True, True))
check("whole card: text never under 74%", "var FIT_MIN = 0.74;" in page, True)
check("whole card: every picture of the card is fetched (no scroll-in loading)", "IntersectionObserver" in page, False)
check("whole card: pictures sized before they land", ('"--ar"' in page, "aspect-ratio: var(--ar)" in css_), (True, True))
check("whole card: a picture never shrinks under 74% of its size on an upright phone (a tall one scrolls instead)",
      ("function picFloors()" in page, "Math.round(full * FIT_MIN)" in page and "var PIC_REF = 320;" in page, "max(var(--pic-max, 100000px), var(--pf, 0px))" in css_), (True, True, True))
check("whole card: the first try is the card as it is (no picture cap)", re.search(r"if \(sq > 0\) \{[^}]*--pic-max[^}]*\} else \{ body\.style\.removeProperty", page) is not None, True)
check("whole card: a landed picture takes its real shape (EXIF turned, or no size)", re.search(r"function landed\(box\) \{[^}]*naturalWidth[^}]*\}", page.replace("\n", " ")) is not None, True)
check("tour: an iPhone Home Screen icon doesn't replay it", ("tourSkips({ tour:" in page, "IOS, standalone())" in page), (True, True))
check("the Home Screen tip never shows on the Home Screen", 'if (store("lumen.tip") || standalone()) return;' in page, True)
dlgjs = open(os.path.join(ROOT, "web/phonedlg.js"), encoding="utf-8").read()
dlgpy = open(os.path.join(ROOT, "phone_dialog.py"), encoding="utf-8").read()
check("window: steps aside smoothly and comes back from where it is", ("leave: function (on)" in dlgjs, "def stay(self)" in dlgpy,
      "_win.stay()" in dlgpy, "setStartValue(float(self.windowOpacity()))" in dlgpy), (True, True, True, True))

# the keyboard up: a sheet goes solid (Chromium stops blurring a raised sheet); a phone on its side gives the list the room
check("keyboard: a sheet is solid while you type", re.search(r"html\.kb \.sheet \{[^}]*background: var\(--surface\); -webkit-backdrop-filter: none; backdrop-filter: none;", css_) is not None, True)
check("keyboard, phone on its side: the search beside Done, no title, grip or legend", (
      re.search(r"html\.kb\.sz-land #decks \{ display: grid;", css_) is not None, "html.kb.sz-land #decks .sheet-head { display: contents; }" in css_,
      "html.kb.sz-land #decks .sheet-grip, html.kb.sz-land #decks-title, html.kb.sz-land #decks .dlegend { display: none; }" in css_), (True, True, True))
land_ = css_.split("@media (orientation: landscape) and (max-height: 460px) {")[1].split("}\n}")[0]
check("tour, phone on its side: the swipe pad drawn compact and scaled into its 5rem box",
      (".tart { height: 5rem; }" in land_, ".tpad { gap: .125rem .5rem; font-size: .8125rem; transform: scale(.7); }" in land_,
       ".tpad .c-box { width: 3rem; height: 3.5rem; }" in land_, ".tphone { transform: scale(.54); }" in land_), (True, True, True, True))

# ---------------------------------------------------------------------- the Phone remote window takes the height of what it shows
check("phonedlg.js: fit measures the page's own block (the document never gets shorter than the window)",
      ("send(\"fit\", want > 0 ? want : root.offsetHeight)" in dlgjs, "documentElement.scrollHeight" in dlgjs), (True, False))
check("phonedlg.js: More makes room first, then fits again once folded", ("fit(root.offsetHeight + inner.scrollHeight - inner.offsetHeight);" in dlgjs,
      "setTimeout(fit, 300);" in dlgjs), (True, True))
check("window: clear until it has its height, then fades in (never stays clear)", ("self.setWindowOpacity(0.0)" in dlgpy, "self._fade(1.0, 160)" in dlgpy,
      "QTimer.singleShot(700, lambda: _reveal_late(w))" in dlgpy, "if self._shown or self._closed or self._leaving:" in dlgpy), (True, True, True, True))
for n_ in ("QDesktopServices", "QDialog", "QEasingCurve", "Qt", "QUrl", "QVariantAnimation", "QVBoxLayout"):
    setattr(qt_, n_, type(n_, (), {}))
wv_ = types.ModuleType("aqt.webview")
wv_.AnkiWebView = type("AnkiWebView", (), {})
sys.modules["aqt.webview"] = wv_
D = load("lumen.phone_dialog_real", os.path.join(ROOT, "phone_dialog.py"), "lumen")
check("window height: the first time's short note, no empty half under it", D.fit_height(359, 1000), 361)
check("window height: the QR screen, all of it", D.fit_height(782.4, 1000), 785)
check("window height: never past the screen (it scrolls)", D.fit_height(1400, 900), 820)
check("window height: never a sliver", D.fit_height(40, 1000), D.MIN_H)
check("window height: no screen known", D.fit_height(2000, 0), 900)

node_bin = shutil.which("node")   # ("node" is a deck helper by now)
if node_bin:
    r = subprocess.run([node_bin, os.path.join(ROOT, "tests", "js", "phone_ui.test.mjs")], capture_output=True, text=True, timeout=300)
    try:
        ui_ = json.loads((r.stdout.strip().splitlines() or ["{}"])[-1])
    except ValueError:
        ui_ = {"fails": ["no JSON: " + (r.stdout + r.stderr)[-600:]]}
    check("phone.js rules: migration, header, Swipe or Buttons (node)", (r.returncode, ui_.get("ok"), ui_.get("fails")), (0, True, []))
    if str(ui_.get("layout", "")).startswith("skipped"):
        print("note: the phone page in Chromium skipped (" + str(ui_["layout"]) + ")")
    else:
        check("the phone page in Chromium: tour pictures and the keyboard checks ran", isinstance(ui_.get("layout"), int) and ui_["layout"] >= 40, True)
else:
    print("note: node not installed, phone.js rules skipped")
check("phone.js never uses crypto.subtle", re.search(r"crypto\.subtle\.", page), None)

shutil.rmtree(STATE_DIR, ignore_errors=True)
print(f"{count - fails}/{count} checks passed" + (f", {fails} FAIL" if fails else ""))
sys.exit(1 if fails else 0)
