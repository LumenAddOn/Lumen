// Storage in Cloudflare D1 (binding LUMEN_DB): orders, counters and verified donations.
//
// Why D1 and not KV: KV is eventually consistent and its free plan allows 1,000 writes a
// day, so KV counters could be beaten with bursts of parallel requests (rate limits,
// single-use promo codes) and the daily write quota could be used up on purpose. D1 is
// SQLite: every counter update below is one atomic statement, and the free plan allows
// 100,000 rows written a day.
//
// The tables are created on first use (CREATE TABLE IF NOT EXISTS), so there is no
// migration step. D1 has no TTLs: rows carry an `expires` time (ms) and are ignored once
// it has passed; cleanup() deletes them now and then.

const SCHEMA = [
  `CREATE TABLE IF NOT EXISTS orders (
     id TEXT PRIMARY KEY, status TEXT NOT NULL, created INTEGER NOT NULL,
     paid_at INTEGER, via TEXT, expires INTEGER NOT NULL) WITHOUT ROWID`,
  `CREATE TABLE IF NOT EXISTS counters (
     key TEXT PRIMARY KEY, n INTEGER NOT NULL, expires INTEGER) WITHOUT ROWID`,
  `CREATE TABLE IF NOT EXISTS donations (
     id TEXT PRIMARY KEY, order_id TEXT NOT NULL, cents INTEGER NOT NULL, at INTEGER NOT NULL) WITHOUT ROWID`,
];

let schemaReady = null; // one per isolate

export function database(env) {
  if (!env.LUMEN_DB) throw new Error("LUMEN_DB binding is missing");
  return env.LUMEN_DB;
}

export async function ensureSchema(env) {
  const db = database(env);
  if (!schemaReady) {
    schemaReady = db.batch(SCHEMA.map((sql) => db.prepare(sql))).catch((err) => {
      schemaReady = null;
      throw err;
    });
  }
  await schemaReady;
}

// Atomically adds 1 to a counter unless it has already reached `max` (0 = no maximum).
// Returns the new count, or null when the counter was already at `max` (nothing written).
// `ttlSeconds` (optional) sets when a new counter stops mattering, for cleanup.
export async function bump(env, key, max, ttlSeconds = 0) {
  const expires = ttlSeconds ? Date.now() + ttlSeconds * 1000 : null;
  const row = await database(env)
    .prepare(
      `INSERT INTO counters (key, n, expires) VALUES (?1, 1, ?2)
       ON CONFLICT(key) DO UPDATE SET n = n + 1 WHERE ?3 = 0 OR n < ?3
       RETURNING n`
    )
    .bind(key, expires, max)
    .first();
  return row ? Number(row.n) : null;
}

// Gives back one use (e.g. a download that failed upstream).
export async function unbump(env, key) {
  await database(env).prepare("UPDATE counters SET n = n - 1 WHERE key = ?1 AND n > 0").bind(key).run();
}

// Deletes expired orders and counters. Called occasionally (see api/order.js).
export async function cleanup(env) {
  const now = Date.now();
  const db = database(env);
  await db.batch([
    db.prepare("DELETE FROM orders WHERE expires < ?1").bind(now),
    db.prepare("DELETE FROM counters WHERE expires IS NOT NULL AND expires < ?1").bind(now),
  ]);
}
