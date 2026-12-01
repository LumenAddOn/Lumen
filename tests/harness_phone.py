"""Check a running Phone remote from any computer on the same network. Prints PASS or FAIL per check.

    python3 -I tests/harness_phone.py http://192.168.1.23:28480 7KQ2-M9XD-4TPA [--answer]

It pairs with the typed code shown in Anki, reads the state, and tries what an attacker on the Wi-Fi
would: a replayed request, a forged Host, a foreign Origin, /mcp. With --answer (and a review open in
Anki) it also shows the answer, answers Good with the right card id, and tries a stale card id.
Standard library only; it has its own copy of nothing from Lumen, so it tests the wire protocol.
"""
import hashlib
import hmac
import http.client
import json
import secrets
import sys
import time
import urllib.parse

fails = 0


def ok(name, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + name + ("" if cond else f"  ({detail})"))
    if not cond:
        fails += 1


def mac(key, msg):
    key = key if isinstance(key, bytes) else key.encode()
    msg = msg if isinstance(msg, bytes) else msg.encode()
    return hmac.new(key, msg, hashlib.sha256)


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    url = urllib.parse.urlsplit(argv[1])
    code = argv[2].upper().replace("-", "").replace(" ", "")
    answer = "--answer" in argv
    host, port = url.hostname, url.port or 80
    H = f"{host}:{port}"

    def call(method, path, body=None, headers=None, hosthdr=None):
        conn = http.client.HTTPConnection(host, port, timeout=30)
        h = {"Host": hosthdr or H}
        h.update(headers or {})
        data = None
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=data, headers=h)
        r = conn.getresponse()
        raw = r.read()
        hd = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        return r.status, hd, raw

    st, hd, raw = call("GET", "/")
    ok("page loads", st == 200 and b"/phone.js" in raw, st)
    csp = hd.get("content-security-policy", "")
    ok("CSP present", "default-src 'self'" in csp and "frame-ancestors 'none'" in csp, csp)
    ok("nosniff, no-referrer", hd.get("x-content-type-options") == "nosniff" and hd.get("referrer-policy") == "no-referrer")
    ok("no CORS", not any(k.startswith("access-control") for k in hd))
    st, hd, raw = call("GET", "/mcp")
    ok("/mcp is 404 and empty", st == 404 and raw == b"", st)
    ok("POST /mcp is 404", call("POST", "/mcp", {"jsonrpc": "2.0", "id": 1, "method": "initialize"})[0] == 404)
    ok("forged Host is 403", call("GET", "/", hosthdr="evil.example")[0] == 403)
    ok("forged Host with the port is 403", call("GET", "/", hosthdr=f"evil.example:{port}")[0] == 403)
    ok("foreign Origin is 403", call("GET", "/api/hello", headers={"Origin": "http://evil.example"})[0] == 403)
    ok("null Origin is 403", call("GET", "/api/hello", headers={"Origin": "null"})[0] == 403)
    st, hd, raw = call("GET", "/api/hello")
    ok("hello", st == 200 and hd.get("cache-control") == "no-store", st)
    c = json.loads(raw)["c"]
    device = secrets.token_hex(16)
    st, _, raw = call("POST", "/api/pair", {"c": c, "proof": mac(code, "pair|" + c).hexdigest(), "device": device, "label": "A phone"})
    ok("pair with the typed code", st == 200, st)
    if st != 200:
        print(f"{fails} FAIL")
        return 1
    sid = json.loads(raw)["sid"]
    K = mac(code, "session|" + sid + "|" + c).digest()
    seq = [int(time.time() * 1e6)]

    def signed(method, path, body=None, use_seq=None):
        raw = b"" if body is None else json.dumps(body).encode()
        if use_seq is None:
            seq[0] += 1
            use_seq = seq[0]
        sig = mac(K, f"{method}|{path}|{use_seq}|".encode() + raw).hexdigest()
        st, _, out = call(method, path, raw if body is not None else None,
                          {"X-Lumen-Sid": sid, "X-Lumen-Seq": str(use_seq), "X-Lumen-Sig": sig})
        return st, (json.loads(out) if out else None), use_seq

    st, state, used = signed("GET", "/api/state")
    ok("state", st == 200 and "mode" in state, st)
    ok("replayed request is 401", signed("GET", "/api/state", use_seq=used)[0] == 401)
    ok("same code again is refused (single use)", call("POST", "/api/pair", {"c": json.loads(call("GET", "/api/hello")[2])["c"],
                                                                          "proof": "0" * 64, "device": device})[0] == 401)
    if answer:
        if state.get("mode") != "review":
            ok("a review is open in Anki (for --answer)", False, state.get("mode"))
        else:
            if state.get("side") == "question":
                st, j, _ = signed("POST", "/api/cmd", {"id": secrets.token_hex(6), "cmd": "show_answer", "cid": state["cid"]})
                ok("show answer", st == 200 and j["ok"], j)
                state = j["state"]
            st, j, _ = signed("POST", "/api/cmd", {"id": secrets.token_hex(6), "cmd": "answer", "ease": 3, "cid": state["cid"]})
            ok("answer Good with the right card", st == 200 and j["ok"], j)
            st, j, _ = signed("POST", "/api/cmd", {"id": secrets.token_hex(6), "cmd": "answer", "ease": 1, "cid": state["cid"]})
            ok("a stale card id is refused", st == 200 and not j["ok"] and j["why"] == "stale_card", j)
    print("all passed" if not fails else f"{fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
