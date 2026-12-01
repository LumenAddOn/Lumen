// POST /api/order (no body) -> {"order": id, "url": Every.org donate URL}

import { getConfig } from "../_lib/config.js";
import { randomId } from "../_lib/crypto.js";
import { cleanup } from "../_lib/db.js";
import { buildDonateUrl } from "../_lib/everyorg.js";
import { crossSiteRejection, error, json, methodNotAllowed, rateLimit } from "../_lib/http.js";
import { createOrder } from "../_lib/orders.js";

export async function onRequest(context) {
  const { request, env } = context;
  if (request.method !== "POST") return methodNotAllowed(["POST"]);
  const rejected = crossSiteRejection(request);
  if (rejected) return rejected;
  if (Number(request.headers.get("Content-Length") || "0") > 2048) return error(413, "Request is too large.");

  const limited = await rateLimit(env, request, "order", 20, 60 * 60);
  if (limited) return limited;

  const config = getConfig(env, request);
  const id = randomId();
  await createOrder(env, id);
  // Now and then, delete expired orders and counters (D1 has no TTLs).
  if (Math.random() < 0.02) context.waitUntil(cleanup(env).catch((err) => console.error("cleanup failed:", err && err.message)));
  return json({ order: id, url: buildDonateUrl(config, id, env) });
}
