"""Connect AI apps without Anki: the protocol, the HTTP checks, the tool schemas, the message people give their
AI app, and an "agent" that only has that message calling a fake Lumen with curl. python3 -I test_mcp.py"""
import os as _os
ROOT = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import types
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# the pure modules, loaded as part of a stub "lumen" package (its __init__.py, which needs Anki, never runs)
pkg = types.ModuleType("lumen")
pkg.__path__ = [ROOT]
sys.modules["lumen"] = pkg
proto = importlib.import_module("lumen.mcp_proto")
tools = importlib.import_module("lumen.mcp_tools")
setup = importlib.import_module("lumen.mcp_setup")

fails = 0
count = 0


def check(name, got, want):
    global fails, count
    count += 1
    if got != want:
        fails += 1
        print(f"FAIL {name}: got {got!r}, want {want!r}")


def ok(name, cond):
    check(name, bool(cond), True)


check("pure: no Anki imported", [m for m in sys.modules if m == "aqt" or m.startswith(("aqt.", "anki"))], [])

# ====================================================================== protocol
calls = []


def backend(name, args, ctx):
    calls.append((name, args))
    if args.get("query") == "slow":
        time.sleep(1.0)
    return True, {"tool": name, "args": args}


def ctx(**kw):
    c = {"call": backend, "changes": False, "client": "", "kind": "app"}
    c.update(kw)
    return c


def req(method, params=None, mid=1):
    m = {"jsonrpc": "2.0", "id": mid, "method": method}
    if params is not None:
        m["params"] = params
    return m


for v in proto.HANDSHAKE_VERSIONS:
    r = proto.handle(req("initialize", {"protocolVersion": v, "capabilities": {}, "clientInfo": {"name": "claude-ai"}}), ctx())
    check(f"initialize echoes {v}", r["result"]["protocolVersion"], v)
r = proto.handle(req("initialize", {"protocolVersion": "1999-01-01", "clientInfo": {"name": "x"}}), ctx())
check("initialize unknown -> latest", r["result"]["protocolVersion"], "2025-11-25")
ok("initialize has tools capability", "tools" in r["result"]["capabilities"])
check("initialize serverInfo", r["result"]["serverInfo"]["name"], "lumen")
ok("initialize instructions", "Anki" in r["result"]["instructions"])
check("initialize needs object params", proto.handle(req("initialize", [1]), ctx())["error"]["code"], -32602)
check("ping", proto.handle(req("ping"), ctx())["result"], {})
check("notification -> no reply", proto.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}, ctx()), None)
check("client response -> no reply", proto.handle({"jsonrpc": "2.0", "id": 5, "result": {}}, ctx()), None)
check("unknown method", proto.handle(req("resources/list"), ctx())["error"]["code"], -32601)
check("no jsonrpc", proto.handle({"id": 1, "method": "ping"}, ctx())["error"]["code"], -32600)
check("id null", proto.handle({"jsonrpc": "2.0", "id": None, "method": "ping"}, ctx())["error"]["code"], -32600)

lst = proto.handle(req("tools/list"), ctx())["result"]["tools"]
check("tools/list order", [t["name"] for t in lst], [t["name"] for t in tools.TOOLS])
check("tools/list count", len(lst), 29)
check("tools/list unique", len({t["name"] for t in lst}), len(lst))
check("tools/list no nextCursor", "nextCursor" in proto.handle(req("tools/list"), ctx())["result"], False)
check("bad cursor", proto.handle(req("tools/list", {"cursor": "abc"}), ctx())["error"]["code"], -32602)
for t in lst:
    ok(f"name ok {t['name']}", re.fullmatch(r"[A-Za-z0-9_.-]{1,128}", t["name"]))
    s = t["inputSchema"]
    ok(f"schema object {t['name']}", s.get("type") == "object" and s.get("additionalProperties") is False)
    ok(f"title/desc {t['name']}", t.get("title") and t.get("description"))
    a = t["annotations"]
    ok(f"annotations {t['name']}", {"readOnlyHint", "idempotentHint", "openWorldHint"} <= set(a))
    ok(f"no em dash {t['name']}", "\u2014" not in json.dumps(t, ensure_ascii=False))
    if not a["readOnlyHint"]:
        ok(f"destructiveHint {t['name']}", "destructiveHint" in a)
ok("no em dash in instructions", "\u2014" not in tools.INSTRUCTIONS)
check("kinds", sorted({t["kind"] for t in tools.TOOLS}), ["change", "read", "ui"])
check("change tools", len(tools.CHANGE), 15)

# tools/call
r = proto.handle(req("tools/call", {"name": "nope"}), ctx())
check("unknown tool", (r["error"]["code"], r["error"]["message"]), (-32602, "Unknown tool: nope"))
check("args not object", proto.handle(req("tools/call", {"name": "find_cards", "arguments": [1]}), ctx())["error"]["code"], -32602)
r = proto.handle(req("tools/call", {"name": "get_cards", "arguments": {"query": "x", "limit": 99}}), ctx())["result"]
check("validation isError", r["isError"], True)
check("validation text", r["content"][0]["text"], "Bad input: limit must be 50 or less.")
r = proto.handle(req("tools/call", {"name": "get_cards", "arguments": {}}), ctx())["result"]
check("missing required", r["content"][0]["text"], "Bad input: query is required.")
calls.clear()
r = proto.handle(req("tools/call", {"name": "get_cards", "arguments": {"query": "tag:x", "limit": "5", "stray": 1}}), ctx())["result"]
check("coerced + defaults + stray dropped", calls[-1], ("get_cards", {"query": "tag:x", "limit": 5, "offset": 0}))
check("result not error", r["isError"], False)
check("structuredContent", r["structuredContent"]["tool"], "get_cards")
check("text is json", json.loads(r["content"][0]["text"])["args"]["limit"], 5)
r = proto.handle(req("tools/call", {"name": "find_by_qid", "arguments": {"ids": "957, 1043"}}), ctx())["result"]
check("ids from a string", calls[-1][1]["ids"], ["957", "1043"])
r = proto.handle(req("tools/call", {"name": "set_due", "arguments": {"query": "x", "days": "soon"}}), ctx(changes=True))["result"]
check("pattern", r["content"][0]["text"], "Bad input: days isn't in the right form.")
calls.clear()
r = proto.handle(req("tools/call", {"name": "add_tags", "arguments": {"query": "x", "tags": "hy"}}), ctx(changes=False))["result"]
check("changes off text", r["content"][0]["text"], proto.CHANGES_OFF)
check("changes off exact", proto.CHANGES_OFF,
      "Changes are off. Ask the user to turn on \"Let apps make changes\" in Anki: Lumen's Profile, Connect AI apps.")
check("changes off: backend not called", calls, [])
r = proto.handle(req("tools/call", {"name": "add_tags", "arguments": {"query": "x", "tags": "hy"}}), ctx(changes=lambda: True))["result"]
check("changes on: runs", (r["isError"], calls[-1][0]), (False, "add_tags"))
r = proto.handle(req("tools/call", {"name": "add_cards", "arguments": {"deck": "D", "cards": [{"front": "a"}]}}), ctx(changes=True))["result"]
check("nested items", calls[-1][1]["cards"], [{"front": "a"}])
big = proto.tool_result(True, {"x": "y" * 200000})
ok("text capped", big["content"][0]["text"].endswith("(cut short)") and len(big["content"][0]["text"]) < 100100)
check("error result", proto.tool_result(False, "No."), {"content": [{"type": "text", "text": "No."}], "isError": True})

# 2026-07-28
MV = {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}
r = proto.handle(req("server/discover", dict(MV)), ctx())["result"]
check("discover shape", (r["resultType"], r["ttlMs"], r["cacheScope"], r["supportedVersions"]), ("complete", 60000, "private", ["2026-07-28"]))
check("discover serverInfo", r["_meta"]["io.modelcontextprotocol/serverInfo"]["name"], "lumen")
c = ctx()
r = proto.handle(req("tools/list", {"_meta": {"io.modelcontextprotocol/protocolVersion": "2099-01-01"}}), c)
check("modern unsupported", (r["error"]["code"], r["error"]["data"]["requested"], c.get("status")), (-32022, "2099-01-01", 400))
ok("modern unsupported lists supported", r["error"]["data"]["supported"] == ["2026-07-28"])
r = proto.handle(req("tools/list", dict(MV)), ctx())["result"]
check("modern tools/list", (r["resultType"], r["ttlMs"], r["cacheScope"], len(r["tools"])), ("complete", 60000, "private", 29))
c = ctx()
r = proto.handle(req("ping", dict(MV)), c)
check("modern ping gone", (r["error"]["code"], c.get("status")), (-32601, 404))
r = proto.handle(req("tools/call", {"name": "find_cards", "arguments": {"query": "a"}, **MV}), ctx())["result"]
check("modern call resultType", r["resultType"], "complete")
r = proto.handle(req("initialize", {"protocolVersion": "2025-06-18", **MV}), ctx())["result"]
check("initialize with _meta is handshake era", r["protocolVersion"], "2025-06-18")

# HTTP dispatch
H = {"Content-Type": "application/json"}
st, rep = proto.dispatch(b"{nope", H, ctx())
check("parse error", (st, rep["error"]["code"]), (400, -32700))
st, rep = proto.dispatch(json.dumps([req("ping", mid=1), {"jsonrpc": "2.0", "method": "notifications/initialized"}, req("ping", mid=2)]).encode(),
                         {**H, "MCP-Protocol-Version": "2025-03-26"}, ctx())
check("batch at 2025-03-26", (st, [x["id"] for x in rep]), (200, [1, 2]))
st, rep = proto.dispatch(json.dumps([req("ping")]).encode(), H, ctx())
check("batch with no header (2025-03-26)", st, 200)
st, rep = proto.dispatch(json.dumps([req("ping")]).encode(), {**H, "MCP-Protocol-Version": "2025-06-18"}, ctx())
check("batch refused at 2025-06-18", (st, rep["error"]["code"]), (400, -32600))
st, rep = proto.dispatch(json.dumps([{"jsonrpc": "2.0", "method": "notifications/x"}]).encode(), {**H, "MCP-Protocol-Version": "2024-11-05"}, ctx())
check("batch of notifications", (st, rep), (202, None))
st, rep = proto.dispatch(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}).encode(), H, ctx())
check("notification 202", (st, rep), (202, None))
MH = {**H, "MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "tools/call", "Mcp-Name": "find_cards"}
body = json.dumps(req("tools/call", {"name": "find_cards", "arguments": {"query": "a"}, **MV})).encode()
st, rep = proto.dispatch(body, MH, ctx())
check("modern headers match", (st, rep["result"]["isError"]), (200, False))
st, rep = proto.dispatch(body, {**MH, "Mcp-Name": "get_cards"}, ctx())
check("Mcp-Name mismatch", (st, rep["error"]["code"]), (400, -32020))
st, rep = proto.dispatch(body, {**MH, "Mcp-Method": "tools/list"}, ctx())
check("Mcp-Method mismatch", (st, rep["error"]["code"]), (400, -32020))
import base64 as _b64
st, rep = proto.dispatch(body, {**MH, "Mcp-Name": "=?base64?" + _b64.b64encode(b"find_cards").decode() + "?="}, ctx())
check("Mcp-Name base64", st, 200)
st, rep = proto.dispatch(json.dumps(req("resources/list", dict(MV))).encode(), {**H, "MCP-Protocol-Version": "2026-07-28", "Mcp-Method": "resources/list"}, ctx())
check("modern unknown method 404", (st, rep["error"]["code"]), (404, -32601))

# HTTP checks
KEYS = {"app": "A" * 43}
GOOD = {"Host": "127.0.0.1:28462", "Authorization": "Bearer " + "A" * 43, "Content-Type": "application/json"}


def chk(method="POST", path="/mcp", length=10, **over):
    h = dict(GOOD)
    for k, v in over.items():
        k = k.replace("_", "-")
        if v is None:
            h.pop(k, None)
        else:
            h[k] = v
    return proto.check_request(method, path, h, length, 28462, KEYS)


check("ok app key", chk()[0::3], (0, "app"))
check("an old second key isn't accepted", chk(Authorization="Bearer " + "B" * 43)[0], 401)
check("origin https", chk(Origin="https://evil.example")[0], 403)
check("origin http", chk(Origin="HTTP://localhost:3000")[0], 403)
check("origin null", chk(Origin="null")[0], 403)
check("origin desktop app", chk(Origin="vscode-file://vscode-app")[0], 0)
check("host evil", chk(Host="evil.example:28462")[0], 403)
check("host localhost", chk(Host="localhost:28462")[0], 0)
check("host LOCALHOST", chk(Host="LOCALHOST:28462")[0], 0)
check("host localhost without the port", chk(Host="localhost")[0], 403)
check("host [::1]", chk(Host="[::1]:28462")[0], 403)
check("host 0.0.0.0", chk(Host="0.0.0.0:28462")[0], 403)
check("host 127.0.0.1.evil", chk(Host="127.0.0.1.evil.example:28462")[0], 403)
check("no Accept header (curl's default */*)", chk(Accept="*/*")[0], 0)
check("host wrong port", chk(Host="127.0.0.1:1")[0], 403)
check("host missing", chk(Host=None)[0], 403)
check("GET", chk(method="GET")[0:3:2], (405, {"Allow": "POST"}))
check("path /", chk(path="/")[0], 404)
check("well-known", chk(path="/.well-known/oauth-authorization-server")[0], 404)
r = chk(Authorization=None)
check("no bearer", (r[0], r[2].get("WWW-Authenticate")), (401, 'Bearer realm="lumen"'))
check("no key: says how to send it and where the user finds it", r[1]["error"], proto.NO_KEY)
ok("no key text", "Authorization: Bearer <key>" in proto.NO_KEY and "Ask the user for Lumen's app key from Profile > Connect AI apps" in proto.NO_KEY)
r = chk(Authorization="Bearer " + "C" * 43)
check("wrong bearer", (r[0], r[1]["error"]), (401, proto.BAD_KEY))
ok("wrong key text", "Ask the user for Lumen's app key from Profile > Connect AI apps" in proto.BAD_KEY)
check("basic auth", chk(Authorization="Basic " + "A" * 43)[0], 401)
check("empty keys never match", proto.check_request("POST", "/mcp", {**GOOD, "Authorization": "Bearer "}, 10, 28462, {"app": ""})[0], 401)
check("too big", chk(length=2_000_000)[0], 413)
check("no length", chk(length=None)[0], 411)
check("text/plain", chk(Content_Type="text/plain")[0], 415)
check("curl -d without a type", chk(Content_Type="application/x-www-form-urlencoded")[1]["error"], "Send JSON (Content-Type: application/json).")
r = chk(MCP_Protocol_Version="1999-01-01")
check("bad version header", (r[0], r[1]["error"]["code"]), (400, -32600))
r = chk(MCP_Protocol_Version="2099-01-01")
check("bad modern version header", (r[0], r[1]["error"]["code"]), (400, -32022))
check("known version header", chk(MCP_Protocol_Version="2026-07-28")[0], 0)
ok("no CORS anywhere", "Access-Control" not in open(os.path.join(ROOT, "mcp_server.py"), encoding="utf-8").read().replace("Never any `Access-Control", ""))

# repeated or chunked headers are refused (a dict view would keep only the last Host/Origin/key)
from email.message import Message as _Msg


def raw_headers(pairs):
    m = _Msg()
    for k, v in pairs:
        m[k] = v
    return m


base_pairs = list(GOOD.items())
check("one of each header: ok", proto.check_request("POST", "/mcp", raw_headers(base_pairs), 10, 28462, KEYS)[0], 0)
for dup in (("Origin", "vscode-file://vscode-app"), ("Host", "127.0.0.1:28462"), ("Authorization", "Bearer " + "A" * 43),
            ("Content-Length", "10"), ("Content-Type", "application/json")):
    pairs = base_pairs + [dup] if dup[0] != "Origin" else [("Origin", "https://evil.example")] + base_pairs + [dup]
    if dup[0] == "Content-Length":
        pairs = base_pairs + [dup, ("Content-Length", "7")]
    check(f"two {dup[0]} headers -> 400", proto.check_request("POST", "/mcp", raw_headers(pairs), 10, 28462, KEYS)[0], 400)
check("Transfer-Encoding with a length -> 411", proto.check_request("POST", "/mcp", raw_headers(base_pairs + [("Transfer-Encoding", "chunked")]), 10, 28462, KEYS)[0], 411)
check("Transfer-Encoding without a length -> 411", proto.check_request("POST", "/mcp", raw_headers(base_pairs + [("Transfer-Encoding", "chunked")]), None, 28462, KEYS)[0], 411)

# card text from apps: nothing that runs in the card view
for t in ("<script>alert(1)</script>", "<SCRIPT src=x>", "a<iframe src=//x>", "<img src=x onerror=alert(1)>", "<img/onerror=alert(1) src=x>",
          '<a href="javascript:alert(1)">x</a>', '<a href="java\tscript:alert(1)">x</a>', '<a href="&#106;avascript:alert(1)">x</a>',
          '<div onclick = "x()">a</div>', "<object data=x>", "<embed src=x>", "<meta http-equiv=refresh content=0;url=x>",
          "<base href=//x>", "<form action=x>", '<svg onload="x()">', '<iframe srcdoc="x">', '<a href="data:text/html,<b>">x</a>'):
    check(f"active html refused: {t[:30]}", proto.active_html(t), True)
for t in ("Beta blockers end in -olol", "<b>bold</b> and <i>it</i><br>next", "&lt;script&gt; is shown as text", "Learn javascript: closures",
          '<a href="https://javascript.info">MDN</a>', '<img src="heart.png">', "x < y and one = 2", "<ul><li>one</li></ul>",
          '<span style="color: red">red</span>', "Onset = 3 days", ""):
    check(f"plain card text allowed: {t[:30]}", proto.active_html(t), False)
srv_src = open(os.path.join(ROOT, "mcp_server.py"), encoding="utf-8").read()
ok("server: tooltips escape app text", "tooltip(html.escape(text" in srv_src)
ok("server: never SO_REUSEPORT", "allow_reuse_port = False" in srv_src)
ok("server: no host-name lookup on bind", "socketserver.TCPServer.server_bind(self)" in srv_src)
ok("server: changes setting checked again after the user answers",
   srv_src.index("if not _changes_on():   # turned off while the app waited") > srv_src.index("return False, SAID_NO"))
ok("server: card text checked for scripts before the preview", "mcp_proto.active_html(t)" in srv_src)
ok("server: stop closes a waiting sheet", 'sheet._finish("timeout")' in srv_src)
ask_src = open(os.path.join(ROOT, "mcp_ask.py"), encoding="utf-8").read()
ok("ask: Allow starts disabled and arms after a moment", "self.yes.setEnabled(False)" in ask_src and "ARM_MS = 600" in ask_src)

# rate limiter
now = [0.0]
b = proto.Bucket(20, 5, clock=lambda: now[0])
check("burst 20", sum(b.take() for _ in range(25)), 20)
now[0] += 1.0
check("refill 5/s", sum(b.take() for _ in range(10)), 5)
st = proto.check_request("POST", "/mcp", GOOD, 10, 28462, KEYS, proto.Bucket(1, 0.001, clock=lambda: 0.0))
check("limiter in checks (1st)", st[0], 0)

# client labels
for raw, want in [("claude-ai", "Claude"), ("Claude", "Claude"), ("claude-code", "Claude Code"), ("Cursor", "Cursor"),
                  ("cursor-vscode", "Cursor"), ("Visual Studio Code", "VS Code"), ("vscode", "VS Code"), ("Windsurf", "Windsurf"),
                  ("my<app>!", "myapp"), ("x" * 50, "x" * 24)]:
    check(f"label {raw[:20]}", proto.client_label(raw), want)
proto.forget_clients()
check("label empty", proto.client_label(""), "An AI app")
proto.remember_client("claude-code")
check("label from last initialize", proto.client_label(""), "Claude Code")
proto.remember_client("claude-code")
check("same app again: still named", proto.client_label(""), "Claude Code")
proto.remember_client("Cursor")
check("two apps without names on each request: never the other app's name", proto.client_label(""), "An AI app")
check("a name on the request still wins", proto.client_label("claude-ai"), "Claude")
proto.forget_clients()
proto.handle(req("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "Cursor"}}), ctx(client="claude-ai"))
check("an app that names itself on each request (Lumen-Client) isn't remembered", (proto._last["client"], proto._last["seen"]), ("", set()))
proto.handle(req("initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "Cursor"}}), ctx())
check("an HTTP app's initialize is remembered", proto.client_label(""), "Cursor")
proto.forget_clients()
check("clean client", proto.clean_client("a\x00b\nc" + "z" * 60), "abc" + "z" * 37)


# ====================================================================== the message people give their AI app
KEY = "Kk_9-" + "k" * 38   # the shape of secrets.token_urlsafe(32): 43 URL-safe characters
for port in (28462, 28471):
    msg = setup.message(port, KEY)
    ok(f"message {port}: has the address", f"Address: http://127.0.0.1:{port}/mcp\n" in msg)
    ok(f"message {port}: has the key", f"Key: {KEY}\n" in msg and f"Authorization: Bearer {KEY}" in msg)
    ok(f"message {port}: under {setup.MESSAGE_MAX} characters ({len(msg)})", len(msg) <= setup.MESSAGE_MAX)
    ok(f"message {port}: no em or en dashes", chr(0x2014) not in msg and chr(0x2013) not in msg)
    ok(f"message {port}: plain ASCII", msg.isascii())
    for need in ("Content-Type: application/json", "Accept: application/json, text/event-stream", '"protocolVersion":"2025-11-25"',
                 "notifications/initialized", "tools/list", "tools/call", "result.content[0].text", "curl -s", "Let apps make changes",
                 "Allow in Anki", "undone", "Ask me before big changes"):
        ok(f"message {port}: says {need}", need in msg)
ok("a key 3 times at most", setup.message(28462, KEY).count(KEY) == 3)
shown = setup.message(28463, setup.KEY_MARK)
check("Profile's copy is the message with a mark for the key", shown.replace(setup.KEY_MARK, KEY), setup.message(28463, KEY))
ok("Profile's copy holds no key", KEY not in shown)
check("url", setup.url(28462), "http://127.0.0.1:28462/mcp")
check("ports", (setup.DEFAULT_PORT, setup.PORTS[0], setup.PORTS[-1], setup.NEVER in setup.PORTS), (28462, 28462, 28471, False))

# ====================================================================== an agent with only the message, against a fake Lumen
# The fake runs the real checks and dispatch with one app key, like mcp_server.py. The "agent" finds the address and the
# key in the message with a regex and runs curl exactly as the message says (urllib if curl isn't installed).
FAKE_KEY = "fakeKEY_" + "x" * 35
calls.clear()


class FakeHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _go(self):
        port = self.server.server_address[1]
        status, body, extra, kind = proto.check_request(self.command, self.path, self.headers, self.headers.get("Content-Length"),
                                                        port, {"app": FAKE_KEY})
        if not status:
            raw = self.rfile.read(int(self.headers["Content-Length"]))
            status, body = proto.dispatch(raw, self.headers, {"call": backend, "changes": True, "kind": kind,
                                                              "client": proto.clean_client(self.headers.get("Lumen-Client"))})
        else:
            self.close_connection = True
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        for k, v in extra.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(data)))
        if body is not None:
            self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET = _go


fake = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
fake.daemon_threads = True
threading.Thread(target=fake.serve_forever, daemon=True).start()
FPORT = fake.server_address[1]
pasted = setup.message(FPORT, FAKE_KEY)
addr = re.search(r"^Address: (http://\S+)$", pasted, re.M).group(1)
key = re.search(r"Authorization: Bearer (\S+)", pasted).group(1)
check("agent: finds the address", addr, f"http://127.0.0.1:{FPORT}/mcp")
check("agent: finds the key", key, FAKE_KEY)
hdrs = re.findall(r"^(Content-Type|Accept|Authorization): (.+)$", pasted, re.M)
check("agent: finds the three headers", [h[0] for h in hdrs], ["Content-Type", "Accept", "Authorization"])
CURL = shutil.which("curl")


def agent(body, url=None, headers=None):
    """POST like the message says: returns (HTTP status, parsed JSON or None)."""
    url = url or addr
    headers = [f"{k}: {v}" for k, v in hdrs] if headers is None else headers
    data = body if isinstance(body, str) else json.dumps(body)
    if CURL:
        cmd = [CURL, "-s", "--noproxy", "*", "-o", "-", "-w", "\n%{http_code}", url]
        for h in headers:
            cmd += ["-H", h]
        r = subprocess.run(cmd + ["-d", data], capture_output=True, text=True, timeout=20)
        out, _, code = r.stdout.rpartition("\n")
        return int(code or 0), json.loads(out) if out.strip() else None
    import urllib.error
    import urllib.request
    rq = urllib.request.Request(url, data=data.encode(), method="POST", headers=dict(h.split(": ", 1) for h in headers))
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(rq, timeout=20) as resp:
            b = resp.read()
            return resp.status, json.loads(b) if b else None
    except urllib.error.HTTPError as e:
        b = e.read()
        return e.code, json.loads(b) if b else None


st, r = agent({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                                                             "clientInfo": {"name": "claude-code", "version": "1"}}})
check("agent: initialize", (st, r["result"]["protocolVersion"], r["result"]["serverInfo"]["name"]), (200, "2025-11-25", "lumen"))
st, r = agent({"jsonrpc": "2.0", "method": "notifications/initialized"})
check("agent: notifications/initialized -> 202", (st, r), (202, None))
ex = re.search(r"-d '(.+)'$", pasted, re.M).group(1)
st, r = agent(ex)
check("agent: the example's tools/list", (st, len(r["result"]["tools"])), (200, 29))
st, r = agent({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "unsuspend_cards", "arguments": {"query": "cid:1"}}})
check("agent: tools/call", (st, r["result"]["isError"], calls[-1]), (200, False, ("unsuspend_cards", {"query": "cid:1"})))
ok("agent: the answer is JSON in result.content[0].text", json.loads(r["result"]["content"][0]["text"])["tool"] == "unsuspend_cards")
check("agent: named after its initialize", proto.client_label(""), "Claude Code")
st, r = agent({"jsonrpc": "2.0", "id": 4, "method": "tools/list"}, url=addr.replace("127.0.0.1", "localhost"))
check("agent: localhost works too", st, 200)
wrong = [h if not h.startswith("Authorization") else "Authorization: Bearer " + "w" * 43 for h in (f"{k}: {v}" for k, v in hdrs)]
st, r = agent({"jsonrpc": "2.0", "id": 5, "method": "tools/list"}, headers=wrong)
check("agent: wrong key -> 401 that says what to do", (st, r), (401, {"error": proto.BAD_KEY}))
st, r = agent({"jsonrpc": "2.0", "id": 6, "method": "tools/list"}, headers=[f"{k}: {v}" for k, v in hdrs if k != "Authorization"])
check("agent: no key -> 401 that says what to do", (st, r), (401, {"error": proto.NO_KEY}))
st, r = agent({"jsonrpc": "2.0", "id": 7, "method": "tools/list"}, headers=[f"{k}: {v}" for k, v in hdrs] + ["Origin: https://evil.example"])
check("agent: a web page's Origin is refused", (st, r), (403, {"error": "Web pages can't use Lumen."}))
st, r = agent({"jsonrpc": "2.0", "id": 8, "method": "tools/list"}, headers=[f"{k}: {v}" for k, v in hdrs if k != "Accept"])
check("agent: works without the Accept header too", st, 200)
if not CURL:
    print("note: curl isn't installed, so the agent used urllib")

# ====================================================================== Claude's desktop app: Lumen's extension
import io  # noqa: E402
import zipfile  # noqa: E402

js = open(os.path.join(ROOT, "web", "mcpb", "index.js"), "rb").read()
icon = open(os.path.join(ROOT, "web", "phone", "icon-512.png"), "rb").read()
ver = setup.ext_version(tools.VERSION)
blob = setup.claude_bundle(ver, tools.listing(), tools.SERVER_INFO, tools.INSTRUCTIONS, proto.HANDSHAKE_VERSIONS, js, icon)
z = zipfile.ZipFile(io.BytesIO(blob))
check("extension files", sorted(z.namelist()), ["icon.png", "manifest.json", "server/index.js", "server/lumen.json"])
check("extension: same input, same file (the release copy is the one Profile opens)",
      blob == setup.claude_bundle(ver, tools.listing(), tools.SERVER_INFO, tools.INSTRUCTIONS, proto.HANDSHAKE_VERSIONS, js, icon), True)
man = json.loads(z.read("manifest.json"))
for k in ("manifest_version", "name", "version", "description", "author", "server"):
    ok(f"manifest has {k}", k in man)
check("manifest: MCPB 0.2, Lumen's id and version", (man["manifest_version"], man["name"], man["version"]), ("0.2", "lumen", ver))
check("manifest: Claude's own Node runs the bridge", man["server"], {"type": "node", "entry_point": "server/index.js",
      "mcp_config": {"command": "node", "args": ["${__dirname}/server/index.js"]}})
check("manifest: no environment (nothing secret, nothing about this computer)", "env" in man["server"]["mcp_config"], False)
check("manifest: every tool listed", [t["name"] for t in man["tools"]], [t["name"] for t in tools.TOOLS])
ok("manifest: tool descriptions are short", all(0 < len(t["description"]) <= 161 for t in man["tools"]))
check("manifest: macOS and Windows (Claude's desktop app)", man["compatibility"]["platforms"], ["darwin", "win32"])
ALLOWED = {"$schema", "dxt_version", "manifest_version", "name", "display_name", "version", "description", "long_description",
           "author", "repository", "homepage", "documentation", "support", "icon", "icons", "screenshots", "server", "tools",
           "tools_generated", "prompts", "prompts_generated", "keywords", "license", "privacy_policies", "compatibility",
           "user_config", "_meta"}
check("manifest: only keys the MCPB schema allows", sorted(set(man) - ALLOWED), [])
saved = json.loads(z.read("server/lumen.json"))
check("lumen.json: what the bridge answers while Anki is closed", (saved["serverInfo"]["name"], len(saved["tools"]), saved["versions"][0]),
      ("lumen", len(tools.TOOLS), proto.HANDSHAKE_VERSIONS[0]))
check("ext_version", [setup.ext_version(v) for v in ("1.1.2", "1.1", "", "1.2.3b")], ["1.1.2", "1.0.0", "1.0.0", "1.0.0"])
# the connection file's place, worked out the same way in web/mcpb/index.js
check("connection: Windows", setup.connection_path("win32", {"APPDATA": "C:\\U\\AppData\\Roaming"}, "C:\\U"),
      os.path.join("C:\\U\\AppData\\Roaming", "Lumen", "connection.json"))
check("connection: macOS", setup.connection_path("darwin", {}, "/Users/u"), "/Users/u/Library/Application Support/Lumen/connection.json")
check("connection: Linux", setup.connection_path("linux", {}, "/home/u"), "/home/u/.config/lumen/connection.json")
check("connection: Linux, XDG", setup.connection_path("linux", {"XDG_CONFIG_HOME": "/x"}, "/home/u"), "/x/lumen/connection.json")
check("connection: tests can move it", setup.connection_path("linux", {"LUMEN_CONNECTION_FILE": "/t/c.json"}, "/home/u"), "/t/c.json")
ok("bridge: the same three places", all(s_ in js.decode() for s_ in ('"Lumen", "connection.json"', '"Application Support"', '"lumen", "connection.json"', "APPDATA", "XDG_CONFIG_HOME")))
ok("bridge: no key, no port in it", all(w not in js.decode() for w in ("LUMEN_KEY", "LUMEN_PORT", "28462")))
cmd = setup.claude_code_command(28462, "K")
check("Claude Code command", cmd, 'claude mcp add --transport http --scope user lumen http://127.0.0.1:28462/mcp --header "Authorization: Bearer K"')
with open(os.path.join(ROOT, "mcp_server.py"), encoding="utf-8") as f:
    srv = f.read()
ok("server: a token for the extension, new each start, in the connection file", '"bridge": _st["bridge"]' in srv and "_write_connection(port, token)" in srv)
ok("server: the connection file goes when it stops", "_remove_connection(_st[\"bridge\"])" in srv)
ok("server: the connection file is owner-only", "0o600" in srv and "0o700" in srv)
with open(os.path.join(ROOT, "web", "profile.js"), encoding="utf-8") as f:
    pj = f.read()
ok("profile: Copy goes through Python (the key isn't in the page until Show)", 'cnCmd("copy:message")' in pj and 'cnCmd("copy:code")' in pj and 'cnCmd("reveal")' in pj)
ok("profile: Add to Claude", 'cnCmd("claude")' in pj and 'id="cn-claude"' in pj and 'os === "linux"' in pj)
ok("profile: status words", "On, listening on this computer" in pj and 't = "Off"' in pj)

# no em dashes in anything Connect AI apps ships
for n in ("mcp_proto.py", "mcp_tools.py", "mcp_setup.py", "mcp_server.py", "mcp_ask.py", "web/mcpb/index.js"):
    with open(os.path.join(ROOT, n), encoding="utf-8") as f:
        ok(f"no em dash in {n}", chr(0x2014) not in f.read())

fake.shutdown()
print(f"{count - fails}/{count} pass")
sys.exit(1 if fails else 0)
