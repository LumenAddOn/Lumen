// GET /download?t=<token> -> streams lumen.ankiaddon from the latest GitHub release.
// In free mode (VERIFY_MODE = "free") it needs no token and redirects to that file instead.
// A token is valid for 1 hour and at most 5 downloads (D1 counter dl:<nonce>).
// HEAD checks the token and answers with the download's headers (or the 410 page's), without
// fetching the file or using up a download, for link checkers and `curl -I`.

import { getConfig, MAX_DOWNLOADS_PER_TOKEN, TOKEN_TTL_SECONDS } from "./_lib/config.js";
import { bump, database, ensureSchema, unbump } from "./_lib/db.js";
import { htmlPage, SECURITY_HEADERS } from "./_lib/http.js";
import { verifyToken } from "./_lib/tokens.js";

const gone = () =>
  htmlPage(
    410,
    "This link doesn't work anymore",
    "Download links work for an hour, up to five times, and only when copied in full. Get a fresh one from the Lumen site; if you already donated, your thank-you page can make a new link."
  );

const headOnly = (res) => new Response(null, { status: res.status, headers: res.headers });

const fileHeaders = () =>
  new Headers({
    ...SECURITY_HEADERS,
    "Content-Type": "application/octet-stream",
    "Content-Disposition": 'attachment; filename="lumen.ankiaddon"',
  });

export async function onRequest(context) {
  try {
    const res = await handle(context);
    return context.request.method === "HEAD" ? headOnly(res) : res;
  } catch (err) {
    console.error("download error:", err && err.message ? err.message : String(err));
    return htmlPage(500, "Something went wrong", "Please try again in a minute.");
  }
}

async function handle({ request, env }) {
  const head = request.method === "HEAD";
  if (request.method !== "GET" && !head) {
    return new Response("Method not allowed", { status: 405, headers: { Allow: "GET, HEAD", ...SECURITY_HEADERS } });
  }

  // Free mode: no donation, no token. Send the browser to the latest release's file.
  const cfg = getConfig(env, request);
  if (cfg.mode === "free") {
    return new Response(null, { status: 302, headers: { ...SECURITY_HEADERS, Location: cfg.assetUrl } });
  }

  const token = new URL(request.url).searchParams.get("t");
  const payload = await verifyToken(env, token);
  if (!payload) return gone();

  await ensureSchema(env);
  const key = `dl:${payload.nonce}`;

  if (head) {
    const row = await database(env).prepare("SELECT n FROM counters WHERE key = ?1").bind(key).first();
    return (Number(row?.n) || 0) >= MAX_DOWNLOADS_PER_TOKEN ? gone() : new Response(null, { status: 200, headers: fileHeaders() });
  }

  // Take one of the token's downloads atomically; give it back if GitHub fails.
  if ((await bump(env, key, MAX_DOWNLOADS_PER_TOKEN, TOKEN_TTL_SECONDS * 2)) === null) return gone();

  const { assetUrl } = cfg;
  let upstream;
  try {
    upstream = await fetch(assetUrl, { redirect: "follow", headers: { "User-Agent": "lumen-site" } });
  } catch {
    upstream = null;
  }
  if (!upstream || !upstream.ok || !upstream.body) {
    if (upstream?.body) await upstream.body.cancel().catch(() => {});
    await unbump(env, key).catch(() => {});
    return htmlPage(
      502,
      "Download unavailable",
      "We couldn't reach the download server just now. Your link still works: please try again in a minute.",
      "Try again",
      `/download?t=${encodeURIComponent(token)}`
    );
  }

  const headers = fileHeaders();
  const length = upstream.headers.get("Content-Length");
  if (length && /^\d+$/.test(length) && !upstream.headers.get("Content-Encoding")) headers.set("Content-Length", length);
  return new Response(upstream.body, { status: 200, headers });
}
