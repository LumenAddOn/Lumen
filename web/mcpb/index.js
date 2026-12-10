/* Lumen for Claude: the Claude desktop app's extension for Lumen. Profile > Connect AI apps > Add to Claude makes it
   (mcp_setup.claude_bundle puts this file, lumen.json and a manifest in a .mcpb) and Claude installs it; the release
   page has the same file, for an organisation's admin to add for everyone.

   Claude talks MCP to this over stdio, one JSON-RPC message per line. Each request goes to Lumen's MCP server inside
   Anki and the reply comes back the same way. There's no secret in this extension, so it's the same file for
   everyone: while Connect AI apps is on, Lumen keeps its port and a token made fresh each time it starts in a
   connection file for this computer user (mcp_setup.connection_path; the same place is worked out below), and each
   request reads it and goes to http://127.0.0.1:<port>/mcp with that token.
   - initialize and ping are answered here, so Claude can start before Anki does;
   - tools/list comes from Lumen while Anki is open, else from the list saved in lumen.json when this was made;
   - a tool call while Anki is closed, or Connect AI apps is off, says so, for Claude to tell the user;
   - notifications need nothing: Lumen keeps no session.
   It reads nothing else and sends nothing anywhere else. No dependencies: Claude's own Node runs it. */
"use strict";
const fs = require("fs");
const http = require("http");
const os = require("os");
const path = require("path");
const readline = require("readline");

let saved = {};
try { saved = JSON.parse(fs.readFileSync(path.join(__dirname, "lumen.json"), "utf8")) || {}; } catch (e) { saved = {}; }
const VERSIONS = Array.isArray(saved.versions) && saved.versions.length ? saved.versions : ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"];
const WAIT = 150000;   // Lumen may wait up to 45 s for Allow in Anki, then apply the change

const CLOSED = "Anki isn't open, or Connect AI apps is off in Lumen. Ask the user to open Anki and turn on Connect AI apps " +
  "(Lumen's Profile), then try again.";
const SLOW = "Lumen took too long to answer. Ask the user to look at Anki, then try again.";

let client = "Claude";

const out = (msg) => process.stdout.write(JSON.stringify(msg) + "\n");
const result = (id, r) => out({ jsonrpc: "2.0", id, result: r });
const failure = (id, code, message) => out({ jsonrpc: "2.0", id, error: { code, message } });

// Lumen's connection file: {port, token}, or null while Connect AI apps is off or Anki is closed
function connectionPath() {
  if (process.env.LUMEN_CONNECTION_FILE) return process.env.LUMEN_CONNECTION_FILE;   // (tests)
  const home = os.homedir();
  if (process.platform === "win32") return path.join(process.env.APPDATA || path.join(home, "AppData", "Roaming"), "Lumen", "connection.json");
  if (process.platform === "darwin") return path.join(home, "Library", "Application Support", "Lumen", "connection.json");
  return path.join(process.env.XDG_CONFIG_HOME || path.join(home, ".config"), "lumen", "connection.json");
}
function connection() {
  try {
    const c = JSON.parse(fs.readFileSync(connectionPath(), "utf8"));
    if (c && Number.isInteger(c.port) && c.port > 0 && c.port < 65536 && typeof c.token === "string" && c.token) return c;
  } catch (e) { /* not there: Lumen isn't listening */ }
  return null;
}

function post(port, token, body) {
  return new Promise((resolve) => {
    const data = Buffer.from(body, "utf8");
    let done = false;
    const end = (v) => { if (!done) { done = true; resolve(v); } };
    const req = http.request({
      host: "127.0.0.1", port, path: "/mcp", method: "POST", timeout: WAIT,
      headers: {
        "Content-Type": "application/json", "Accept": "application/json, text/event-stream", "Content-Length": data.length,
        "Authorization": "Bearer " + token, "Lumen-Client": client,
      },
    }, (res) => {
      const chunks = [];
      res.on("data", (c) => chunks.push(c));
      res.on("end", () => end({ status: res.statusCode, lumen: /^Lumen/.test(String(res.headers.server || "")), text: Buffer.concat(chunks).toString("utf8") }));
      res.on("error", () => end({ down: true }));
    });
    req.on("timeout", () => { req.destroy(); end({ slow: true }); });
    req.on("error", () => end({ down: true }));
    req.end(data);
  });
}

// Lumen's answer: {status, text}, or {closed} (Lumen isn't listening) or {slow}
async function ask(body, again) {
  const c = connection();
  if (!c) return { closed: true };
  const r = await post(c.port, c.token, body);
  if (r.slow) return r;
  if (r.down || !r.lumen) return { closed: true };   // a file left from before, or another program on that port now
  if (r.status === 401) {   // Lumen started again (a new token) between reading the file and asking: read it again, once
    const n = connection();
    return !again && n && n.token !== c.token ? ask(body, true) : { closed: true };
  }
  return r;
}

function offline(id, method, why) {
  if (method === "tools/list") return result(id, { tools: Array.isArray(saved.tools) ? saved.tools : [] });
  const text = why.slow ? SLOW : CLOSED;
  if (method === "tools/call") return result(id, { content: [{ type: "text", text }], isError: true });
  return failure(id, -32603, text);
}

async function handle(msg) {
  if (Array.isArray(msg)) return failure(null, -32600, "Batches aren't supported");
  if (!msg || typeof msg !== "object") return failure(null, -32600, "Invalid request");
  const { id, method } = msg;
  if (typeof method !== "string" || id === undefined || id === null) return;   // a notification, or a reply from Claude
  const params = msg.params && typeof msg.params === "object" ? msg.params : {};
  if (method === "initialize") {
    const ci = params.clientInfo;
    if (ci && typeof ci.name === "string" && ci.name.trim()) client = ci.name.trim().replace(/[^\x20-\x7e]/g, "").slice(0, 40) || client;
    const want = params.protocolVersion;
    return result(id, {
      protocolVersion: VERSIONS.includes(want) ? want : VERSIONS[0],
      capabilities: { tools: { listChanged: false } },
      serverInfo: saved.serverInfo || { name: "lumen", title: "Lumen for Anki", version: "1" },
      instructions: saved.instructions || "",
    });
  }
  if (method === "ping") return result(id, {});
  const r = await ask(JSON.stringify(msg));
  if (r.closed || r.slow) return offline(id, method, r);
  let reply = null;
  try { reply = JSON.parse(r.text); } catch (e) { reply = null; }
  if (reply && reply.jsonrpc === "2.0" && (reply.result !== undefined || reply.error !== undefined)) return out(Object.assign(reply, { id }));
  const text = reply && typeof reply.error === "string" ? reply.error : "Lumen couldn't answer (" + r.status + "). Try again in a moment.";
  if (method === "tools/call") return result(id, { content: [{ type: "text", text }], isError: true });
  return failure(id, -32603, text);
}

const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on("line", (line) => {
  if (!line.trim()) return;
  let msg;
  try { msg = JSON.parse(line); } catch (e) { return failure(null, -32700, "Parse error"); }
  handle(msg).catch((e) => {
    try { process.stderr.write("Lumen for Claude: " + (e && e.message ? e.message : e) + "\n"); } catch (x) { /* nothing */ }
    if (msg && msg.id !== undefined && msg.id !== null) failure(msg.id, -32603, "Lumen for Claude hit a problem. Try again.");
  });
});
