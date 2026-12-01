// End-to-end tests for the Lumen site's Pages Functions.
//
// Run from the site folder (needs wrangler; it is not a dependency of the repo):
//   npm i --no-save wrangler        # or set WRANGLER_BIN=/path/to/node_modules/.bin/wrangler
//   node --test tests/
//
// The suite starts everything it needs and cleans up after itself:
//   - a tiny local "GitHub" serving a fake lumen.ankiaddon behind a redirect (ASSET_URL),
//   - `wrangler pages dev` three times (VERIFY_MODE=webhook, honor and free), each in a temp
//     folder with a symlink to ./functions, a throwaway public dir, a fresh local D1, and test
//     secrets passed as --binding (free mode gets no D1 and no secrets, as in production).
//     Nothing is written to the repo or to site/public.
// Rate limits are per CF-Connecting-IP, which local dev lets us set, so each test uses its
// own fake IP.

import { after, before, describe, test } from "node:test";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash, createHmac, randomBytes } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const SITE = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const TOKEN_SECRET = "test-token-secret-" + "x".repeat(32);
const WEBHOOK_SECRET = "test-webhook-path-secret-0123456789";
const WEBHOOK_TOKEN = "test-everyorg-token";
const SITE_URL = "https://lumen.example";
const sha = (s) => createHash("sha256").update(s).digest("hex");
const PROMO = { [sha("FREEFOREVER")]: 0, [sha("TWICEONLY")]: 2, [sha("ONCEONLYCODE")]: 1 };
const SLUG = "test-charity";
const TO = { toNonprofit: { slug: SLUG, name: "Test Charity" } }; // the webhook's recipient
const ASSET = randomBytes(150_000);

let ipCounter = 0;
const freshIp = () => `10.0.${Math.floor(++ipCounter / 250)}.${(ipCounter % 250) + 1}`;

// ---------------------------------------------------------------- helpers

function freePort() {
  return new Promise((res, rej) => {
    const s = createServer();
    s.listen(0, "127.0.0.1", () => {
      const { port } = s.address();
      s.close(() => res(port));
    });
    s.on("error", rej);
  });
}

function wranglerCommand() {
  if (process.env.WRANGLER_BIN) return [process.env.WRANGLER_BIN, []];
  const local = join(SITE, "node_modules", ".bin", "wrangler");
  if (existsSync(local)) return [local, []];
  return ["npx", ["--yes", "wrangler"]];
}

const children = [];
const tempDirs = [];

async function startPages(vars, { d1 = true } = {}) {
  const dir = mkdtempSync(join(process.env.LUMEN_TEST_TMP || tmpdir(), "lumen-site-test-"));
  tempDirs.push(dir);
  symlinkSync(join(SITE, "functions"), join(dir, "functions"), "dir");
  mkdirSync(join(dir, "public"));
  writeFileSync(join(dir, "public", "index.html"), "<!doctype html><title>test</title><p>test site");
  const port = await freePort();
  const inspectorPort = await freePort();
  const [bin, pre] = wranglerCommand();
  const args = [
    ...pre, "pages", "dev", join(dir, "public"),
    "--port", String(port), "--ip", "127.0.0.1", "--inspector-port", String(inspectorPort),
    ...(d1 ? ["--d1", "LUMEN_DB"] : []), "--persist-to", join(dir, "state"),
    "--compatibility-date", "2025-09-01",
    "--show-interactive-dev-session=false",
  ];
  for (const [k, v] of Object.entries(vars)) args.push("--binding", `${k}=${v}`);
  const child = spawn(bin, args, { cwd: dir, env: { ...process.env, CI: "1", NO_COLOR: "1" }, stdio: ["ignore", "pipe", "pipe"] });
  let log = "";
  child.stdout.on("data", (d) => (log += d));
  child.stderr.on("data", (d) => (log += d));
  children.push(child);
  const base = `http://127.0.0.1:${port}`;
  const deadline = Date.now() + 90_000;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`wrangler exited early:\n${log}`);
    try {
      const r = await fetch(`${base}/api/config`);
      if (r.ok) return base;
    } catch {}
    await new Promise((r) => setTimeout(r, 500));
  }
  throw new Error(`wrangler did not start in time:\n${log}`);
}

const b64url = (buf) => Buffer.from(buf).toString("base64url");
// Mirrors tokenSecret() in functions/_lib/config.js: the key depends on VERIFY_MODE.
function signToken(payload, secret = TOKEN_SECRET, mode = "webhook") {
  const body = b64url(JSON.stringify(payload));
  return `${body}.${createHmac("sha256", `${secret}\u0000lumen-download-v2:${mode}`).update(body).digest("base64url")}`;
}

function client(base) {
  return async function call(path, { method = "GET", body, json, ip = "203.0.113.1", headers = {} } = {}) {
    const h = { "CF-Connecting-IP": ip, ...headers };
    let payload = body;
    if (json !== undefined) {
      payload = JSON.stringify(json);
      h["Content-Type"] = h["Content-Type"] || "application/json";
    }
    const res = await fetch(base + path, { method, body: payload, headers: h, redirect: "manual" });
    const type = res.headers.get("content-type") || "";
    const data = type.includes("application/json") ? await res.json() : type.startsWith("text/") ? await res.text() : Buffer.from(await res.arrayBuffer());
    return { status: res.status, headers: res.headers, data };
  };
}

// ---------------------------------------------------------------- fixtures

let assetMode = "ok";
let assetHits = 0;
let assetServer;
let W; // webhook-mode client
let H; // honor-mode client
let F; // free-mode client (no D1, no secrets)
let assetUrl;

before(async () => {
  assetServer = createServer((req, res) => {
    assetHits++;
    if (assetMode === "fail") return res.writeHead(500).end("nope");
    if (req.url === "/releases/latest/download/lumen.ankiaddon") {
      return res.writeHead(302, { Location: "/objects/lumen-1.2.3.ankiaddon" }).end();
    }
    if (req.url === "/objects/lumen-1.2.3.ankiaddon") {
      return res.writeHead(200, { "Content-Type": "application/octet-stream", "Content-Length": ASSET.length }).end(ASSET);
    }
    res.writeHead(404).end();
  });
  await new Promise((r) => assetServer.listen(0, "127.0.0.1", r));
  assetUrl = `http://127.0.0.1:${assetServer.address().port}/releases/latest/download/lumen.ankiaddon`;

  const common = {
    SITE_URL,
    GITHUB_REPO: "example/lumen",
    ASSET_URL: assetUrl,
    PRICE_USD: "3",
    CHARITY_NAME: "Test Charity",
    CHARITY_URL: "https://charity.example/",
    EVERYORG_SLUG: SLUG,
    STATS_CACHE_SECONDS: "0",
    WEBHOOK_PATH_SECRET: WEBHOOK_SECRET,
    EVERYORG_WEBHOOK_TOKEN: WEBHOOK_TOKEN,
    PROMO_CODES: JSON.stringify(PROMO),
    TOKEN_SECRET,
  };
  W = client(await startPages({ ...common, VERIFY_MODE: "webhook" }));
  H = client(await startPages({ ...common, VERIFY_MODE: "honor" }));
  F = client(await startPages({ SITE_URL, GITHUB_REPO: "example/lumen", ASSET_URL: assetUrl, VERIFY_MODE: "free" }, { d1: false }));
});

after(() => {
  for (const c of children) c.kill("SIGTERM");
  assetServer?.close();
  for (const d of tempDirs) rmSync(d, { recursive: true, force: true });
});

async function newOrder(call = W, ip = freshIp()) {
  const r = await call("/api/order", { method: "POST", ip });
  assert.equal(r.status, 200, JSON.stringify(r.data));
  return r.data;
}

const hook = (json, secret = WEBHOOK_SECRET) => // json: the raw payload (add ...TO yourself)
  W(`/api/everyorg/${secret}`, { method: "POST", json, ip: freshIp() });

async function stats() {
  const r = await W("/api/stats");
  assert.equal(r.status, 200);
  return r.data;
}

// ---------------------------------------------------------------- tests

describe("config", () => {
  test("webhook mode", async () => {
    const r = await W("/api/config");
    assert.equal(r.status, 200);
    assert.deepEqual(r.data, {
      price: 3,
      currency: "USD",
      charity: { name: "Test Charity", url: "https://charity.example", slug: "test-charity" },
      mode: "webhook",
      stats: true,
    });
    assert.equal(r.headers.get("cache-control"), "no-store");
    assert.equal(r.headers.get("x-content-type-options"), "nosniff");
    assert.equal(r.headers.get("access-control-allow-origin"), null);
  });

  test("honor mode turns stats off", async () => {
    const r = await H("/api/config");
    assert.equal(r.data.mode, "honor");
    assert.equal(r.data.stats, false);
    assert.deepEqual((await H("/api/stats")).data, { donations: 0, dollars: 0 });
  });

  test("unknown API paths are JSON 404s; wrong methods are 405", async () => {
    const r = await W("/api/nope");
    assert.equal(r.status, 404);
    assert.deepEqual(r.data, { error: "Not found." });
    assert.equal((await W("/api/config", { method: "POST" })).status, 405);
    assert.equal((await W("/api/order")).status, 405);
  });
});

describe("orders", () => {
  test("creates an order and a well-formed Every.org URL", async () => {
    const { order, url } = await newOrder();
    assert.match(order, /^[A-Za-z0-9_-]{22}$/);
    const u = new URL(url);
    assert.equal(u.origin, "https://www.every.org");
    assert.equal(u.pathname, "/test-charity");
    assert.equal(u.hash, "#/donate");
    const q = u.searchParams;
    assert.equal(q.get("amount"), "3");
    assert.equal(q.get("min_value"), "3");
    assert.equal(q.get("frequency"), "ONCE");
    assert.equal(q.get("success_url"), `${SITE_URL}/thanks.html?order=${order}`);
    assert.equal(q.get("exit_url"), `${SITE_URL}/#get`);
    assert.equal(q.get("partner_donation_id"), order);
    assert.deepEqual(JSON.parse(Buffer.from(q.get("partner_metadata"), "base64").toString()), { order });
    assert.equal(q.get("webhook_token"), WEBHOOK_TOKEN);

    const s = await W(`/api/status?order=${order}`, { ip: freshIp() });
    assert.deepEqual(s.data, { status: "pending" });
  });

  test("ids are unique", async () => {
    const ip = freshIp();
    const a = await newOrder(W, ip);
    const b = await newOrder(W, ip);
    assert.notEqual(a.order, b.order);
  });

  test("rejects cross-site requests", async () => {
    const r = await W("/api/order", { method: "POST", ip: freshIp(), headers: { Origin: "https://evil.example" } });
    assert.equal(r.status, 403);
    const r2 = await W("/api/order", { method: "POST", ip: freshIp(), headers: { "Sec-Fetch-Site": "cross-site" } });
    assert.equal(r2.status, 403);
  });

  test("status validates the order id and reports expired orders", async () => {
    assert.equal((await W("/api/status?order=short", { ip: freshIp() })).status, 400);
    assert.equal((await W("/api/status", { ip: freshIp() })).status, 400);
    const r = await W(`/api/status?order=${"A".repeat(22)}`, { ip: freshIp() });
    assert.deepEqual(r.data, { status: "expired" });
  });
});

describe("Every.org webhook", () => {
  test("wrong secret, wrong method and short secrets are 404", async () => {
    const { order } = await newOrder();
    const body = { ...TO, partnerDonationId: order, amount: "3.00" };
    assert.equal((await hook(body, "wrong-secret-wrong-secret-0000000")).status, 404);
    assert.equal((await hook(body, WEBHOOK_SECRET.slice(0, -1))).status, 404);
    assert.equal((await W(`/api/everyorg/${WEBHOOK_SECRET}`, { ip: freshIp() })).status, 404);
    assert.equal((await W(`/api/status?order=${order}`, { ip: freshIp() })).data.status, "pending");
  });

  test("webhook_token is not authentication: any token value is accepted; bad JSON is 400", async () => {
    const { order } = await newOrder();
    const r = await hook({ ...TO, partnerDonationId: order, amount: 3, webhookToken: "anything" });
    assert.equal(r.status, 200);
    assert.equal(r.data.result, "paid");
    const bad = await W(`/api/everyorg/${WEBHOOK_SECRET}`, {
      method: "POST", ip: freshIp(), body: "{not json", headers: { "Content-Type": "application/json" },
    });
    assert.equal(bad.status, 400);
  });

  test("too-small donations and unknown orders are acknowledged but ignored", async () => {
    const { order } = await newOrder();
    const before = await stats();
    let r = await hook({ ...TO, partner_donation_id: order, amount: "2.98" });
    assert.equal(r.status, 200);
    assert.match(r.data.result, /too low/);
    r = await hook({ ...TO, partner_donation_id: "B".repeat(22), amount: 10 });
    assert.equal(r.status, 200);
    assert.match(r.data.result, /unknown/);
    r = await hook({ something: "else" });
    assert.equal(r.status, 200);
    r = await hook({ ...TO, partner_donation_id: order, amount: 1e300 }); // absurd amounts are bogus
    assert.match(r.data.result, /too low/);
    assert.equal((await W(`/api/status?order=${order}`, { ip: freshIp() })).data.status, "pending");
    assert.deepEqual(await stats(), before);
  });

  test("only completed USD donations to the configured charity unlock anything", async () => {
    const { order } = await newOrder();
    const before = await stats();
    const base = { partnerDonationId: order, amount: "3.00" };
    const cases = [
      [{ ...base }, /configured charity/], // no recipient at all
      [{ ...base, toNonprofit: { slug: "someone-else" } }, /configured charity/],
      [{ ...base, data: { nonprofitSlug: "someone-else" } }, /configured charity/],
      [{ ...base, ...TO, currency: "EUR" }, /USD/],
      [{ ...base, ...TO, status: "PENDING" }, /not completed/],
      [{ ...base, ...TO, status: "FAILED" }, /not completed/],
    ];
    for (const [body, why] of cases) {
      const r = await hook(body);
      assert.equal(r.status, 200);
      assert.match(r.data.result, why, JSON.stringify(body));
    }
    assert.equal((await W(`/api/status?order=${order}`, { ip: freshIp() })).data.status, "pending");
    assert.deepEqual(await stats(), before);
    // Case doesn't matter, and a final status / USD currency is fine.
    const ok = await hook({ ...base, toNonprofit: { slug: "Test-Charity" }, currency: "usd", status: "SUCCEEDED" });
    assert.equal(ok.data.result, "paid");
  });

  test("right secret marks the order paid, counts once, and replays are idempotent", async () => {
    const { order } = await newOrder();
    const before = await stats();
    const body = { ...TO, chargeId: "ch_1", partnerDonationId: order, amount: "5.00", webhookToken: WEBHOOK_TOKEN };
    const r = await hook(body);
    assert.equal(r.status, 200);
    assert.equal(r.data.result, "paid");
    const replays = await Promise.all([hook(body), hook(body), hook(body)]); // even all at once
    for (const replay of replays) {
      assert.equal(replay.status, 200);
      assert.equal(replay.data.result, "already recorded");
    }
    const s = await stats();
    assert.equal(s.donations, before.donations + 1);
    assert.equal(Math.round((s.dollars - before.dollars) * 100), 500);

    const st = await W(`/api/status?order=${order}`, { ip: freshIp() });
    assert.equal(st.data.status, "paid");
    assert.match(st.data.download, /^\/download\?t=[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/);

    // A second, different donation for the same order is a real donation and counts.
    assert.equal((await hook({ ...body, chargeId: "ch_2", amount: "3" })).data.result, "paid");
    const s2 = await stats();
    assert.equal(s2.donations, before.donations + 2);
    assert.equal(Math.round((s2.dollars - before.dollars) * 100), 800);
  });

  test("accepts other field spellings: base64 partner_metadata, netAmount, a 1-cent shortfall", async () => {
    const a = await newOrder();
    const meta = Buffer.from(JSON.stringify({ order: a.order })).toString("base64");
    assert.equal((await hook({ ...TO, partner_metadata: meta, netAmount: 2.995 })).data.result, "paid");
    const b = await newOrder();
    assert.equal((await hook({ data: { ...TO, partnerMetadata: { order: b.order }, donationAmount: "3" } })).data.result, "paid");
    for (const o of [a.order, b.order]) assert.equal((await W(`/api/status?order=${o}`, { ip: freshIp() })).data.status, "paid");
  });
});

describe("downloads", () => {
  async function paidDownloadPath() {
    const { order } = await newOrder();
    await hook({ ...TO, partnerDonationId: order, amount: 3 });
    return (await W(`/api/status?order=${order}`, { ip: freshIp() })).data.download;
  }

  test("streams the release asset with the right headers, five times per token", async () => {
    const path = await paidDownloadPath();
    for (let i = 0; i < 5; i++) {
      const r = await W(path, { ip: freshIp() });
      assert.equal(r.status, 200, `download ${i + 1}`);
      assert.equal(r.headers.get("content-disposition"), 'attachment; filename="lumen.ankiaddon"');
      assert.equal(r.headers.get("content-length"), String(ASSET.length));
      assert.equal(r.headers.get("cache-control"), "no-store");
      assert.ok(Buffer.compare(r.data, ASSET) === 0, "bytes match");
    }
    const sixth = await W(path, { ip: freshIp() });
    assert.equal(sixth.status, 410);
    assert.match(sixth.data, /doesn&#39;t work anymore/);
    assert.match(sixth.data, /href="\/#get"/);
  });

  test("parallel downloads can't go past five per token", async () => {
    const path = await paidDownloadPath();
    const results = await Promise.all(Array.from({ length: 12 }, () => W(path, { ip: freshIp() }).then((r) => r.status)));
    assert.equal(results.filter((s) => s === 200).length, 5, results.join(","));
    assert.equal(results.filter((s) => s === 410).length, 7);
  });

  test("HEAD checks the token without using a download", async () => {
    const path = await paidDownloadPath();
    const hits = assetHits;
    for (let i = 0; i < 7; i++) {
      const r = await W(path, { method: "HEAD", ip: freshIp() });
      assert.equal(r.status, 200);
      assert.equal(r.headers.get("content-disposition"), 'attachment; filename="lumen.ankiaddon"');
    }
    assert.equal(assetHits, hits, "HEAD doesn't fetch the file");
    for (let i = 0; i < 5; i++) assert.equal((await W(path, { ip: freshIp() })).status, 200);
    assert.equal((await W(path, { method: "HEAD", ip: freshIp() })).status, 410);
    assert.equal((await W("/download?t=garbage", { method: "HEAD", ip: freshIp() })).status, 410);
  });

  test("a paid order makes at most 10 download links", async () => {
    const { order } = await newOrder();
    await hook({ ...TO, partnerDonationId: order, amount: 3 });
    for (let i = 0; i < 10; i++) {
      const r = await W(`/api/status?order=${order}`, { ip: freshIp() });
      assert.equal(r.data.status, "paid", `link ${i + 1}`);
    }
    assert.deepEqual((await W(`/api/status?order=${order}`, { ip: freshIp() })).data, { status: "expired" });
  });

  test("ASSET_URL is ignored unless the request is to localhost", async () => {
    // The suite's own downloads go to 127.0.0.1 and use ASSET_URL (see above). fetch can't
    // set a Host header, so check the production side against the config code directly.
    const { getConfig } = await import("../functions/_lib/config.js");
    const env = { ASSET_URL: "http://127.0.0.1:1/x", GITHUB_REPO: "me/lumen" };
    assert.equal(getConfig(env, new Request("https://lumen.example/download")).assetUrl, "https://github.com/me/lumen/releases/latest/download/lumen.ankiaddon");
    assert.equal(getConfig(env, new Request("http://localhost:8788/download")).assetUrl, "http://127.0.0.1:1/x");
  });

  test("forged, tampered, expired and missing tokens get the friendly 410 page", async () => {
    const path = await paidDownloadPath();
    const token = path.split("t=")[1];
    const [body, sig] = token.split(".");
    const nonce = b64url(randomBytes(16));
    const cases = [
      "/download",
      "/download?t=garbage",
      `/download?t=${body}.${sig.slice(0, -2)}AA`,
      `/download?t=${b64url(JSON.stringify({ exp: 9999999999, nonce, src: "promo:deadbeef" }))}.${sig}`,
      `/download?t=${signToken({ exp: 9999999999, nonce, src: "promo:deadbeef" }, "wrong-secret")}`,
      `/download?t=${signToken({ exp: 9999999999, nonce, src: "promo:deadbeef" }, TOKEN_SECRET, "honor")}`, // honour-mode key
      `/download?t=${signToken({ exp: Math.floor(Date.now() / 1000) - 1, nonce, src: "promo:deadbeef" })}`,
    ];
    for (const c of cases) {
      const r = await W(c, { ip: freshIp() });
      assert.equal(r.status, 410, c);
      assert.match(r.headers.get("content-type"), /text\/html/);
    }
    // A correctly signed, unexpired token works, proving the expiry case above was about time.
    const ok = await W(`/download?t=${signToken({ exp: Math.floor(Date.now() / 1000) + 60, nonce, src: "promo:deadbeef" })}`, { ip: freshIp() });
    assert.equal(ok.status, 200);
  });

  test("a GitHub outage is a 502 page and doesn't use up the token", async () => {
    const path = await paidDownloadPath();
    assetMode = "fail";
    try {
      for (let i = 0; i < 6; i++) {
        const r = await W(path, { ip: freshIp() });
        assert.equal(r.status, 502);
        assert.match(r.data, /reach the download server/);
      }
    } finally {
      assetMode = "ok";
    }
    assert.equal((await W(path, { ip: freshIp() })).status, 200);
  });
});

describe("promo codes", () => {
  test("a valid code (any case, extra spaces) gives a working download", async () => {
    const r = await W("/api/redeem", { method: "POST", json: { code: "  freeForever " }, ip: freshIp() });
    assert.equal(r.status, 200, JSON.stringify(r.data));
    assert.match(r.data.download, /^\/download\?t=/);
    const d = await W(r.data.download, { ip: freshIp() });
    assert.equal(d.status, 200);
    assert.equal(d.data.length, ASSET.length);
  });

  test("invalid codes and bad input", async () => {
    const ip = freshIp();
    const bad = await W("/api/redeem", { method: "POST", json: { code: "NOPE" }, ip });
    assert.equal(bad.status, 400);
    assert.deepEqual(bad.data, { error: "That code isn't valid." });
    assert.equal((await W("/api/redeem", { method: "POST", json: { code: 123 }, ip })).status, 400);
    assert.equal((await W("/api/redeem", { method: "POST", json: { code: "" }, ip })).status, 400);
    assert.equal((await W("/api/redeem", { method: "POST", json: ["FREEFOREVER"], ip })).status, 400);
    assert.equal((await W("/api/redeem", { method: "POST", body: "code=FREEFOREVER", ip: freshIp(), headers: { "Content-Type": "application/x-www-form-urlencoded" } })).status, 415);
    const big = await W("/api/redeem", { method: "POST", json: { code: "FREEFOREVER", pad: "x".repeat(3000) }, ip: freshIp() });
    assert.equal(big.status, 413);
    const cross = await W("/api/redeem", { method: "POST", json: { code: "FREEFOREVER" }, ip: freshIp(), headers: { Origin: "https://evil.example" } });
    assert.equal(cross.status, 403);
  });

  test("a limited code stops working after its last use", async () => {
    for (let i = 0; i < 2; i++) {
      const r = await W("/api/redeem", { method: "POST", json: { code: "twiceonly" }, ip: freshIp() });
      assert.equal(r.status, 200, `use ${i + 1}`);
    }
    const r = await W("/api/redeem", { method: "POST", json: { code: "TWICEONLY" }, ip: freshIp() });
    assert.equal(r.status, 400);
    assert.deepEqual(r.data, { error: "That code isn't valid." });
  });

  test("a single-use code works once even when redeemed many times at once", async () => {
    const results = await Promise.all(
      Array.from({ length: 15 }, () => W("/api/redeem", { method: "POST", json: { code: "onceonlycode" }, ip: freshIp() }).then((r) => r.status))
    );
    assert.equal(results.filter((s) => s === 200).length, 1, results.join(","));
    assert.equal(results.filter((s) => s === 400).length, 14);
  });
});

describe("rate limits", () => {
  test("redeem: 10 tries per 15 minutes", async () => {
    const ip = freshIp();
    for (let i = 0; i < 10; i++) {
      assert.equal((await W("/api/redeem", { method: "POST", json: { code: `WRONG${i}` }, ip })).status, 400);
    }
    const r = await W("/api/redeem", { method: "POST", json: { code: "FREEFOREVER" }, ip });
    assert.equal(r.status, 429);
    assert.deepEqual(r.data, { error: "Too many tries. Try again in a few minutes." });
    assert.ok(Number(r.headers.get("retry-after")) > 0);
    assert.equal((await W("/api/redeem", { method: "POST", json: { code: "FREEFOREVER" }, ip: freshIp() })).status, 200);
  });

  test("redeem: a burst of parallel tries still gets only 10", async () => {
    const ip = freshIp();
    const results = await Promise.all(
      Array.from({ length: 40 }, (_, i) => W("/api/redeem", { method: "POST", json: { code: `BURST${i}` }, ip }).then((r) => r.status))
    );
    assert.equal(results.filter((s) => s === 400).length, 10, results.join(","));
    assert.equal(results.filter((s) => s === 429).length, 30);
  });

  test("order: 20 per hour", async () => {
    const ip = freshIp();
    for (let i = 0; i < 20; i++) assert.equal((await W("/api/order", { method: "POST", ip })).status, 200, `order ${i + 1}`);
    const r = await W("/api/order", { method: "POST", ip });
    assert.equal(r.status, 429);
    assert.equal(typeof r.data.error, "string");
  });

  test("status: 120 per minute", async () => {
    const ip = freshIp();
    const path = `/api/status?order=${"C".repeat(22)}`;
    // Start at the top of a fresh minute window if we're close to the edge.
    if (new Date().getSeconds() > 45) await new Promise((r) => setTimeout(r, (61 - new Date().getSeconds()) * 1000));
    const results = await Promise.all(Array.from({ length: 120 }, () => W(path, { ip }).then((r) => r.status)));
    assert.ok(results.every((s) => s === 200), "first 120 allowed");
    assert.equal((await W(path, { ip })).status, 429);
  });
});

describe("honor mode", () => {
  test("an order becomes paid on the first poll 20 seconds after creation, without counting stats", async () => {
    const { order } = await newOrder(H);
    assert.deepEqual((await H(`/api/status?order=${order}`, { ip: freshIp() })).data, { status: "pending" });
    await new Promise((r) => setTimeout(r, 20_500));
    const r = await H(`/api/status?order=${order}`, { ip: freshIp() });
    assert.equal(r.data.status, "paid");
    assert.equal((await H(r.data.download, { ip: freshIp() })).status, 200);
    assert.deepEqual((await H("/api/stats")).data, { donations: 0, dollars: 0 });
    // An honour-mode link is useless on a webhook-mode deployment, even with the same TOKEN_SECRET.
    assert.equal((await W(r.data.download, { ip: freshIp() })).status, 410);
  });
});

describe("free mode", () => {
  test("config says free and where to download, with no database or secrets", async () => {
    const r = await F("/api/config");
    assert.equal(r.status, 200);
    assert.equal(r.data.mode, "free");
    assert.equal(r.data.stats, false);
    assert.equal(r.data.download, "/download");
    assert.equal(r.headers.get("cache-control"), "no-store");
  });

  test("every donation, code and stats endpoint is off", async () => {
    const calls = [
      ["/api/order", "POST"],
      ["/api/status?order=abcd1234", "GET"],
      ["/api/redeem", "POST", { code: "FREEFOREVER" }],
      ["/api/stats", "GET"],
      [`/api/everyorg/${WEBHOOK_SECRET}`, "POST", { partnerDonationId: "abcd1234", amount: "3.00", ...TO }],
    ];
    for (const [path, method, json] of calls) {
      const r = await F(path, { method, json, ip: freshIp() });
      assert.equal(r.status, 404, path);
      assert.deepEqual(r.data, { error: "Not found." }, path);
      assert.equal(r.headers.get("x-content-type-options"), "nosniff", path);
    }
  });

  test("/download sends the browser to the latest release's file, no token needed", async () => {
    for (const path of ["/download", "/download?t=anything"]) {
      const r = await F(path);
      assert.equal(r.status, 302, path);
      assert.equal(r.headers.get("location"), assetUrl, path);
      assert.equal(r.headers.get("cache-control"), "no-store", path);
    }
    const head = await F("/download", { method: "HEAD" });
    assert.equal(head.status, 302);
    assert.equal(head.headers.get("location"), assetUrl);
    assert.equal((await F("/download", { method: "POST" })).status, 405);
  });
});
