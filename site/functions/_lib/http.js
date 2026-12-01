// Response helpers, input limits, same-origin checks and rate limiting.

import { bump } from "./db.js";

export const SECURITY_HEADERS = {
  "Cache-Control": "no-store",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Cross-Origin-Resource-Policy": "same-origin",
};

export function json(data, status = 200, extra = {}) {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json; charset=utf-8", ...SECURITY_HEADERS, ...extra },
  });
}

export function error(status, message, extra = {}) {
  return json({ error: message }, status, extra);
}

export function methodNotAllowed(allowed) {
  return error(405, "Method not allowed.", { Allow: allowed.join(", ") });
}

const escapeHtml = (s) =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// A small, self-contained, friendly HTML page (used by /download for errors).
export function htmlPage(status, title, message, linkText = "Back to Lumen", linkHref = "/#get") {
  const body = `<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex"><title>${escapeHtml(title)} · Lumen</title>
<style>
:root{color-scheme:light dark;--bg:#f5f5f7;--fg:#1d1d1f;--muted:#6e6e73;--card:#fff;--accent:#0071e3}
@media (prefers-color-scheme:dark){:root{--bg:#000;--fg:#f5f5f7;--muted:#a1a1a6;--card:#1c1c1e;--accent:#2997ff}}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:16px;background:var(--bg);color:var(--fg);
font:17px/1.47 -apple-system,BlinkMacSystemFont,"SF Pro Text","Helvetica Neue",Helvetica,Arial,sans-serif}
main{max-width:440px;width:100%;background:var(--card);border-radius:22px;padding:36px 32px;text-align:center;box-shadow:0 10px 40px rgba(0,0,0,.08)}
h1{font-size:28px;line-height:1.14;letter-spacing:-.015em;margin:0 0 12px}p{margin:0 0 24px;color:var(--muted)}
a{display:inline-block;background:var(--accent);color:#fff;text-decoration:none;padding:12px 22px;border-radius:980px;font-weight:500}
a:focus-visible{outline:3px solid var(--accent);outline-offset:3px}
</style></head><body><main><h1>${escapeHtml(title)}</h1><p>${escapeHtml(message)}</p>
<a href="${escapeHtml(linkHref)}">${escapeHtml(linkText)}</a></main></body></html>`;
  return new Response(body, {
    status,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      ...SECURITY_HEADERS,
      "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'",
    },
  });
}

export class HttpError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

// Reads a JSON object body with a hard size cap (default 2 KB). Throws HttpError.
export async function readJson(request, maxBytes = 2048) {
  const type = (request.headers.get("Content-Type") || "").toLowerCase();
  if (!type.startsWith("application/json")) throw new HttpError(415, "Send JSON.");
  const declared = Number(request.headers.get("Content-Length") || "0");
  if (declared > maxBytes) throw new HttpError(413, "Request is too large.");
  if (!request.body) throw new HttpError(400, "Request body is missing.");

  const reader = request.body.getReader();
  const chunks = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > maxBytes) {
      await reader.cancel().catch(() => {});
      throw new HttpError(413, "Request is too large.");
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(size);
  let off = 0;
  for (const c of chunks) {
    bytes.set(c, off);
    off += c.byteLength;
  }
  let data;
  try {
    data = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes));
  } catch {
    throw new HttpError(400, "That isn't valid JSON.");
  }
  if (!data || typeof data !== "object" || Array.isArray(data)) throw new HttpError(400, "Expected a JSON object.");
  return data;
}

// Same-origin only. There are no CORS headers anywhere, so other sites can't read our
// responses; this additionally stops them from *triggering* state changes (orders,
// redemptions) from a visitor's browser. Requests without Origin / Sec-Fetch-Site
// (curl, server-to-server) are allowed through and are rate limited like everyone.
export function crossSiteRejection(request) {
  const site = request.headers.get("Sec-Fetch-Site");
  if (site && site !== "same-origin" && site !== "none") return error(403, "Cross-site requests aren't allowed.");
  const origin = request.headers.get("Origin");
  if (origin && origin !== new URL(request.url).origin) return error(403, "Cross-site requests aren't allowed.");
  return null;
}

// The visitor's IP as Cloudflare reports it. IPv6 addresses are reduced to their /64
// so one machine can't dodge limits by rotating through its own address block.
export function clientKey(request) {
  const ip = (request.headers.get("CF-Connecting-IP") || "unknown").trim().toLowerCase();
  if (!ip.includes(":")) return ip.slice(0, 64);
  const [head] = ip.split("::");
  const groups = head.split(":").filter(Boolean);
  if (ip.includes("::") && groups.length < 4) {
    while (groups.length < 4) groups.push("0");
  }
  return groups.slice(0, 4).join(":") + "::/64";
}

// Fixed-window counter in D1: key rl:<name>:<client>:<window>. The check-and-add is one
// atomic statement, so bursts of parallel requests can't slip past the limit, and a request
// that is already over the limit writes nothing. Storage errors fail closed (500).
export async function rateLimit(env, request, name, limit, windowSeconds) {
  const now = Math.floor(Date.now() / 1000);
  const win = Math.floor(now / windowSeconds);
  const key = `rl:${name}:${clientKey(request)}:${win}`;
  const count = await bump(env, key, limit, windowSeconds * 2);
  if (count !== null) return null;
  const message =
    name === "redeem" ? "Too many tries. Try again in a few minutes." : "Too many requests. Please wait a moment.";
  return error(429, message, { "Retry-After": String((win + 1) * windowSeconds - now) });
}

// Same fixed-window idea, kept in this isolate's memory instead of D1. Used for
// /api/status, which the thanks page polls every 2 seconds, so that polling costs no
// writes. Each Cloudflare isolate counts separately, so this is only a light brake; what
// a paid order can get out of /api/status is capped separately (MAX_TOKENS_PER_ORDER).
const memoryWindows = new Map();
export function memoryRateLimit(request, name, limit, windowSeconds) {
  const now = Math.floor(Date.now() / 1000);
  const win = Math.floor(now / windowSeconds);
  const key = `${name}:${clientKey(request)}`;
  let entry = memoryWindows.get(key);
  if (!entry || entry.win !== win) {
    entry = { win, count: 0 };
    memoryWindows.set(key, entry);
  }
  if (memoryWindows.size > 10000) {
    for (const [k, v] of memoryWindows) if (v.win !== win) memoryWindows.delete(k);
  }
  if (entry.count >= limit) {
    return error(429, "Too many requests. Please wait a moment.", { "Retry-After": String((win + 1) * windowSeconds - now) });
  }
  entry.count++;
  return null;
}
