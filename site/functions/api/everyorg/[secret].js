// POST /api/everyorg/<WEBHOOK_PATH_SECRET>: Every.org's donation webhook.
//
// Authenticity rests on the secret path segment, which must equal WEBHOOK_PATH_SECRET
// (constant-time; at least 32 characters). EVERYORG_WEBHOOK_TOKEN is not checked here: it
// is in every visitor's donate link, so it proves nothing. Any other path, method or a
// missing/short secret answers 404, so the endpoint can't be discovered.
//
// A donation unlocks the order only if it went to EVERYORG_SLUG, in USD, is complete (when
// a status is given) and is at least the price (see rejectReason in _lib/everyorg.js).
// A well-formed, authentic call always gets 200 (so Every.org doesn't retry forever), even
// when the donation doesn't unlock anything. Replays are idempotent: each donation (by
// Every.org charge id, or by order when there is none) is counted once.

import { getConfig, MIN_WEBHOOK_SECRET_LENGTH } from "../../_lib/config.js";
import { safeEqual } from "../../_lib/crypto.js";
import { parseWebhook, rejectReason } from "../../_lib/everyorg.js";
import { error, json, readJson } from "../../_lib/http.js";
import { getOrder, isOrderId, recordWebhookDonation } from "../../_lib/orders.js";

const WEBHOOK_MAX_BYTES = 16 * 1024; // donation payloads carry donor and charity details

export async function onRequest({ request, env, params }) {
  const expected = env.WEBHOOK_PATH_SECRET;
  const given = typeof params.secret === "string" ? params.secret : "";
  const pathOk =
    typeof expected === "string" && expected.length >= MIN_WEBHOOK_SECRET_LENGTH && (await safeEqual(given, expected));
  if (!pathOk || request.method !== "POST") return error(404, "Not found.");

  const payload = await readJson(request, WEBHOOK_MAX_BYTES);
  const parsed = parseWebhook(payload);

  if (!isOrderId(parsed.orderId)) return json({ ok: true, result: "ignored: no Lumen order id" });
  const config = getConfig(env, request);
  const reason = rejectReason(parsed, config);
  if (reason) return json({ ok: true, result: `ignored: ${reason}` });

  const order = await getOrder(env, parsed.orderId);
  if (!order) return json({ ok: true, result: "ignored: unknown or expired order" });

  const donationId = parsed.chargeId ? `charge:${parsed.chargeId}` : `order:${parsed.orderId}`;
  const cents = Math.round(parsed.amount * 100);
  const counted = await recordWebhookDonation(env, parsed.orderId, donationId, cents);
  return json({ ok: true, result: counted ? "paid" : "already recorded" });
}
