// Reads and validates configuration from the Pages environment (wrangler.toml [vars] + secrets).

export const ORDER_TTL_SECONDS = 3 * 24 * 60 * 60; // orders live 3 days
export const HONOR_DELAY_MS = 20 * 1000; // honour mode: paid on the first poll 20 s after creation
export const TOKEN_TTL_SECONDS = 60 * 60; // download links last 1 hour
export const MAX_DOWNLOADS_PER_TOKEN = 5;
export const MAX_TOKENS_PER_ORDER = 10; // a paid order can make this many download links in all
export const MAX_DONATION_USD = 100000; // webhook amounts above this are treated as bogus

function cleanUrl(value) {
  if (typeof value !== "string" || !value.trim()) return null;
  try {
    const u = new URL(value.trim());
    if (u.protocol !== "https:" && u.protocol !== "http:") return null;
    return u.href.replace(/\/+$/, "");
  } catch {
    return null;
  }
}

const LOCAL_HOSTS = new Set(["localhost", "127.0.0.1", "[::1]"]);

export function getConfig(env, request) {
  const priceRaw = Number.parseFloat(env.PRICE_USD ?? "3");
  const price = Number.isFinite(priceRaw) && priceRaw > 0 && priceRaw <= 10000 ? Math.round(priceRaw * 100) / 100 : 3;

  // "free": no donations; downloads go straight to the latest GitHub release (no D1, no secrets).
  const want = String(env.VERIFY_MODE || "webhook").trim().toLowerCase();
  const mode = want === "free" || want === "honor" ? want : "webhook";

  // SITE_URL is where Every.org sends visitors back to. Empty (the default) means this
  // request's own origin, which Cloudflare sets, so it is always the site being visited.
  const reqUrl = request ? new URL(request.url) : null;
  const siteUrl = cleanUrl(env.SITE_URL) || (reqUrl ? reqUrl.origin : "");

  const repo = /^[A-Za-z0-9-]+\/[A-Za-z0-9._-]+$/.test(env.GITHUB_REPO || "") ? env.GITHUB_REPO : "LumenAddOn/lumen";
  // ASSET_URL exists only so the tests can serve a local file. It is ignored unless the
  // request itself is to localhost, so a stray ASSET_URL in production does nothing.
  const local = reqUrl && LOCAL_HOSTS.has(reqUrl.hostname);
  const assetUrl =
    (local && cleanUrl(env.ASSET_URL)) || `https://github.com/${repo}/releases/latest/download/lumen.ankiaddon`;

  const slug = /^[A-Za-z0-9._-]{1,100}$/.test(env.EVERYORG_SLUG || "") ? env.EVERYORG_SLUG : "your-charity-slug";

  return {
    price,
    priceCents: Math.round(price * 100),
    currency: "USD",
    mode,
    siteUrl,
    assetUrl,
    charity: {
      name: String(env.CHARITY_NAME || "Your charity").slice(0, 120),
      url: cleanUrl(env.CHARITY_URL) || "",
      slug,
    },
  };
}

// The key that signs download links. It is derived from TOKEN_SECRET *and* VERIFY_MODE, so
// links made by an honour-mode deployment (an old one, or a preview) never work on a
// webhook-mode deployment, even with the same TOKEN_SECRET.
export function tokenSecret(env) {
  if (getConfig(env).mode === "free") throw new Error("free mode makes no download links");
  const s = env.TOKEN_SECRET;
  if (typeof s !== "string" || s.length < 32) throw new Error("TOKEN_SECRET is missing or shorter than 32 characters");
  return `${s}\u0000lumen-download-v2:${getConfig(env).mode}`;
}

export const MIN_WEBHOOK_SECRET_LENGTH = 32;
