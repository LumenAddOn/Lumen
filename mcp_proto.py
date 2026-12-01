"""MCP's JSON-RPC, for Connect AI apps: the checks on every HTTP request, version negotiation, and turning
one message into its reply. Pure (standard library only, no Anki), so it is tested on its own.

Two eras of the protocol are spoken:
- the handshake era (2024-11-05 to 2025-11-25): initialize, then tools/list and tools/call;
- 2026-07-28, which is stateless: every request carries its version in params._meta, and server/discover
  replaces initialize.
Replies are always plain JSON (never a stream), there are no sessions, and the server never needs
initialize first, so an AI app calling it with curl can send any request at any time.

What a tool does is not here: `ctx["call"](name, args, ctx)` runs it (mcp_server.py in Anki, a fake in
the tests) and returns (ok, value).
"""

from __future__ import annotations

import base64
import hmac
import html
import json
import re
import threading
import time

from . import mcp_tools

HANDSHAKE_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")   # newest first
MODERN_VERSIONS = ("2026-07-28",)
KNOWN_VERSIONS = HANDSHAKE_VERSIONS + MODERN_VERSIONS
LATEST_HANDSHAKE = HANDSHAKE_VERSIONS[0]
NO_HEADER_VERSION = "2025-03-26"   # what a request without MCP-Protocol-Version is taken to speak
META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_SERVER = "io.modelcontextprotocol/serverInfo"
MAX_BODY = 1_048_576
MAX_TEXT = 100_000

PARSE, INVALID, NO_METHOD, BAD_PARAMS, INTERNAL = -32700, -32600, -32601, -32602, -32603
HEADER_MISMATCH, UNSUPPORTED = -32020, -32022

INTERNAL_TEXT = "Something went wrong in Lumen. Try again."
BAD_KEY = ("Lumen didn't recognise this key (it may be old: a new one may have been made). Ask the user for Lumen's app "
           "key from Profile > Connect AI apps: Copy there gives the whole message again.")
NO_KEY = ("Lumen needs its app key in the header Authorization: Bearer <key>. Ask the user for Lumen's app key from "
          "Profile > Connect AI apps: Copy there gives the whole message.")
BUSY = "Lumen is busy. Try again in a moment."
SLOW_DOWN = "Too many requests. Slow down a little."
CHANGES_OFF = ("Changes are off. Ask the user to turn on \"Let apps make changes\" in Anki: Lumen's Profile, "
               "Connect AI apps.")


# ====================================================================== small helpers
def error(mid, code: int, message: str, data=None) -> dict:
    e = {"code": code, "message": message}
    if data is not None:
        e["data"] = data
    return {"jsonrpc": "2.0", "id": mid, "error": e}


def result(mid, value: dict) -> dict:
    return {"jsonrpc": "2.0", "id": mid, "result": value}


def _lower(headers) -> dict:
    """Header names in lower case (HTTP header names are case-insensitive)."""
    try:
        items = headers.items()
    except AttributeError:
        items = []
    return {str(k).lower(): str(v) for k, v in items}


def _unb64(v: str) -> str:
    """The Base64 sentinel form of an Mcp-Name header (=?base64?...?=), decoded."""
    if v.startswith("=?base64?") and v.endswith("?="):
        try:
            return base64.b64decode(v[9:-2], validate=True).decode("utf-8")
        except Exception:  # noqa: BLE001
            return "\x00(undecodable)"
    return v


# ====================================================================== client names
# clientInfo.name from the most recent initialize by an app that doesn't name itself on every request (HTTP setups
# share one key), and every such app seen since the server started. When two different ones have connected, a
# request without a name can't be told apart, so it is "An AI app": never another app's name (and never that
# app's "allow until Anki closes").
_last = {"client": "", "seen": set()}
_LABELS = (("claude-code", "Claude Code"), ("claude code", "Claude Code"), ("claude-ai", "Claude"), ("claude", "Claude"),
           ("cursor", "Cursor"), ("visual studio code", "VS Code"), ("vscode", "VS Code"), ("windsurf", "Windsurf"))


def clean_client(name) -> str:
    """A client name as sent in a header: printable characters only, at most 40."""
    s = "".join(ch for ch in str(name or "") if ch.isprintable())
    return s.strip()[:40]


def client_label(name) -> str:
    """The name Lumen shows for an app ("Claude", "Cursor", ...): undo steps, tooltips, the approval sheet."""
    raw = clean_client(name)
    if not raw:
        if len(_last["seen"]) > 1:
            return "An AI app"
        raw = _last["client"]
    low = raw.lower()
    if low in ("claude-code", "claude code"):
        return "Claude Code"
    for key, label in _LABELS:
        if key in low and not (key == "claude" and "code" in low):
            return label
    nice = re.sub(r"[^A-Za-z0-9 ._-]", "", raw).strip()[:24]
    return nice or "An AI app"


def remember_client(name) -> None:
    n = clean_client(name)
    if n:
        _last["client"] = n
        _last["seen"].add(client_label(n))


def forget_clients() -> None:
    """The server (re)started: no app has connected yet."""
    _last["client"] = ""
    _last["seen"] = set()


# ====================================================================== rate limit
class Bucket:
    """Token bucket: `burst` requests at once, refilled at `rate` per second. Generous enough for an app that
    lists everything as it connects and then runs several tools at once (in real Anki, 20 at 5 per second
    turned away a quick but ordinary run of reads); the key is what keeps others out."""

    def __init__(self, burst: int = 40, rate: float = 10.0, clock=time.monotonic) -> None:
        self.burst, self.rate, self.clock = burst, rate, clock
        self.tokens = float(burst)
        self.at = clock()
        self._lock = threading.Lock()

    def take(self) -> bool:
        with self._lock:
            now = self.clock()
            self.tokens = min(float(self.burst), self.tokens + (now - self.at) * self.rate)
            self.at = now
            if self.tokens >= 1:
                self.tokens -= 1
                return True
            return False


# ====================================================================== HTTP checks
_SINGLE = ("host", "origin", "authorization", "content-length", "content-type", "transfer-encoding", "mcp-protocol-version")


def _repeated(headers) -> bool:
    """A header that must appear at most once appears twice (the dict view would keep only the last one)."""
    get_all = getattr(headers, "get_all", None)
    if not callable(get_all):
        return False
    try:
        return any(len(get_all(n) or []) > 1 for n in _SINGLE)
    except Exception:  # noqa: BLE001
        return True


def check_request(method: str, path: str, headers, length, port: int, keys: dict, bucket: Bucket | None = None):
    """The checks every request passes before its body is read, in a fixed order.
    keys: {"app": app key}. Returns (0, None, {}, kind) when the request may go on (kind names the key that
    matched), else (status, body or None, extra headers, "")."""
    h = _lower(headers)
    if _repeated(headers):   # two Hosts, Origins, keys or lengths: never guess which one counts
        return 400, {"error": "Bad request."}, {}, ""
    origin = h.get("origin")
    if origin is not None:
        o = origin.strip().lower()
        if o == "null" or o.startswith("http:") or o.startswith("https:") or o == "":
            return 403, {"error": "Web pages can't use Lumen."}, {}, ""
    host = h.get("host", "").strip().lower()
    if host not in (f"127.0.0.1:{port}", f"localhost:{port}"):
        return 403, {"error": "Lumen only answers on this computer's own address."}, {}, ""
    if path.split("?", 1)[0] != "/mcp":
        return 404, {"error": "Not found."}, {}, ""
    if method != "POST":
        return 405, {"error": "Only POST is used here."}, {"Allow": "POST"}, ""
    auth = h.get("authorization", "")
    token = auth[7:].strip() if auth[:7].lower() == "bearer " else ""
    kind = ""
    if token:
        given = token.encode("utf-8", "replace")
        for k, v in keys.items():
            if v and hmac.compare_digest(given, str(v).encode("utf-8")):
                kind = k
    if not kind:
        return 401, {"error": BAD_KEY if token else NO_KEY}, {"WWW-Authenticate": 'Bearer realm="lumen"'}, ""
    if bucket is not None and not bucket.take():
        return 429, {"error": SLOW_DOWN}, {"Retry-After": "1"}, ""
    try:
        n = int(length) if length is not None and str(length).strip() != "" else -1
    except (TypeError, ValueError):
        n = -1
    if n < 0 or "transfer-encoding" in h:   # the body is read by Content-Length only (no chunked bodies)
        return 411, {"error": "Content-Length is required."}, {}, ""
    if n > MAX_BODY:
        return 413, {"error": "That request is too large."}, {}, ""
    if not h.get("content-type", "").strip().lower().startswith("application/json"):
        return 415, {"error": "Send JSON (Content-Type: application/json)."}, {}, ""
    v = h.get("mcp-protocol-version")
    if v is not None and v.strip() not in KNOWN_VERSIONS:
        modern = v.strip() > MODERN_VERSIONS[0][:4]   # a year newer than the handshake era
        code = UNSUPPORTED if modern else INVALID
        return 400, error(None, code, "Unsupported protocol version",
                          {"supported": list(KNOWN_VERSIONS), "requested": v.strip()}), {}, ""
    return 0, None, {}, kind


# ====================================================================== JSON schema (the small part tools use)
class Bad(Exception):
    pass


def _check(schema: dict, value, where: str):
    t = schema.get("type")
    if t == "object":
        if not isinstance(value, dict):
            raise Bad(f"{where or 'arguments'} must be an object")
        props = schema.get("properties", {})
        out = {}
        for k, v in value.items():
            if k in props and v is not None:   # unknown keys are dropped (models add stray ones); null = left out
                out[k] = _check(props[k], v, k if not where else f"{where}.{k}")
        for k, sub in props.items():
            if k not in out and "default" in sub:
                out[k] = sub["default"]
        for k in schema.get("required", []):
            if k not in out:
                raise Bad(f"{k if not where else where + '.' + k} is required")
        return out
    if t == "integer":
        if isinstance(value, bool):
            raise Bad(f"{where} must be a whole number")
        if isinstance(value, str) and re.fullmatch(r"\s*-?\d{1,15}\s*", value):
            value = int(value)
        if isinstance(value, float) and value.is_integer():
            value = int(value)
        if not isinstance(value, int):
            raise Bad(f"{where} must be a whole number")
        if "minimum" in schema and value < schema["minimum"]:
            raise Bad(f"{where} must be {schema['minimum']} or more")
        if "maximum" in schema and value > schema["maximum"]:
            raise Bad(f"{where} must be {schema['maximum']} or less")
        return value
    if t == "boolean":
        if isinstance(value, str) and value.lower() in ("true", "false"):
            value = value.lower() == "true"
        if not isinstance(value, bool):
            raise Bad(f"{where} must be true or false")
        return value
    if t == "string":
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            value = str(value)
        if not isinstance(value, str):
            raise Bad(f"{where} must be text")
        if "enum" in schema and value not in schema["enum"]:
            raise Bad(f"{where} must be one of: {', '.join(schema['enum'])}")
        if len(value.strip()) < schema.get("minLength", 0):
            raise Bad(f"{where} can't be empty")
        if len(value) > schema.get("maxLength", 10 ** 9):
            raise Bad(f"{where} must be {schema['maxLength']:,} characters or fewer")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            raise Bad(f"{where} isn't in the right form")
        return value
    if t == "array":
        if isinstance(value, str) and schema.get("items", {}).get("type") == "string":
            value = [x for x in re.split(r"[\s,;]+", value) if x]   # "957, 1043" for a list of IDs
        if not isinstance(value, list):
            raise Bad(f"{where} must be a list")
        if len(value) < schema.get("minItems", 0):
            raise Bad(f"{where} needs at least {schema['minItems']} item{'s' if schema['minItems'] != 1 else ''}")
        if len(value) > schema.get("maxItems", 10 ** 9):
            raise Bad(f"{where} can have at most {schema['maxItems']} items")
        return [_check(schema.get("items", {}), v, f"{where}[{i}]") for i, v in enumerate(value)]
    return value


def validate(name: str, args) -> dict:
    """The arguments, checked and cleaned against the tool's schema (defaults filled in). Raises Bad."""
    return _check(mcp_tools.BY_NAME[name]["inputSchema"], {} if args is None else args, "")


# ====================================================================== card text from apps
_ACTIVE_TAG = re.compile(r"<\s*/?\s*(script|iframe|frame|frameset|object|embed|applet|base|meta|link|form)\b", re.I)
_TAG = re.compile(r"<[A-Za-z][^>]*>?")
_HANDLER = re.compile(r"[\s/\"']on[a-z]+\s*=", re.I)
_SCHEME = re.compile(r"(javascript|vbscript):|data:text/html", re.I)


def active_html(text: str) -> bool:
    """Card text that would run something in Anki's card view (a script, a frame, an onclick, a javascript: link).
    Cards may hold HTML, but nothing an app writes should run code where the user studies. Text that only
    shows these words (&lt;script&gt;, "learn javascript: closures") is fine."""
    text = str(text or "")
    if _ACTIVE_TAG.search(text):
        return True
    for tag in _TAG.findall(text):
        t = html.unescape(tag)
        if _HANDLER.search(t) or _SCHEME.search(re.sub(r"[\x00-\x20]", "", t)):
            return True
    return False


# ====================================================================== tool results
def tool_result(ok: bool, value) -> dict:
    """A tools/call result: the text the model reads, plus the same thing as structured data."""
    if isinstance(value, dict):
        text = json.dumps(value, ensure_ascii=False)
    else:
        text = str(value)
    if len(text) > MAX_TEXT:
        text = text[:MAX_TEXT] + "… (cut short)"
    out = {"content": [{"type": "text", "text": text}], "isError": not ok}
    if isinstance(value, dict) and len(json.dumps(value, ensure_ascii=False)) <= MAX_TEXT:
        out["structuredContent"] = value
    return out


def call_tool(params: dict, ctx: dict) -> dict:
    """tools/call: (result) or raises _RpcError."""
    name = params.get("name")
    if not isinstance(name, str) or name not in mcp_tools.BY_NAME:
        raise _RpcError(BAD_PARAMS, f"Unknown tool: {name}")
    args = params.get("arguments")
    if args is not None and not isinstance(args, dict):
        raise _RpcError(BAD_PARAMS, "arguments must be an object")
    try:
        clean = validate(name, args)
    except Bad as e:
        return tool_result(False, f"Bad input: {e}.")
    if mcp_tools.kind(name) == "change":
        allowed = ctx.get("changes")
        if callable(allowed):
            allowed = allowed()
        if not allowed:
            return tool_result(False, CHANGES_OFF)
    call = ctx.get("call")
    if call is None:
        return tool_result(False, "Lumen can't run tools right now.")
    ok, value = call(name, clean, ctx)
    return tool_result(ok, value)


class _RpcError(Exception):
    def __init__(self, code: int, message: str, data=None) -> None:
        super().__init__(message)
        self.code, self.message, self.data = code, message, data


# ====================================================================== one message
def _modern_version(msg: dict, ctx: dict):
    """The 2026-07-28-style version this request asks for, or None for the handshake era."""
    params = msg.get("params")
    meta = params.get("_meta") if isinstance(params, dict) else None
    if isinstance(meta, dict) and META_VERSION in meta:
        return str(meta.get(META_VERSION))
    hv = ctx.get("version")
    if hv in MODERN_VERSIONS:
        return hv
    return None


def discover() -> dict:
    return {"resultType": "complete", "supportedVersions": list(MODERN_VERSIONS), "capabilities": {"tools": {}},
            "_meta": {META_SERVER: dict(mcp_tools.SERVER_INFO)}, "instructions": mcp_tools.INSTRUCTIONS,
            "ttlMs": 60000, "cacheScope": "private"}


def initialize_result(params: dict, list_changed: bool = False) -> dict:
    want = params.get("protocolVersion")
    return {"protocolVersion": want if want in HANDSHAKE_VERSIONS else LATEST_HANDSHAKE,
            "capabilities": {"tools": {"listChanged": list_changed}},
            "serverInfo": dict(mcp_tools.SERVER_INFO), "instructions": mcp_tools.INSTRUCTIONS}


def handle(msg, ctx: dict):
    """One JSON-RPC message -> its reply (a dict), or None for a notification or a client's response.
    ctx: {"version": header version or None, "client": Lumen-Client header, "kind": "app",
          "call": fn(name, args, ctx) -> (ok, value), "changes": bool or fn() -> bool}.
    Sets ctx["status"] when the 2026-07-28 rules give this reply its own HTTP status."""
    if not isinstance(msg, dict):
        return error(None, INVALID, "Invalid request")
    mid = msg.get("id")
    method = msg.get("method")
    if "method" not in msg:
        return None   # a client's response (or junk without a method): nothing to say back
    has_id = "id" in msg
    if msg.get("jsonrpc") != "2.0" or not isinstance(method, str) or (has_id and (mid is None or isinstance(mid, (bool, dict, list)))):
        return error(mid if isinstance(mid, (str, int)) and not isinstance(mid, bool) else None, INVALID, "Invalid request")
    if not has_id:
        return None   # notifications/initialized, notifications/cancelled, ...
    params = msg.get("params")
    if params is None:
        params = {}
    if not isinstance(params, dict):
        return error(mid, BAD_PARAMS, "params must be an object")
    modern = _modern_version(msg, ctx) if method != "initialize" else None
    try:
        if modern is not None:
            if modern not in MODERN_VERSIONS:
                ctx["status"] = 400
                return error(mid, UNSUPPORTED, "Unsupported protocol version",
                             {"supported": list(MODERN_VERSIONS), "requested": modern})
            if method == "server/discover":
                return result(mid, discover())
            if method == "tools/list":
                if params.get("cursor") is not None:
                    raise _RpcError(BAD_PARAMS, "Invalid cursor")
                return result(mid, {"tools": mcp_tools.listing(), "resultType": "complete", "ttlMs": 60000, "cacheScope": "private"})
            if method == "tools/call":
                r = call_tool(params, ctx)
                r["resultType"] = "complete"
                return result(mid, r)
            ctx["status"] = 404
            return error(mid, NO_METHOD, "Method not found")
        if method == "initialize":
            ci = params.get("clientInfo")
            if isinstance(ci, dict) and not ctx.get("client"):   # (an app that names itself on every request needs no memory)
                remember_client(ci.get("name"))
            return result(mid, initialize_result(params))
        if method == "ping":
            return result(mid, {})
        if method == "tools/list":
            if params.get("cursor") is not None:
                raise _RpcError(BAD_PARAMS, "Invalid cursor")
            return result(mid, {"tools": mcp_tools.listing()})
        if method == "tools/call":
            return result(mid, call_tool(params, ctx))
        return error(mid, NO_METHOD, "Method not found")
    except _RpcError as e:
        return error(mid, e.code, e.message, e.data)
    except Exception:  # noqa: BLE001
        log = ctx.get("log")
        if callable(log):
            log()
        return error(mid, INTERNAL, INTERNAL_TEXT)


# ====================================================================== one HTTP body
def dispatch(body: bytes, headers, ctx: dict):
    """A request body that passed check_request -> (HTTP status, reply object or None)."""
    h = _lower(headers)
    hv = h.get("mcp-protocol-version")
    version = hv.strip() if hv else NO_HEADER_VERSION
    ctx.setdefault("version", version)
    try:
        msg = json.loads(body.decode("utf-8"))
    except Exception:  # noqa: BLE001
        return 400, error(None, PARSE, "Parse error")
    if isinstance(msg, list):
        if version not in ("2025-03-26", "2024-11-05") or not msg:
            return 400, error(None, INVALID, "Batches aren't supported in this protocol version")
        out = []
        for m in msg[:50]:
            r = handle(m, dict(ctx))
            if r is not None:
                out.append(r)
        return (200, out) if out else (202, None)
    modern = isinstance(msg, dict) and (_modern_version(msg, ctx) is not None) and msg.get("method") != "initialize"
    if modern and isinstance(msg, dict) and "id" in msg:
        meta = (msg.get("params") or {}).get("_meta") if isinstance(msg.get("params"), dict) else None
        bv = meta.get(META_VERSION) if isinstance(meta, dict) else None
        method = msg.get("method")
        why = ""
        if hv is None:
            why = "MCP-Protocol-Version header is missing"
        elif bv is not None and str(bv) != version:
            why = f"MCP-Protocol-Version header value '{version}' does not match body value '{bv}'"
        elif h.get("mcp-method") != method:
            why = f"Mcp-Method header value '{h.get('mcp-method')}' does not match body value '{method}'"
        elif method == "tools/call":
            name = (msg.get("params") or {}).get("name") if isinstance(msg.get("params"), dict) else None
            got = h.get("mcp-name")
            if got is None or _unb64(got) != name:
                why = f"Mcp-Name header value '{got}' does not match body value '{name}'"
        if why and version in MODERN_VERSIONS:
            return 400, error(msg.get("id"), HEADER_MISMATCH, "Header mismatch: " + why)
    reply = handle(msg, ctx)
    if reply is None:
        return 202, None
    return ctx.get("status", 200), reply
