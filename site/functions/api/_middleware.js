// Runs before every /api/* function: turns thrown errors into small JSON responses
// (never leaking details or secrets) and makes sure every API response carries the
// security headers, including the router's own 404/405 responses.

import { ensureSchema } from "../_lib/db.js";
import { error, HttpError, SECURITY_HEADERS } from "../_lib/http.js";

export async function onRequest(context) {
  let response;
  try {
    await ensureSchema(context.env);
    response = await context.next();
  } catch (err) {
    if (err instanceof HttpError) return error(err.status, err.message);
    // Log only the message (no request data, never codes or secrets).
    console.error("api error:", err && err.message ? err.message : String(err));
    return error(500, "Something went wrong. Please try again.");
  }
  const headers = new Headers(response.headers);
  for (const [k, v] of Object.entries(SECURITY_HEADERS)) if (!headers.has(k)) headers.set(k, v);
  headers.delete("Access-Control-Allow-Origin");
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}
