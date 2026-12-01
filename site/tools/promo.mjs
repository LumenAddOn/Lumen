#!/usr/bin/env node
// Manage Lumen promo codes. Codes are stored only as SHA-256 hashes, never in plain text.
//
//   node tools/promo.mjs gen --uses 100              make a random 12-character code and add it (best)
//   node tools/promo.mjs add SUMMER25 --uses 100     add a code (or change its limit); 0 = unlimited
//   node tools/promo.mjs add --uses 100              same, but type the code at a hidden prompt
//                                                    (keeps it out of your shell history)
//   node tools/promo.mjs remove SUMMER25             remove a code (or leave it out to be prompted)
//   node tools/promo.mjs list                        show hashes and limits (codes can't be shown)
//   node tools/promo.mjs print                       print just the JSON (pipe it into wrangler)
//   node tools/promo.mjs hash SUMMER25               print one code's hash
//
// Where the current PROMO_CODES JSON comes from, in order:
//   --file <path>   a local JSON file (written back after add/remove unless --no-write)
//   stdin           when something is piped in, e.g.  cat codes.json | node tools/promo.mjs add X
//   site/promo-codes.json  if it exists (default file; written back after add/remove)
//   otherwise an empty set.
// site/promo-codes.json is gitignored. Keep it private: short codes can be guessed from a hash.
// Codes must be 8+ characters; random ones from `gen` are much harder to guess than words.

import { createHash, randomInt } from "node:crypto";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const siteDir = resolve(here, "..");
const DEFAULT_FILE = resolve(siteDir, "promo-codes.json");

const normalise = (code) => code.trim().toUpperCase(); // must match functions/api/redeem.js
const hashCode = (code) => createHash("sha256").update(normalise(code), "utf8").digest("hex");

function fail(message) {
  console.error(`promo: ${message}`);
  process.exit(1);
}

function projectName() {
  try {
    const toml = readFileSync(resolve(siteDir, "wrangler.toml"), "utf8");
    const m = toml.match(/^\s*name\s*=\s*"([^"]+)"/m);
    if (m) return m[1];
  } catch {}
  return "lumen-site";
}

function parseArgs(argv) {
  const out = { _: [], uses: 0, file: null, write: true };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--uses") out.uses = argv[++i];
    else if (a.startsWith("--uses=")) out.uses = a.slice(7);
    else if (a === "--file") out.file = argv[++i];
    else if (a.startsWith("--file=")) out.file = a.slice(7);
    else if (a === "--no-write") out.write = false;
    else if (a === "-h" || a === "--help") out.help = true;
    else out._.push(a);
  }
  return out;
}

function validate(obj, where) {
  if (!obj || typeof obj !== "object" || Array.isArray(obj)) fail(`${where} is not a JSON object`);
  for (const [k, v] of Object.entries(obj)) {
    if (!/^[0-9a-f]{64}$/.test(k)) fail(`${where} has a key that isn't a SHA-256 hex hash: ${k.slice(0, 12)}…`);
    if (!Number.isInteger(v) || v < 0) fail(`${where} has an invalid use limit for ${k.slice(0, 8)}…`);
  }
  return obj;
}

function readStdin() {
  try {
    return readFileSync(0, "utf8");
  } catch {
    return "";
  }
}

function load(args) {
  if (args.file) {
    const path = resolve(process.cwd(), args.file);
    if (!existsSync(path)) return { codes: {}, path };
    return { codes: validate(JSON.parse(readFileSync(path, "utf8") || "{}"), path), path };
  }
  if (!process.stdin.isTTY) {
    const text = readStdin().trim();
    if (text) return { codes: validate(JSON.parse(text), "stdin"), path: null };
  }
  if (existsSync(DEFAULT_FILE)) {
    return { codes: validate(JSON.parse(readFileSync(DEFAULT_FILE, "utf8") || "{}"), DEFAULT_FILE), path: DEFAULT_FILE };
  }
  return { codes: {}, path: args.write ? DEFAULT_FILE : null };
}

function sorted(codes) {
  return Object.fromEntries(Object.entries(codes).sort(([a], [b]) => a.localeCompare(b)));
}

function printResult(codes, path, args) {
  const text = JSON.stringify(sorted(codes));
  if (path && args.write) {
    writeFileSync(path, text + "\n", { mode: 0o600 });
    console.log(`Saved ${Object.keys(codes).length} code hash(es) to ${path}\n`);
  }
  const name = projectName();
  console.log("PROMO_CODES JSON (one line):\n");
  console.log(text);
  console.log("\nSet it on Cloudflare (run from the site folder, then paste the JSON above when asked):\n");
  console.log(`  npx wrangler pages secret put PROMO_CODES --project-name ${name}`);
  if (path) {
    console.log("\nOr in one step:\n");
    console.log(`  node tools/promo.mjs print${args.file ? ` --file ${args.file}` : ""} | npx wrangler pages secret put PROMO_CODES --project-name ${name}`);
  }
  console.log("\nThe new secret takes effect on the next deployment (redeploy, or `npx wrangler pages deploy`).");
}

const args = parseArgs(process.argv.slice(2));
const [cmd, code] = args._;

if (args.help || !cmd) {
  console.log(readFileSync(fileURLToPath(import.meta.url), "utf8").split("\n").slice(1, 22).map((l) => l.replace(/^\/\/ ?/, "")).join("\n"));
  process.exit(cmd ? 0 : 1);
}

const MIN_LENGTH = 8;
const checkCode = (c) => {
  if (typeof c !== "string" || !normalise(c)) fail("give a code, e.g. `add SUMMER25`");
  const n = normalise(c);
  if (n.length > 64) fail("codes can be at most 64 characters");
  if (/[\u0000-\u001f\u007f]/.test(n)) fail("codes can't contain control characters");
  if (n.length < MIN_LENGTH) fail(`codes must be at least ${MIN_LENGTH} characters (try \`gen\` for a random one)`);
  if (n.length < 12) console.error("promo: note: short or word-like codes can be guessed; `gen` makes random 12-character ones.\n");
  return n;
};

// Reads a code without echoing it, so it doesn't land in shell history or on screen.
function promptHidden(question) {
  if (!process.stdin.isTTY) fail("give the code as an argument, or run this in a terminal to type it at a prompt");
  return new Promise((resolvePromise) => {
    process.stderr.write(question);
    const stdin = process.stdin;
    stdin.setRawMode(true);
    stdin.resume();
    stdin.setEncoding("utf8");
    let value = "";
    const onData = (chunk) => {
      for (const ch of chunk) {
        if (ch === "\r" || ch === "\n" || ch === "\u0004") {
          stdin.setRawMode(false);
          stdin.pause();
          stdin.off("data", onData);
          process.stderr.write("\n");
          return resolvePromise(value);
        }
        if (ch === "\u0003") {
          stdin.setRawMode(false);
          process.stderr.write("\n");
          process.exit(130);
        }
        if (ch === "\u007f" || ch === "\b") value = value.slice(0, -1);
        else value += ch;
      }
    };
    stdin.on("data", onData);
  });
}

async function codeArg(c) {
  return checkCode(c ?? (await promptHidden("Promo code (hidden): ")));
}

// 12 characters from an alphabet without look-alikes (no 0/O, 1/I/L): about 60 bits.
function generateCode(length = 12) {
  const alphabet = "ABCDEFGHJKMNPQRSTUVWXYZ23456789";
  let out = "";
  for (let i = 0; i < length; i++) out += alphabet[randomInt(alphabet.length)];
  return out;
}

function parseUses() {
  const uses = Number(args.uses);
  if (!Number.isInteger(uses) || uses < 0) fail("--uses must be a whole number (0 = unlimited)");
  return uses;
}

function addCode(code, uses) {
  const { codes, path } = load(args);
  const h = hashCode(code);
  const existed = Object.prototype.hasOwnProperty.call(codes, h);
  codes[h] = uses;
  console.log(`${existed ? "Updated" : "Added"} code ${h.slice(0, 8)}… (${uses === 0 ? "unlimited uses" : `${uses} use${uses === 1 ? "" : "s"}`}).\n`);
  printResult(codes, path, args);
}

switch (cmd) {
  case "add": {
    const uses = parseUses();
    addCode(await codeArg(code), uses);
    break;
  }
  case "gen": {
    const uses = parseUses();
    const fresh = generateCode();
    console.log(`New code: ${fresh}\nWrite it down now: only its hash is saved, so it can't be shown again.\n`);
    addCode(fresh, uses);
    break;
  }
  case "remove": {
    const removing = await codeArg(code);
    const { codes, path } = load(args);
    const h = hashCode(removing);
    if (!Object.prototype.hasOwnProperty.call(codes, h)) fail("that code isn't in the list");
    delete codes[h];
    console.log(`Removed code ${h.slice(0, 8)}….\n`);
    printResult(codes, path, args);
    break;
  }
  case "list": {
    const { codes, path } = load({ ...args, write: false });
    const entries = Object.entries(sorted(codes));
    console.log(`${entries.length} code(s)${path ? ` in ${path}` : ""}. Codes are stored as hashes only.\n`);
    for (const [h, uses] of entries) console.log(`  ${h}  ${uses === 0 ? "unlimited" : `max ${uses}`}`);
    if (entries.length) console.log("\nUse counts live in the D1 database (counters table, key promo:<hash>:used).");
    break;
  }
  case "print": {
    const { codes } = load({ ...args, write: false });
    process.stdout.write(JSON.stringify(sorted(codes)));
    break;
  }
  case "hash": {
    console.log(hashCode(await codeArg(code)));
    break;
  }
  default:
    fail(`unknown command "${cmd}". Try gen, add, remove, list, print or hash.`);
}
