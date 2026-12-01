// GET /api/stats -> {"donations": n, "dollars": x}: verified (webhook) donations only.
// Cached in memory for ~60 s per isolate, so the numbers can lag by a minute.

import { getConfig } from "../_lib/config.js";
import { json, methodNotAllowed } from "../_lib/http.js";
import { donationStats } from "../_lib/orders.js";

let cached = null; // { at, body }

export async function onRequest({ request, env }) {
  if (request.method !== "GET" && request.method !== "HEAD") return methodNotAllowed(["GET"]);
  if (getConfig(env, request).mode === "honor") return json({ donations: 0, dollars: 0 });
  // STATS_CACHE_SECONDS exists for the tests (0 = no cache); leave it unset in production.
  const secs = Number.parseInt(env.STATS_CACHE_SECONDS ?? "60", 10);
  const cacheMs = (Number.isInteger(secs) && secs >= 0 && secs <= 3600 ? secs : 60) * 1000;
  if (!cached || Date.now() - cached.at >= cacheMs) {
    const { donations, cents } = await donationStats(env);
    cached = { at: Date.now(), body: { donations: Math.max(0, donations), dollars: Math.max(0, cents) / 100 } };
  }
  return json(cached.body);
}
