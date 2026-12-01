"""Party mode from another computer on the same network (standard library only):

    python3 tests/harness_party.py http://192.168.1.23:28490 482913

Joins with the room code as "Harness", reads its view, then tries what a stranger on the network might:
a forged Host, a foreign Origin, the MCP path, no token, a made-up token, an answer sent twice, a contest or
a vote that isn't allowed, an impossible arcade score. Prints PASS or FAIL for each check and leaves the party
at the end. Not part of tests/run.py.
"""
import http.client
import json
import secrets
import sys
from urllib.parse import urlparse

results = []


def report(name, ok, info=""):
    results.append(ok)
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  ({info})"))


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    u = urlparse(sys.argv[1])
    host, port, code = u.hostname, u.port or 80, sys.argv[2]

    def web(method, path, body=None, headers=None, host_header=None):
        c = http.client.HTTPConnection(host, port, timeout=30)
        h = {"Host": host_header or f"{host}:{port}"}
        h.update(headers or {})
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            j = json.loads(raw)
        except ValueError:
            j = None
        return r.status, dict((k.lower(), v) for k, v in r.getheaders()), j

    st, hd, j = web("GET", "/api/hello")
    report("hello", st == 200 and isinstance(j, dict) and "party" in j, st)
    report("security headers", "frame-ancestors 'none'" in hd.get("content-security-policy", "")
           and hd.get("x-content-type-options") == "nosniff", hd)
    report("forged Host refused", web("GET", "/api/hello", host_header=f"evil.example:{port}")[0] == 403)
    report("foreign Origin refused", web("GET", "/api/hello", headers={"Origin": "http://evil.example"})[0] == 403)
    report("no MCP here", web("POST", "/mcp", {"jsonrpc": "2.0"})[0] == 404)
    report("no token, no state", web("GET", "/api/state")[0] == 401)
    report("made-up token refused", web("GET", "/api/state", headers={"X-Lumen-Party": secrets.token_urlsafe(32)})[0] == 401)
    report("wrong room code refused", web("POST", "/api/join", {"code": "000000" if code != "000000" else "111111",
                                                                "name": "Harness", "device": secrets.token_hex(16)})[0] == 401)
    st, _, j = web("POST", "/api/join", {"code": code, "name": "Harness" + secrets.token_hex(2)[:3], "device": secrets.token_hex(16)})
    report("join with the room code", st in (200, 202) and j and "token" in j, (st, j))
    if not j or "token" not in j:
        return 1
    tok = {"X-Lumen-Party": j["token"]}
    st, _, v = web("GET", "/api/state", headers=tok)
    report("own view", st == 200 and v.get("me", {}).get("name") == j["name"], (st, v))
    report("view has no ids or file names", not any(k in json.dumps(v) for k in ('"cid"', '"nid"', '"deck"', '"media"', ".png", ".jpg")))
    qid = (v.get("q") or {}).get("id", 1)
    a = web("POST", "/api/answer", {"q": qid, "text": "harness"}, headers=tok)[0]
    b = web("POST", "/api/answer", {"q": qid, "text": "harness"}, headers=tok)[0]
    report("an answer counts once", b == 409, (a, b))
    report("no contest without a token", web("POST", "/api/contest", {"q": qid})[0] == 401)
    report("no contest outside a reveal", web("POST", "/api/contest", {"q": qid}, headers=tok)[0] in (409, 429))
    report("no vote on a made-up contest", web("POST", "/api/vote", {"c": 999999, "yes": True}, headers=tok)[0] in (409, 403, 429))
    report("a vote must be yes or no", web("POST", "/api/vote", {"c": 1, "yes": "maybe"}, headers=tok)[0] in (400, 429))
    report("no impossible arcade score", web("POST", "/api/answer", {"q": qid, "score": 999999, "runs": 1}, headers=tok)[0] != 200)
    report("leave", web("POST", "/api/leave", {}, headers=tok)[0] == 200)
    print(f"{sum(results)} of {len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
