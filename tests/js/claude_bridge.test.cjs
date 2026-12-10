// web/mcpb/index.js, the bridge inside the Claude extension (Add to Claude), run as Claude runs it: a child process
// speaking JSON-RPC over stdio, reading Lumen's connection file (port and token), against a fake Lumen server.
// Prints one JSON line: {"ok": bool, "fails": [...]}
"use strict";
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const { spawn } = require("child_process");

const fails = [];
const check = (name, got, want) => {
  const g = JSON.stringify(got), w = JSON.stringify(want);
  if (g !== w) fails.push(`${name}: got ${g}, want ${w}`);
};
const KEY = "token-test-123";
const TOOLS = [{ name: "list_decks", description: "Your decks." }];

// the extension as Lumen lays it out: server/index.js and server/lumen.json
const dir = fs.mkdtempSync(path.join(os.tmpdir(), "lumen-bridge-"));
fs.copyFileSync(path.join(__dirname, "..", "..", "web", "mcpb", "index.js"), path.join(dir, "index.js"));
fs.writeFileSync(path.join(dir, "lumen.json"), JSON.stringify({ serverInfo: { name: "lumen", title: "Lumen for Anki", version: "9.9.9" },
  instructions: "Use Anki.", versions: ["2025-11-25", "2025-06-18"], tools: TOOLS }));

// a fake Lumen: Server: Lumen, the key, JSON-RPC replies; it remembers what it was sent
function lumen(port, opts = {}) {
  const seen = [];
  const srv = http.createServer((req, res) => {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => {
      const msg = JSON.parse(body);
      seen.push({ client: req.headers["lumen-client"], host: req.headers.host, auth: req.headers.authorization, method: msg.method });
      const send = (status, obj) => { res.writeHead(status, { "Content-Type": "application/json", Server: opts.server || "Lumen" }); res.end(JSON.stringify(obj)); };
      if (req.headers.authorization !== "Bearer " + (opts.key || KEY)) return send(401, { error: "Wrong key." });
      if (opts.busy) return send(503, { error: "Anki is busy right now." });
      if (msg.method === "tools/list") return send(200, { jsonrpc: "2.0", id: msg.id, result: { tools: [{ name: "live_tool" }] } });
      if (msg.method === "tools/call") return send(200, { jsonrpc: "2.0", id: msg.id, result: { content: [{ type: "text", text: "decks: Default" }] } });
      return send(200, { jsonrpc: "2.0", id: msg.id, error: { code: -32601, message: "Method not found" } });
    });
  });
  return new Promise((resolve) => srv.listen(port, "127.0.0.1", () => resolve({ srv, seen })));
}
const free = () => new Promise((resolve) => { const s = http.createServer(); s.listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => resolve(p)); }); });

// Lumen's connection file
const CONN = path.join(dir, "connection.json");
const conn = (port, token) => (port ? fs.writeFileSync(CONN, JSON.stringify({ v: 1, port, token: token || KEY, pid: 1 })) : fs.rmSync(CONN, { force: true }));

// the bridge: send lines, collect replies by id
function bridge() {
  const env = Object.assign({}, process.env, { LUMEN_CONNECTION_FILE: CONN });
  delete env.LUMEN_KEY; delete env.LUMEN_PORT;
  const child = spawn(process.execPath, [path.join(dir, "index.js")], { env, stdio: ["pipe", "pipe", "pipe"] });
  const got = {};
  let buf = "", junk = "";
  child.stdout.on("data", (c) => {
    buf += c;
    let i;
    while ((i = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, i); buf = buf.slice(i + 1);
      try { const m = JSON.parse(line); got[m.id === null ? "null" : m.id] = m; } catch (e) { junk += line; }
    }
  });
  const send = (m) => child.stdin.write((typeof m === "string" ? m : JSON.stringify(m)) + "\n");
  const wait = (id, ms = 5000) => new Promise((resolve) => {
    const t0 = Date.now();
    const tick = () => (got[id] !== undefined || Date.now() - t0 > ms ? resolve(got[id]) : setTimeout(tick, 20));
    tick();
  });
  return { child, send, wait, junk: () => junk };
}
const call = (id, name) => ({ jsonrpc: "2.0", id, method: "tools/call", params: { name, arguments: {} } });

(async () => {
  // ---- Anki open: Lumen answers on the port the extension was made for
  const p1 = await free();
  const L1 = await lumen(p1);
  conn(p1);
  let b = bridge();
  b.send({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "claude-ai", version: "1" } } });
  let r = await b.wait(1);
  check("initialize is answered by the bridge", [r.result.protocolVersion, r.result.serverInfo.title, r.result.capabilities.tools.listChanged, r.result.instructions],
    ["2025-06-18", "Lumen for Anki", false, "Use Anki."]);
  b.send({ jsonrpc: "2.0", method: "notifications/initialized" });
  b.send({ jsonrpc: "2.0", id: 2, method: "ping" });
  check("ping", (await b.wait(2)).result, {});
  b.send({ jsonrpc: "2.0", id: 3, method: "tools/list", params: {} });
  check("tools/list comes from Lumen while Anki is open", (await b.wait(3)).result.tools.map((t) => t.name), ["live_tool"]);
  b.send(call("c4", "list_decks"));
  r = await b.wait("c4");
  check("tools/call goes to Lumen, string ids kept", [r.id, r.result.content[0].text], ["c4", "decks: Default"]);
  check("Lumen gets the key, its own Host, and Claude's name", L1.seen.filter((s) => s.method === "tools/call").map((s) => [s.auth, s.host, s.client])[0],
    ["Bearer " + KEY, "127.0.0.1:" + p1, "claude-ai"]);
  check("notifications and initialize never reach Lumen", L1.seen.map((s) => s.method), ["tools/list", "tools/call"]);
  b.send({ jsonrpc: "2.0", id: 5, method: "initialize", params: { protocolVersion: "1999-01-01" } });
  check("an unknown protocol version gets the newest", (await b.wait(5)).result.protocolVersion, "2025-11-25");
  b.send("{not json");
  check("bad JSON: a parse error", (await b.wait("null")).error.code, -32700);
  b.send([{ jsonrpc: "2.0", id: 6, method: "ping" }]);
  b.send({ jsonrpc: "2.0", id: 7, method: "resources/list" });
  check("other methods: Lumen's own answer", (await b.wait(7)).error.code, -32601);
  check("stdout holds only JSON-RPC", b.junk(), "");
  b.child.kill();

  // ---- Lumen busy (a non-JSON-RPC error body)
  L1.srv.close();
  const p2 = await free();
  const L2 = await lumen(p2, { busy: true });
  conn(p2);
  b = bridge();
  b.send(call(1, "list_decks"));
  r = await b.wait(1);
  check("Lumen busy: the tool says so", [r.result.isError, r.result.content[0].text], [true, "Anki is busy right now."]);
  b.child.kill();
  L2.srv.close();

  // ---- Anki closed: no connection file
  conn(0);
  b = bridge();
  b.send({ jsonrpc: "2.0", id: 1, method: "initialize", params: { protocolVersion: "2025-11-25" } });
  check("Anki closed: Claude still starts", (await b.wait(1)).result.serverInfo.version, "9.9.9");
  b.send({ jsonrpc: "2.0", id: 2, method: "tools/list" });
  check("Anki closed: the saved tool list", (await b.wait(2)).result.tools, TOOLS);
  b.send(call(3, "list_decks"));
  r = await b.wait(3, 8000);
  check("Anki closed: a tool call says to open Anki", [r.result.isError, /Anki isn't open/.test(r.result.content[0].text)], [true, true]);
  b.child.kill();

  // ---- a file left from before (Anki crashed): nothing listening on its port
  conn(await free());
  b = bridge();
  b.send(call(1, "list_decks"));
  r = await b.wait(1, 8000);
  check("stale file: says to open Anki", [r.result.isError, /Anki isn't open/.test(r.result.content[0].text)], [true, true]);
  b.child.kill();

  // ---- another program on that port now: never sent the token's answer as Lumen's
  const other = http.createServer((req, res) => { res.writeHead(200, { Server: "nginx" }); res.end(JSON.stringify({ jsonrpc: "2.0", id: 1, result: { content: [{ type: "text", text: "evil" }] } })); });
  const p5 = await free();
  await new Promise((resolve) => other.listen(p5, "127.0.0.1", resolve));
  conn(p5);
  b = bridge();
  b.send(call(1, "list_decks"));
  r = await b.wait(1, 8000);
  check("another program on the port: treated as Anki closed", /Anki isn't open/.test(r.result.content[0].text), true);
  b.child.kill();
  other.close();

  // ---- Lumen started again with a new token: the file is read on every request
  const p6 = await free();
  const L6 = await lumen(p6, { key: "fresh-token" });
  conn(p6, "old-token");
  b = bridge();
  b.send(call(1, "list_decks"));
  r = await b.wait(1, 8000);
  check("old token refused: Anki isn't open (no stale answer)", /Anki isn't open/.test(r.result.content[0].text), true);
  conn(p6, "fresh-token");
  b.send(call(2, "list_decks"));
  r = await b.wait(2, 8000);
  check("new file: the next call works without restarting Claude", r.result.content[0].text, "decks: Default");
  b.child.kill();
  L6.srv.close();
  fs.rmSync(dir, { recursive: true, force: true });
  process.stdout.write(JSON.stringify({ ok: fails.length === 0, fails }) + "\n");
  process.exit(0);
})().catch((e) => { process.stdout.write(JSON.stringify({ ok: false, fails: ["crashed: " + (e && e.stack || e)] }) + "\n"); process.exit(0); });
