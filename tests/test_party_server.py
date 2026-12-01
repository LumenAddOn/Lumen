"""Party mode's server on a real socket (127.0.0.1), with a fake Anki: python3 -I tests/test_party_server.py

Checks the request rules, joining, tokens, rate limits, long polls, answers, pictures, leaving and
shutting down, end to end over HTTP, like tests/test_phone_remote.py does for the Phone remote.
"""
import ast
import http.client
import importlib.util
import json
import os
import shutil
import socket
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
        print(f"FAIL {name}: got {str(got)[:300]!r}, want {str(want)[:300]!r}")


class Hook(list):
    pass


class Taskman:
    def run_on_main(self, fn):
        threading.Thread(target=fn, daemon=True).start()


CONF = {"party": {}}
aqt = types.ModuleType("aqt")
aqt.mw = types.SimpleNamespace(taskman=Taskman(), col=object())
aqt.gui_hooks = types.SimpleNamespace(profile_will_close=Hook(), webview_did_receive_js_message=Hook())
sys.modules["aqt"] = aqt
pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg
sys.modules["lumen.stats"] = types.ModuleType("lumen.stats")
util = types.ModuleType("lumen.util")
util.WEB, util.strip = "/_addons/lumen/web", (lambda t, n=600: t)
util.conf = lambda: json.loads(json.dumps(CONF))
util.set_conf = lambda **k: CONF.update(k)
sys.modules["lumen.util"] = util


def load(name):
    spec = importlib.util.spec_from_file_location("lumen." + name, os.path.join(ROOT, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "lumen"
    sys.modules["lumen." + name] = mod
    spec.loader.exec_module(mod)
    return mod


P = load("phone_proto")
load("celebrate")
E = load("party_engine")
PP = load("party_proto")

# phone_server.read_media itself (the real function, without phone_server's other imports)
src = open(os.path.join(ROOT, "phone_server.py"), encoding="utf-8").read()
fns = [n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name in ("read_media", "_media_path")]
ps = types.ModuleType("lumen.phone_server")
ps.os, ps.P = os, P
exec(compile(ast.Module(body=fns, type_ignores=[]), "phone_server.py", "exec"), ps.__dict__)
sys.modules["lumen.phone_server"] = ps

S = load("party_server")
S._stop_timers = lambda: None
S._start_timers = lambda: None

# the page files (web/party is the UI's; a stand-in here so the server test doesn't depend on it)
WEB = tempfile.mkdtemp(prefix="lumen-party-web-")
os.makedirs(os.path.join(WEB, "party"))
os.makedirs(os.path.join(WEB, "phone"))
for name, body in (("index.html", '<!doctype html><script src="/party.js"></script>'), ("party.js", "1"), ("party.css", ":root{}"),
                   ("arcade.js", "2")):
    with open(os.path.join(WEB, "party", name), "w") as f:
        f.write(body)
shutil.copy(os.path.join(ROOT, "web", "phone", "icon-180.png"), os.path.join(WEB, "phone", "icon-180.png"))
S.WEB_DIR = WEB
MEDIA = tempfile.mkdtemp(prefix="lumen-party-media-")
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
for name, data in (("heart.png", PNG), ("answer.png", PNG), ("bark.mp3", b"ID3" + b"\x00" * 40), ("fake.png", b"not a png")):
    with open(os.path.join(MEDIA, name), "wb") as f:
        f.write(data)


def questions():
    a = E.Question(cid=11, nid=101, notetype="Cloze", kind="type", html='The <img data-i="0" alt=""> <span class="blank" data-w="8"></span>',
                   hint="", q_pics=1, media=["heart.png", "answer.png", "bark.mp3", "fake.png"], full="F1",
                   answer="kidney", target="kidney", keys=[])
    b = E.Question(cid=12, nid=102, notetype="Cloze", kind="pick", html="Q2", hint="", q_pics=0, media=[], full="F2",
                   answer="Paris", target="Paris", keys=[], choices=["Rome", "Paris", "Oslo", "Bern"], right=1)
    return [a, b]


def fresh(approve=False):
    """A party on 127.0.0.1 with the real server class, as open_party() would set it up."""
    srv = S._Server(("127.0.0.1", 0), S._Handler)
    S._load_files()
    S._game = E.Game(seed=4, approve=approve)
    S._room = PP.Room()
    S._limits = PP.Limits()
    S._cache.update(qid=None, items={}, bytes=0)
    S._st.update(server=srv, closing=None, ip="127.0.0.1", port=srv.server_address[1], media_dir=MEDIA, polls=0)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    return srv


def web(method, path, body=None, headers=None, host=None, raw=None, timeout=10, src=None):
    port = S._st["port"] or PORT_KEEP[0]
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout, source_address=(src, 0) if src else None)
    h = {"Host": host or f"127.0.0.1:{port}"}
    h.update(headers or {})
    data = raw
    if body is not None:
        data = json.dumps(body).encode()
        h.setdefault("Content-Type", "application/json")
    conn.request(method, path, body=data, headers=h)
    r = conn.getresponse()
    out = r.read()
    res = (r.status, dict((k.lower(), v) for k, v in r.getheaders()), out)
    conn.close()
    return res


def js(r):
    try:
        return json.loads(r[2])
    except ValueError:
        return None


def tok(t):
    return {PP.TOKEN_HEADER: t}


def join(name, device, code=None, key=None, src=None):
    body = {"name": name, "device": device}
    if key:
        body["key"] = key
    else:
        body["code"] = code if code is not None else S._room.code
    return web("POST", "/api/join", body, src=src)


PORT_KEEP = [0]
srv = fresh()
port = S._st["port"]
PORT_KEEP[0] = port

# ---------------------------------------------------------------- static files and headers
st_, hd, raw = web("GET", "/")
check("page", (st_, hd.get("content-type"), b"/party.js" in raw), (200, "text/html; charset=utf-8", True))
check("CSP", hd.get("content-security-policy"), P.CSP)
check("security headers", (hd.get("x-content-type-options"), hd.get("referrer-policy"), hd.get("x-frame-options")),
      ("nosniff", "no-referrer", "DENY"))
check("server header", hd.get("server"), "Lumen")
check("no CORS headers", [k for k in hd if k.startswith("access-control")], [])
check("icon from the phone folder", (web("GET", "/icon-180.png")[0], web("GET", "/icon-180.png")[1].get("content-type")), (200, "image/png"))
check("party.css", web("GET", "/party.css")[0], 200)
check("phone remote's page isn't here", web("GET", "/phone.js")[0], 404)
check("wrong Host 403", web("GET", "/", host=f"evil.example:{port}")[0], 403)
check("foreign Origin 403", web("GET", "/api/hello", headers={"Origin": "http://evil.example"})[0], 403)
check("null Origin 403", web("GET", "/api/hello", headers={"Origin": "null"})[0], 403)
st_, hd, _ = web("GET", "/mcp")
check("/mcp 404 empty", (st_, hd.get("content-length")), (404, "0"))
check("unknown path 404", web("GET", "/api/secret")[0], 404)
check("bad query 404", web("GET", "/api/state?since=abc")[0], 404)
check("POST without JSON 415", web("POST", "/api/join", raw=b"{}", headers={"Content-Type": "text/plain"})[0], 415)
conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
conn.putrequest("POST", "/api/join", skip_host=True, skip_accept_encoding=True)
conn.putheader("Host", f"127.0.0.1:{port}")
conn.putheader("Content-Type", "application/json")
conn.endheaders()
check("POST without length 411", conn.getresponse().status, 411)
conn.close()
check("too big 413", web("POST", "/api/join", raw=b"x" * 1100, headers={"Content-Type": "application/json"})[0], 413)
check("Transfer-Encoding 400", web("POST", "/api/join", raw=b"{}", headers={"Content-Type": "application/json",
                                                                           "Transfer-Encoding": "chunked"})[0], 400)
r = web("GET", "/api/hello")
check("hello", (r[0], r[1].get("cache-control"), js(r)), (200, "no-store", {"party": S._game.party, "phase": "lobby", "full": False}))

# ---------------------------------------------------------------- joining
r = join("Ann", "a" * 32, key=S._room.key)
check("join with the QR key", (r[0], js(r)["name"], len(js(r)["token"]) >= 40, js(r)["party"]), (200, "Ann", True, S._game.party))
TA = js(r)["token"]
r = join("Ben", "b" * 32, code=S._room.code[:3] + " " + S._room.code[3:])
check("join with the code (spaces fine)", r[0], 200)
TB = js(r)["token"]
check("wrong code 401", join("Cat", "c" * 32, code="999999" if S._room.code != "999999" else "111111")[0], 401)
check("no name errors without the right code", join("", "c" * 32, code="x1")[0], 400)
check("no name errors with a wrong code", join("", "c" * 32, code="000001" if S._room.code != "000001" else "000002")[0], 401)
r = join("ann", "c" * 32)
check("duplicate name 409", (r[0], js(r)), (409, {"why": "name_taken", "msg": "Someone already has that name"}))
r = join("H0st", "c" * 32)
check("bad name 422", (r[0], js(r)["why"], js(r)["msg"]), (422, "name_bad", "Pick another name"))
r = join("Cat", "c" * 32)
TC = js(r)["token"]
check("third joins", r[0], 200)
check("bad device 400", join("Dee", "xyz")[0], 400)
S._limits = PP.Limits()
old_code, old_key = S._room.code, S._room.key
for _ in range(19):
    S._limits = PP.Limits()
    web("POST", "/api/join", {"name": "Zed", "device": "d" * 32, "code": "123123" if old_code != "123123" else "321321"})
check("19 wrong codes: same code", S._room.code, old_code)
S._limits = PP.Limits()
join("Zed", "d" * 32, code="123123" if old_code != "123123" else "321321")
check("20 wrong codes in a row: a new code and key", (S._room.code != old_code or S._room.key != old_key, S._room.wrong), (True, 0))
check("the old key no longer works", join("Zed", "d" * 32, key=old_key)[0], 401)
check("players already in aren't affected", web("GET", "/api/state", headers=tok(TA))[0], 200)
S._limits = PP.Limits()
codes = [join(f"Q{i}", "e" * 32, code="000000" if S._room.code != "000000" else "111111")[0] for i in range(11)]
check("per-address join limit 429", (codes.count(401), codes[-1]), (10, 429))
S._limits = PP.Limits()
S._room.wrong = 0

# ---------------------------------------------------------------- tokens
for method, path in (("GET", "/api/state"), ("POST", "/api/answer"), ("GET", "/api/media?q=1&i=0"), ("POST", "/api/leave")):
    body = {} if method == "POST" else None
    check(f"{path} needs a token", web(method, path, body)[0], 401)
    check(f"{path} wrong token", web(method, path, body, headers=tok("x" * 43))[0], 401)
r = web("GET", "/api/state", headers=tok(TA))
v = js(r)
check("state", (r[0], v["phase"], v["players"], v["me"]["name"], "seq" in v), (200, "lobby", 3, "Ann", True))
check("state never shows tokens", TB in r[2].decode(), False)

# ---------------------------------------------------------------- long polls
res = {}


def poll(key, token, since, out=res):
    t0 = time.monotonic()
    r = web("GET", f"/api/state?since={since}", headers=tok(token), timeout=30)
    out[key] = (time.monotonic() - t0, r[0], js(r))


seq_a = v["seq"]
ths = [threading.Thread(target=poll, args=(k, TA, seq_a)) for k in ("p1", "p2")]
for t in ths:
    t.start()
time.sleep(0.3)
r = web("GET", f"/api/state?since={seq_a}", headers=tok(TA))
check("third open poll 429", r[0], 429)
# Ben's own change (someone else's): Ann's polls stay asleep
with S._game.lock:
    S._game._bump_one(S._game.player_for_token(TB))
time.sleep(0.3)
check("another player's change doesn't wake", ("p1" in res, "p2" in res), (False, False))
t0 = time.monotonic()
S._game.start(questions(), "normal", frozenset())
for t in ths:
    t.join(5)
check("a phase change wakes polls within 100 ms", (res["p1"][1], res["p1"][2]["phase"], max(res["p1"][0], res["p2"][0]) - 0.6 < 0.1),
      (200, "ready", True))
check("started: room locked 423", (join("Late", "f" * 32)[0], js(join("Late", "f" * 32))), (423, {"why": "started"}))
check("hello says playing", js(web("GET", "/api/hello"))["phase"], "playing")

# ---------------------------------------------------------------- answers and pictures
g = S._game
q1 = g.current().qid
check("answer before it opens 409", (web("POST", "/api/answer", {"q": q1, "text": "kidney"}, headers=tok(TA))[0],
                                     js(web("POST", "/api/answer", {"q": q1, "text": "kidney"}, headers=tok(TA)))), (409, {"why": "closed"}))
check("picture during Get ready", web("GET", f"/api/media?q={q1}&i=0", headers=tok(TA))[0], 200)
with g.lock:   # open now (as if 3 s passed)
    now = time.monotonic()
    g.ready_at, g.open_at = now - 3.0, now - 0.01
    g.close_at = g.open_at + g.limit()
g.tick(time.monotonic())
check("open", g.phase, "open")
r = web("GET", f"/api/media?q={q1}&i=0", headers=tok(TA))
check("picture by index", (r[0], r[1].get("content-type"), r[2] == PNG), (200, "image/png", True))
check("the answer's picture not before the reveal", web("GET", f"/api/media?q={q1}&i=1", headers=tok(TA))[0], 404)
check("another question's pictures 404", web("GET", f"/api/media?q={q1 + 1}&i=0", headers=tok(TA))[0], 404)
check("picture index out of range", web("GET", f"/api/media?q={q1}&i=9", headers=tok(TA))[0], 404)
S._limits = PP.Limits()
check("bad answer body 400", web("POST", "/api/answer", {"q": q1, "text": 5}, headers=tok(TA))[0], 400)
check("not json 400", web("POST", "/api/answer", raw=b"nope", headers=dict(tok(TA), **{"Content-Type": "application/json"}))[0], 400)
S._limits = PP.Limits()
seq_b = js(web("GET", "/api/state", headers=tok(TB)))["seq"]
res2 = {}
tb = threading.Thread(target=poll, args=("b", TB, seq_b, res2))
tb.start()
time.sleep(0.2)
r = web("POST", "/api/answer", {"q": q1, "text": "Kidny"}, headers=tok(TA))
check("answer accepted", (r[0], js(r)), (200, {"ok": True}))
r = web("POST", "/api/answer", {"q": q1, "text": "liver"}, headers=tok(TA))
check("answer once", (r[0], js(r)), (409, {"why": "already"}))
time.sleep(0.3)
check("an answer doesn't wake other phones", "b" in res2, False)
v = js(web("GET", "/api/state", headers=tok(TA)))
check("own answer in the view", v["mine"], {"sent": True, "text": "Kidny"})
S._limits = PP.Limits()
codes = [web("POST", "/api/answer", {"q": q1, "text": "x"}, headers=tok(TC))[0] for _ in range(5)]
check("answers 3 a second", (codes[0], codes.count(429) >= 1), (200, True))
r = web("POST", "/api/answer", {"q": q1, "text": "kidney"}, headers=tok(TB))
check("Ben answers", r[0], 200)
tb.join(5)
check("Ben's poll woke for his own answer", res2.get("b", (0, 0, {}))[2].get("mine"), {"sent": True, "text": "kidney"})
# close and reveal
with g.lock:
    g.close_at = time.monotonic() - 0.1
g.tick(time.monotonic())
check("closed", g.phase, "closed")
S._limits = PP.Limits()
r = web("POST", "/api/answer", {"q": q1, "text": "kidney"}, headers=tok(TC))
check("already answered 409", (r[0], js(r)), (409, {"why": "already"}))
g.tick(time.monotonic() + 1)
check("reveal", g.phase, "reveal")
r = web("POST", "/api/answer", {"q": q1, "text": "kidney"}, headers=tok(TC))
check("closed 409", (r[0], js(r)), (409, {"why": "closed"}))
r = web("GET", f"/api/media?q={q1}&i=1", headers=tok(TA))
check("answer picture at the reveal", r[0], 200)
check("audio is never served", web("GET", f"/api/media?q={q1}&i=2", headers=tok(TA))[0], 404)
check("a renamed file isn't served", web("GET", f"/api/media?q={q1}&i=3", headers=tok(TA))[0], 404)
v = js(web("GET", "/api/state", headers=tok(TA)))
check("reveal result", (v["phase"], v["result"]["verdict"], v["result"]["answer"]), ("reveal", "right", "kidney"))
S._limits = PP.Limits()
codes = [web("GET", f"/api/media?q={q1}&i=0", headers=tok(TB))[0] for _ in range(26)]
check("pictures 24 a minute", (codes.count(200), codes[-1]), (24, 429))
check("picture cache stays small", S._cache["bytes"] <= PP.MEDIA_CACHE_MAX, True)

# ---------------------------------------------------------------- removal and leaving
pc = g.player_for_token(TC)
g.remove(pc)
v = js(web("GET", "/api/state", headers=tok(TC)))
check("removed phone sees it", v["phase"], "removed")
check("removed can't answer 403", web("POST", "/api/answer", {"q": q1, "text": "x"}, headers=tok(TC))[0], 403)
check("removed can't fetch pictures", web("GET", f"/api/media?q={q1}&i=0", headers=tok(TC))[0], 404)
g.next(time.monotonic())
g.next(time.monotonic())
S._game.end()
srv.shutdown()
srv.server_close()

# a fresh party: removed device, full room, leave, approval
srv = fresh()
r = join("Ann", "a" * 32)
TA = js(r)["token"]
r = join("Dee", "d" * 32, src="127.0.0.3")
pd = js(r)["pid"]
S._game.remove(pd)
r = join("Dee", "d" * 32, src="127.0.0.3")
check("removed device 403", (r[0], js(r)), (403, {"why": "removed"}))
r = join("Troll", "9" * 32, src="127.0.0.3")
check("a private tab (new device) from the removed address 403", (r[0], js(r)), (403, {"why": "removed"}))
r = join("dee", "8" * 32, src="127.0.0.4")
check("the removed name stays taken", (r[0], js(r)["why"]), (409, "name_taken"))
S._game.set_approve(True)
r = join("Dee", "7" * 32, src="127.0.0.3")
check("with Approve on, the removed address may ask (the host decides)", (r[0], js(r)["why"] if r[0] >= 400 else "pending"),
      (409, "name_taken"))
r = join("Deb", "7" * 32, src="127.0.0.3")
check("with Approve on, a new name from that address waits for the host", (r[0], js(r).get("pending")), (202, True))
S._game.set_approve(False)
S._game.deny(js(r)["pid"])
n0 = len(S._game.players)
check("leave", (web("POST", "/api/leave", {}, headers=tok(TA))[0], len(S._game.players)), (200, n0 - 1))
check("token gone after leaving the lobby", web("GET", "/api/state", headers=tok(TA))[0], 401)
S._limits = PP.Limits()
for i in range(E.MAX_PLAYERS - 1):
    S._game.join(f"P{i}", f"{i:032x}")
r = join("Last", "e" * 32)
check("30th joins", r[0], 200)
r = join("Over", "f" * 32)
check("full 503", (r[0], js(r)), (503, {"why": "full"}))
check("hello says full", js(web("GET", "/api/hello"))["full"], True)
S._game.end()
srv.shutdown()
srv.server_close()

srv = fresh(approve=True)
r = join("Ann", "a" * 32)
check("approval: 202 pending", (r[0], js(r)["pending"]), (202, True))
TA = js(r)["token"]
check("pending view", js(web("GET", "/api/state", headers=tok(TA)))["phase"], "pending")
res3 = {}
seq = js(web("GET", "/api/state", headers=tok(TA)))["seq"]
t = threading.Thread(target=poll, args=("a", TA, seq, res3))
t.start()
time.sleep(0.2)
S._game.approve_player(S._game.player_for_token(TA))
t.join(5)
check("let in wakes the phone", res3["a"][2]["phase"], "lobby")

# ---------------------------------------------------------------- shutdown
seq = js(web("GET", "/api/state", headers=tok(TA)))["seq"]
res4 = {}
t = threading.Thread(target=poll, args=("a", TA, seq, res4))
t.start()
time.sleep(0.3)
t0 = time.monotonic()
check("stop", S._stop_server(end=True), True)
t.join(5)
check("open polls get ended", (res4["a"][1], res4["a"][2]["phase"]), (200, "ended"))
PORT_KEEP[0] = srv.server_address[1]
r = web("GET", "/api/state", headers=tok(TA))
check("a poll right after the end still hears it", (r[0], (js(r) or {}).get("phase")), (200, "ended"))
check("nothing else while closing", web("POST", "/api/answer", {"q": 1, "text": "x"}, headers=tok(TA))[0], 503)
time.sleep(PP.DRAIN + 0.5)
try:
    socket.create_connection(("127.0.0.1", srv.server_address[1]), timeout=1).close()
    closed = False
except OSError:
    closed = True
check("port closed", closed, True)
check("state cleared", (S._st["server"], S._st["closing"], S._st["port"]), (None, None, 0))
check("names and answers forgotten after the end", S._game, None)

# ---------------------------------------------------------------- one device can't take every connection
srv = fresh()
PORT_KEEP[0] = S._st["port"]
hogs = []
for _ in range(PP.PER_ADDRESS + 6):
    s_ = socket.socket()
    s_.bind(("127.0.0.2", 0))
    s_.connect(("127.0.0.1", S._st["port"]))
    hogs.append(s_)
time.sleep(0.4)
held = 0
for s_ in hogs:
    s_.settimeout(0.05)
    try:
        held += s_.recv(1) != b""
    except socket.timeout:
        held += 1
    except OSError:
        pass
check("one address holds at most PER_ADDRESS connections", (held, srv.per_ip.get("127.0.0.2")), (PP.PER_ADDRESS, PP.PER_ADDRESS))
check("other phones still get in", web("GET", "/api/hello")[0], 200)
for s_ in hogs:
    s_.close()
time.sleep(0.3)
check("connections counted back", (srv.per_ip, srv.slots._value), ({}, PP.MAX_CONNECTIONS))
S._game.end()
srv.shutdown()
srv.server_close()

# ---------------------------------------------------------------- the races and contests over HTTP
srv = fresh()
PORT_KEEP[0] = S._st["port"]
check("arcade.js is served", (web("GET", "/arcade.js")[0], web("GET", "/arcade.js")[1].get("content-type")),
      (200, "text/javascript; charset=utf-8"))
TA, TB, TC = (js(join(nm, d * 32))["token"] for nm, d in (("Ann", "a"), ("Ben", "b"), ("Cat", "c")))
g = S._game
typed = E.Question(cid=31, nid=301, kind="type", html="Q", answer="<100 g/ml", target="<100 g/ml", full="F", q_pics=0, media=[], keys=[])
cz = E.Question(cid=32, nid=302, kind="clozle", html="Q", answer="kidney", target="kidney", word="KIDNEY", full="F", q_pics=0, media=[], keys=[])
arc = E.Question(kind="arcade", game="glide", seed=5, html="", full="", answer="", target="", q_pics=0, media=[], keys=[])
are = E.Question(kind="arena", seed=5, html="", full="", answer="", target="", q_pics=0, media=[], keys=[])
g.start([typed, cz, arc, are], "normal", frozenset({"kidney", "knifed"}))


def open_now():
    with g.lock:
        now = time.monotonic()
        g.ready_at, g.open_at = now - 3.0, now - 0.01
        g.close_at = g.open_at + g.limit()
    g.tick(time.monotonic())


def reveal_now():
    with g.lock:
        g.close_at = time.monotonic() - 1.0
    g.tick(time.monotonic())
    g.tick(time.monotonic() + 1)


open_now()
q = g.current().qid
S._limits = PP.Limits()
check("contest before the reveal 409", (web("POST", "/api/contest", {"q": q}, headers=tok(TB))[0],
                                        js(web("POST", "/api/contest", {"q": q}, headers=tok(TB)))), (409, {"why": "closed"}))
for t, a in ((TA, "<100"), (TB, "100"), (TC, "less than 100")):
    web("POST", "/api/answer", {"q": q, "text": a}, headers=tok(t))
reveal_now()
check("the checker took <100 and less than 100", [g.view_for(g.player_for_token(t))["result"]["verdict"] for t in (TA, TB, TC)],
      ["right", "wrong", "right"])
S._limits = PP.Limits()
check("contest needs a token", web("POST", "/api/contest", {"q": q})[0], 401)
check("contest bad body", web("POST", "/api/contest", {"q": "x"}, headers=tok(TB))[0], 400)
r = web("POST", "/api/contest", {"q": q}, headers=tok(TB))
check("contest opens", (r[0], js(r)["ok"]), (200, True))
cid = js(r)["id"]
check("one contest per question 409", js(web("POST", "/api/contest", {"q": q}, headers=tok(TB))), {"why": "used"})
S._limits = PP.Limits()
check("the contester can't vote 403", web("POST", "/api/vote", {"c": cid, "yes": True}, headers=tok(TB))[0], 403)
check("vote bad body", web("POST", "/api/vote", {"c": cid, "yes": "yes"}, headers=tok(TA))[0], 400)
v = js(web("GET", "/api/state", headers=tok(TA)))
check("others see the vote", (v["contests"][0]["text"], v["contests"][0]["canVote"]), ("100", True))
check("vote", web("POST", "/api/vote", {"c": cid, "yes": True}, headers=tok(TA))[0], 200)
check("vote twice 409", js(web("POST", "/api/vote", {"c": cid, "yes": False}, headers=tok(TA))), {"why": "already"})
S._limits = PP.Limits()
web("POST", "/api/vote", {"c": cid, "yes": True}, headers=tok(TC))
check("approved over HTTP", js(web("GET", "/api/state", headers=tok(TB)))["result"]["verdict"], "right")
g.next(time.monotonic())
open_now()
q = g.current().qid
r = web("POST", "/api/answer", {"q": q, "guess": "KNIFED"}, headers=tok(TA))
check("a Clozle guess gets its colours", (r[0], js(r)["marks"], js(r)["left"]), (200, "gyyngy", 5))
check("not a word 409", js(web("POST", "/api/answer", {"q": q, "guess": "QQQQQQ"}, headers=tok(TA))), {"why": "word"})
check("the word never reaches a phone", "KIDNEY" in web("GET", "/api/state", headers=tok(TB))[2].decode(), False)
reveal_now()
g.next(time.monotonic())
open_now()
q = g.current().qid
S._limits = PP.Limits()
check("arcade: a believable score", web("POST", "/api/answer", {"q": q, "score": 10, "runs": 1}, headers=tok(TA))[0], 200)
r = web("POST", "/api/answer", {"q": q, "score": 99999, "runs": 1}, headers=tok(TB))
check("arcade: an impossible score 400", (r[0], js(r)), (400, {"why": "bad", "score": 0}))
reveal_now()
g.next(time.monotonic())
open_now()
q = g.current().qid
S._limits = PP.Limits()
codes = [web("POST", "/api/answer", {"q": q, "dir": d}, headers=tok(TA))[0] for d in "urdlurdlurdl"]
check("arena turns: quick, but limited", (codes[:10].count(200), codes.count(429) >= 1), (10, True))
check("arena: bad turn 400", web("POST", "/api/answer", {"q": q, "dir": "x"}, headers=tok(TB))[0], 400)
S._game.end()
srv.shutdown()
srv.server_close()

# ---------------------------------------------------------------- source guards
src = open(os.path.join(ROOT, "party_server.py"), encoding="utf-8").read()
check("no 0.0.0.0", '"0.0.0.0"' in src or "''" in src.split("_Server((")[1][:20], False)
check("no logging of tokens", any(x in src for x in ("_log(token", "_log(key", "_log(code", "print(token")), False)
check("custom header, not cookies", ("Set-Cookie" in src, PP.TOKEN_HEADER), (False, "X-Lumen-Party"))

shutil.rmtree(WEB, ignore_errors=True)
shutil.rmtree(MEDIA, ignore_errors=True)
print(f"{count - fails}/{count} passed" + (f", {fails} FAILED" if fails else ""))
sys.exit(1 if fails else 0)
