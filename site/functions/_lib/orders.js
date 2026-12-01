// Orders and verified donations, stored in D1 (see db.js).
//   orders     id, status "pending"|"paid", created ms, paid_at ms, via "webhook"|"honor", expires ms (3 days)
//   donations  one row per verified (webhook) donation: id = Every.org charge id (or "order:<id>"
//              when the webhook has none), order_id, cents. Stats are computed from this table,
//              so a replayed webhook can never be counted twice.

import { ID_RE } from "./crypto.js";
import { ORDER_TTL_SECONDS } from "./config.js";
import { database } from "./db.js";

export function isOrderId(id) {
  return typeof id === "string" && ID_RE.test(id);
}

export async function createOrder(env, id) {
  const now = Date.now();
  await database(env)
    .prepare("INSERT INTO orders (id, status, created, paid_at, via, expires) VALUES (?1, 'pending', ?2, NULL, NULL, ?3)")
    .bind(id, now, now + ORDER_TTL_SECONDS * 1000)
    .run();
}

// Returns {status, created, paidAt, via, expires} or null if unknown or expired.
export async function getOrder(env, id) {
  if (!isOrderId(id)) return null;
  return database(env)
    .prepare("SELECT status, created, paid_at AS paidAt, via, expires FROM orders WHERE id = ?1 AND expires > ?2")
    .bind(id, Date.now())
    .first();
}

// Marks an order paid. A webhook confirmation always wins over an honour-mode one.
function markPaidStatement(env, id, via) {
  const now = Date.now();
  return database(env)
    .prepare(
      `UPDATE orders SET status = 'paid', paid_at = COALESCE(paid_at, ?2),
         via = CASE WHEN via = 'webhook' THEN via ELSE ?3 END
       WHERE id = ?1 AND expires > ?2`
    )
    .bind(id, now, via);
}

export async function markPaidHonor(env, id) {
  await markPaidStatement(env, id, "honor").run();
}

// Webhook: marks the order paid and records the donation, in one transaction.
// Returns true if this donation is new (counted), false if it was already recorded.
export async function recordWebhookDonation(env, orderId, donationId, cents) {
  const db = database(env);
  const [, inserted] = await db.batch([
    markPaidStatement(env, orderId, "webhook"),
    db
      .prepare("INSERT OR IGNORE INTO donations (id, order_id, cents, at) VALUES (?1, ?2, ?3, ?4)")
      .bind(donationId, orderId, cents, Date.now()),
  ]);
  return (inserted?.meta?.changes ?? 0) > 0;
}

export async function donationStats(env) {
  const row = await database(env).prepare("SELECT COUNT(*) AS n, COALESCE(SUM(cents), 0) AS cents FROM donations").first();
  return { donations: Number(row?.n) || 0, cents: Number(row?.cents) || 0 };
}
