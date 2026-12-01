// GET /api/config -> public settings the page needs (price, charity, verification mode).

import { getConfig } from "../_lib/config.js";
import { json, methodNotAllowed } from "../_lib/http.js";

export async function onRequest({ request, env }) {
  if (request.method !== "GET" && request.method !== "HEAD") return methodNotAllowed(["GET"]);
  const c = getConfig(env, request);
  return json({
    price: c.price,
    currency: c.currency,
    charity: c.charity,
    mode: c.mode,
    stats: c.mode === "webhook",
  });
}
