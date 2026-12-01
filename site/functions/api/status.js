// GET /api/status?order=<id> -> {"status": "pending"|"paid"|"expired"} (+ "download" when paid)
//
// VERIFY_MODE="honor": with no webhook to confirm donations, an order is marked paid the
// first time it is polled at least 20 seconds after it was created. That is an honour
// system: anyone patient enough can get the file without donating. It exists so the site
// can launch before Every.org's webhook is set up. Stats are not counted in this mode.
//
// VERIFY_MODE="webhook": only an order confirmed by the webhook counts as paid, so an order
// marked paid by an honour-mode deployment sharing the database (an old deployment or a
// preview) unlocks nothing here.
//
// A paid order can make at most MAX_TOKENS_PER_ORDER download links in all (the thanks page
// asks for one per visit); after that it answers "expired", so a shared thanks-page URL
// can't hand out copies for three days.

import { getConfig, HONOR_DELAY_MS, MAX_TOKENS_PER_ORDER } from "../_lib/config.js";
import { bump } from "../_lib/db.js";
import { error, json, memoryRateLimit, methodNotAllowed } from "../_lib/http.js";
import { getOrder, isOrderId, markPaidHonor } from "../_lib/orders.js";
import { downloadPath, issueToken } from "../_lib/tokens.js";

export async function onRequest({ request, env }) {
  if (request.method !== "GET") return methodNotAllowed(["GET"]);
  const limited = memoryRateLimit(request, "status", 120, 60);
  if (limited) return limited;

  const id = new URL(request.url).searchParams.get("order");
  if (!isOrderId(id)) return error(400, "That order number isn't valid.");

  const order = await getOrder(env, id);
  if (!order) return json({ status: "expired" });

  const mode = getConfig(env, request).mode;
  let paid = mode === "honor" ? order.status === "paid" : order.status === "paid" && order.via === "webhook";
  if (!paid && mode === "honor" && Date.now() - order.created >= HONOR_DELAY_MS) {
    await markPaidHonor(env, id);
    paid = true;
  }
  if (!paid) return json({ status: "pending" });

  const ttl = Math.max(60, Math.ceil((order.expires - Date.now()) / 1000));
  if ((await bump(env, `tok:${id}`, MAX_TOKENS_PER_ORDER, ttl)) === null) return json({ status: "expired" });
  return json({ status: "paid", download: downloadPath(await issueToken(env, `order:${id}`)) });
}
