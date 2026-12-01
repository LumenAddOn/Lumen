// POST /api/redeem {"code": "..."} -> {"download": "/download?t=..."}
//
// PROMO_CODES (secret) is a JSON object: { sha256hex(code trimmed + uppercased): maxUses }.
// maxUses 0 means unlimited. Uses are counted in D1 under promo:<hash>:used (no expiry),
// with an atomic check-and-add, so parallel requests can't use a code more times than allowed.
// Codes are never logged or stored in plain text. Make the JSON with tools/promo.mjs.

import { sha256Hex } from "../_lib/crypto.js";
import { bump } from "../_lib/db.js";
import { crossSiteRejection, error, json, methodNotAllowed, rateLimit, readJson } from "../_lib/http.js";
import { downloadPath, issueToken } from "../_lib/tokens.js";

const INVALID = "That code isn't valid.";

let cachedRaw = null;
let cachedCodes = new Map();
function promoCodes(env) {
  const raw = env.PROMO_CODES || "";
  if (raw === cachedRaw) return cachedCodes;
  const codes = new Map();
  try {
    const obj = raw ? JSON.parse(raw) : {};
    if (obj && typeof obj === "object" && !Array.isArray(obj)) {
      for (const [hash, uses] of Object.entries(obj)) {
        const max = Number(uses);
        if (/^[0-9a-f]{64}$/.test(hash) && Number.isInteger(max) && max >= 0) codes.set(hash, max);
      }
    }
  } catch {
    console.error("PROMO_CODES is not valid JSON; no promo codes are active");
  }
  cachedRaw = raw;
  cachedCodes = codes;
  return codes;
}

export function normaliseCode(code) {
  return code.trim().toUpperCase();
}

export async function onRequest({ request, env }) {
  if (request.method !== "POST") return methodNotAllowed(["POST"]);
  const rejected = crossSiteRejection(request);
  if (rejected) return rejected;

  // Every attempt counts, right or wrong: 10 per 15 minutes per visitor.
  const limited = await rateLimit(env, request, "redeem", 10, 15 * 60);
  if (limited) return limited;

  const body = await readJson(request, 2048);
  if (typeof body.code !== "string") return error(400, INVALID);
  const code = normaliseCode(body.code);
  if (code.length < 1 || code.length > 64 || /[\u0000-\u001f\u007f]/.test(code)) return error(400, INVALID);

  const hash = await sha256Hex(code);
  const codes = promoCodes(env);
  if (!codes.has(hash)) return error(400, INVALID);

  // Used up: same answer as a wrong code (deliberate: the API contract has one message,
  // and it doesn't reveal which used-up codes exist).
  if ((await bump(env, `promo:${hash}:used`, codes.get(hash))) === null) return error(400, INVALID);

  return json({ download: downloadPath(await issueToken(env, `promo:${hash.slice(0, 8)}`)) });
}
