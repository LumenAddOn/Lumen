// Download tokens: base64url(JSON payload) + "." + base64url(HMAC-SHA256(TOKEN_SECRET, payloadPart)).
// Payload: { exp: unix seconds, nonce: 128-bit base64url, src: "order:<id>" | "promo:<hash8>" }.
// Tokens are stateless; the per-token download counter lives in D1 under dl:<nonce>.
// The signing key depends on VERIFY_MODE too (see tokenSecret in config.js).

import { b64urlToBytes, bytesEqual, bytesToB64url, fromUtf8, hmacSha256, ID_RE, randomId, utf8 } from "./crypto.js";
import { TOKEN_TTL_SECONDS, tokenSecret } from "./config.js";

const SRC_RE = /^(order:[A-Za-z0-9_-]{22}|promo:[0-9a-f]{8})$/;

export async function issueToken(env, src) {
  if (!SRC_RE.test(src)) throw new Error("bad token source");
  const payload = { exp: Math.floor(Date.now() / 1000) + TOKEN_TTL_SECONDS, nonce: randomId(), src };
  const body = bytesToB64url(utf8(JSON.stringify(payload)));
  const sig = bytesToB64url(await hmacSha256(tokenSecret(env), body));
  return `${body}.${sig}`;
}

export function downloadPath(token) {
  return `/download?t=${token}`;
}

// Returns the payload, or null if the token is malformed, forged or expired.
export async function verifyToken(env, token) {
  if (typeof token !== "string" || token.length > 512) return null;
  const parts = token.split(".");
  if (parts.length !== 2) return null;
  const [body, sig] = parts;
  let given;
  try {
    given = b64urlToBytes(sig);
  } catch {
    return null;
  }
  const expected = await hmacSha256(tokenSecret(env), body);
  if (!bytesEqual(given, expected)) return null;
  let payload;
  try {
    payload = JSON.parse(fromUtf8(b64urlToBytes(body)));
  } catch {
    return null;
  }
  if (!payload || typeof payload !== "object") return null;
  const { exp, nonce, src } = payload;
  if (!Number.isInteger(exp) || typeof nonce !== "string" || !ID_RE.test(nonce) || typeof src !== "string") return null;
  if (!SRC_RE.test(src)) return null;
  if (exp <= Math.floor(Date.now() / 1000)) return null;
  return payload;
}
