// GET /api/config -> public settings the page needs (price, charity, verification mode;
// in free mode also "download", the link the Get Lumen button uses).

import { getConfig } from "../_lib/config.js";
import { json, methodNotAllowed } from "../_lib/http.js";

export async function onRequest({ request, env }) {
  if (request.method !== "GET" && request.method !== "HEAD") return methodNotAllowed(["GET"]);
  const c = getConfig(env, request);
  const body = {
    price: c.price,
    currency: c.currency,
    charity: c.charity,
    mode: c.mode,
    stats: c.mode === "webhook",
  };
  if (c.mode === "free") body.download = "/download";
  return json(body);
}
