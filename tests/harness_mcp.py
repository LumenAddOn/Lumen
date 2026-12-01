"""Manual check of Connect AI apps against a running Anki (not run by tests/run.py).

Open Anki with Lumen, turn on Profile, Connect AI apps, press Copy, then run (the message is read from stdin,
like an AI app that was only given that message):
    python3 -I tests/harness_mcp.py < message.txt            (or paste it and press Ctrl+D)
    python3 -I tests/harness_mcp.py --changes < message.txt  (also adds and removes a tag on one card: needs "Let apps make changes")

It talks to Lumen the way the message says (plain HTTP POSTs). Every check prints PASS or FAIL. Nothing leaves this computer.
"""
import json
import re
import sys
import urllib.request

fails = 0


def check(name, cond, detail=""):
    global fails
    fails += 0 if cond else 1
    print(("PASS " if cond else "FAIL ") + name + (f"  [{str(detail)[:200]}]" if detail != "" else ""))


text = sys.stdin.read()
m, k = re.search(r"^Address: (http://\S+)$", text, re.M), re.search(r"Authorization: Bearer (\S+)", text)
if not m or not k:
    print("Paste the message from Lumen's Profile, Connect AI apps (Copy).")
    sys.exit(1)
URL, TOKEN = m.group(1), k.group(1)
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post(msg, version="2025-11-25", token=TOKEN, extra=None):
    h = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Authorization": "Bearer " + token,
         "MCP-Protocol-Version": version, **(extra or {})}
    req = urllib.request.Request(URL, data=json.dumps(msg).encode(), headers=h, method="POST")
    try:
        with opener.open(req, timeout=80) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        body = e.read()
        return e.code, json.loads(body) if body else None


def call(name, args, mid=10):
    return post({"jsonrpc": "2.0", "id": mid, "method": "tools/call", "params": {"name": name, "arguments": args}})


# ---- raw HTTP
st, r = post({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25", "capabilities": {},
                                                                            "clientInfo": {"name": "lumen-harness"}}})
check("initialize", st == 200 and r["result"]["serverInfo"]["name"] == "lumen", r)
st, r = post({"jsonrpc": "2.0", "method": "notifications/initialized"})
check("initialized -> 202", st == 202, st)
st, r = post({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
names = [t["name"] for t in r["result"]["tools"]]
check("tools/list", len(names) == 29, len(names))
for n, a in [("list_decks", {}), ("study_overview", {}), ("forecast", {"days": 3}), ("tag_tree", {}), ("search_tags", {"text": "a"}),
             ("find_cards", {"query": "is:due"}), ("get_cards", {"query": "is:review", "limit": 2}), ("topic_stats", {"query": "is:review"}),
             ("weak_spots", {"days": 14}), ("cram_status", {})]:
    st, r = call(n, a)
    check(f"read {n}", st == 200 and r["result"]["isError"] is False, r["result"]["content"][0]["text"] if st == 200 else st)
st, r = post({"jsonrpc": "2.0", "id": 3, "method": "server/discover", "params": {"_meta": {"io.modelcontextprotocol/protocolVersion": "2026-07-28"}}},
             version="2026-07-28", extra={"Mcp-Method": "server/discover"})
check("2026-07-28 server/discover", st == 200 and r["result"]["resultType"] == "complete", r)
st, r = post({"jsonrpc": "2.0", "id": 4, "method": "ping"}, token="x" * 43)
check("wrong key refused", st == 401, st)

if "--changes" in sys.argv:
    st, r = call("get_cards", {"query": "is:review", "limit": 1})
    cards = r["result"]["structuredContent"]["cards"]
    if cards:
        q = f"cid:{cards[0]['cid']}"
        st, r = call("add_tags", {"query": q, "tags": "lumen_harness"})
        check("add_tags (answer in Anki if it asks)", r["result"]["isError"] is False, r["result"]["content"][0]["text"])
        st, r = call("undo_last_change", {})
        check("undo_last_change", r["result"]["isError"] is False, r["result"]["content"][0]["text"])

print("all passed" if not fails else f"{fails} failed")
sys.exit(1 if fails else 0)
