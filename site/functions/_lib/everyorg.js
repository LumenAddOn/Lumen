// Every.org integration: builds the donate link and reads Every.org's donation webhook.
//
// The site never handles money. Visitors donate on every.org, Every.org pays the charity,
// and (in "webhook" mode) Every.org tells us about the donation so we can unlock the download.

/* ==========================================================================================
 * EVERY.ORG-SPECIFIC NAMES: CHECK EVERY LINE OF THIS BLOCK AGAINST https://docs.every.org
 * BEFORE LAUNCH.
 *
 * These were written without access to Every.org's documentation. Every Every.org-specific
 * URL, query parameter and webhook field name used anywhere in this backend lives here, so
 * fixing a name is a one-line change. Things to confirm:
 *   1. The donate link shape: base URL, the "#/donate" fragment, and whether parameters go
 *      in the query string (before "#") or after the fragment ("#/donate?...").
 *      Switch PARAM_PLACEMENT below if they go after the fragment.
 *   2. Each parameter name (amount, min_value, frequency, success_url, exit_url,
 *      partner_donation_id, partner_metadata, webhook_token).
 *   3. The webhook: how it is enabled for your account (it usually has to be requested from
 *      Every.org's partner team), the JSON field names, and whether amounts are in dollars
 *      (assumed: "3.00" or 3) or cents. If they are in cents, set AMOUNT_IN_CENTS = true.
 *   4. The recipient field (assumed toNonprofit.slug). A donation unlocks a download ONLY if
 *      the webhook names EVERYORG_SLUG as the recipient: otherwise someone could edit the
 *      donate link to give $3 to another nonprofit and still get the download. If the real
 *      payload has no recipient slug at all, nothing will unlock until this is fixed (the
 *      safe failure: your test donation in README step 7 shows it at once).
 *   5. Status and currency fields: if present, the status must be a final "succeeded" value
 *      (SUCCESS_STATUSES) and the currency must be USD. If Every.org only sends webhooks for
 *      completed donations and includes no status, that's fine: a missing status is accepted.
 *   6. The charge id field (assumed chargeId): used so each donation is counted once.
 *   7. Whether Every.org signs its webhooks (e.g. an HMAC header). If it does, verify that
 *      signature in api/everyorg/[secret].js; today authenticity rests on the secret URL path.
 *
 * webhook_token is NOT a secret: it is part of the donate link every visitor receives, and it
 * only tells Every.org which partner's webhook to call. It is never used to authenticate.
 * ========================================================================================== */
export const EVERYORG = {
  BASE_URL: "https://www.every.org/", // + <slug>
  DONATE_FRAGMENT: "#/donate",
  PARAM_PLACEMENT: "query", // "query" -> /<slug>?a=b#/donate   |   "fragment" -> /<slug>#/donate?a=b

  PARAMS: {
    amount: "amount", // suggested amount, dollars
    minValue: "min_value", // minimum the donor can choose, dollars
    frequency: "frequency", // value below
    successUrl: "success_url", // where Every.org sends the donor after a donation
    exitUrl: "exit_url", // where Every.org sends the donor if they leave the flow
    partnerDonationId: "partner_donation_id", // our order id, echoed back in the webhook
    partnerMetadata: "partner_metadata", // base64(JSON {"order": id}), echoed back in the webhook
    webhookToken: "webhook_token", // only sent when EVERYORG_WEBHOOK_TOKEN is set (public routing value)
  },
  FREQUENCY_ONCE: "ONCE",

  // Webhook field spellings we accept (first match wins). Fields are also looked up inside a
  // top-level "data" or "donation" object in case the payload is wrapped.
  WEBHOOK: {
    orderIdFields: ["partnerDonationId", "partner_donation_id"],
    metadataFields: ["partnerMetadata", "partner_metadata"], // object or base64 JSON string, key "order"
    amountFields: ["amount", "netAmount", "donationAmount", "net_amount", "donation_amount"],
    // Dotted paths look inside nested objects. The value must equal EVERYORG_SLUG (any case).
    recipientFields: ["toNonprofit.slug", "to_nonprofit.slug", "nonprofit.slug", "nonprofitSlug", "nonprofit_slug"],
    statusFields: ["status", "donationStatus", "donation_status", "paymentStatus", "payment_status"],
    currencyFields: ["currency", "currencyCode", "currency_code", "amount.currency"],
    chargeIdFields: ["chargeId", "charge_id"],
    wrappers: ["data", "donation"],
  },
  // Accepted values of a status field, compared in lower case. Anything else is ignored.
  SUCCESS_STATUSES: ["succeeded", "success", "successful", "completed", "complete", "paid", "captured"],
  CURRENCY: "USD",
  AMOUNT_IN_CENTS: false,
};
/* ========================================================================================== */

import { MAX_DONATION_USD } from "./config.js";

function b64encodeJson(obj) {
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  let bin = "";
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin);
}

function b64decodeJson(str) {
  try {
    const norm = str.trim().replace(/-/g, "+").replace(/_/g, "/");
    const bin = atob(norm + "===".slice((norm.length + 3) % 4));
    const bytes = Uint8Array.from(bin, (c) => c.charCodeAt(0));
    return JSON.parse(new TextDecoder().decode(bytes));
  } catch {
    return null;
  }
}

// Builds the Every.org donate URL for one order.
export function buildDonateUrl(config, orderId, env = {}) {
  const P = EVERYORG.PARAMS;
  const params = new URLSearchParams();
  const amount = config.price.toFixed(2).replace(/\.00$/, "");
  params.set(P.amount, amount);
  params.set(P.minValue, amount);
  params.set(P.frequency, EVERYORG.FREQUENCY_ONCE);
  params.set(P.successUrl, `${config.siteUrl}/thanks.html?order=${encodeURIComponent(orderId)}`);
  params.set(P.exitUrl, `${config.siteUrl}/#get`);
  params.set(P.partnerDonationId, orderId);
  params.set(P.partnerMetadata, b64encodeJson({ order: orderId }));
  if (env.EVERYORG_WEBHOOK_TOKEN) params.set(P.webhookToken, env.EVERYORG_WEBHOOK_TOKEN);

  const base = EVERYORG.BASE_URL + encodeURIComponent(config.charity.slug);
  return EVERYORG.PARAM_PLACEMENT === "fragment"
    ? `${base}${EVERYORG.DONATE_FRAGMENT}?${params}`
    : `${base}?${params}${EVERYORG.DONATE_FRAGMENT}`;
}

const own = (obj, k) => obj && typeof obj === "object" && Object.prototype.hasOwnProperty.call(obj, k);

function pick(objects, fields) {
  for (const obj of objects) {
    for (const f of fields) {
      let v = obj;
      for (const part of f.split(".")) v = own(v, part) ? v[part] : undefined;
      if (v !== null && v !== undefined) return v;
    }
  }
  return undefined;
}

const shortString = (v, max = 128) =>
  (typeof v === "string" || typeof v === "number") && String(v).trim() && String(v).length <= max ? String(v).trim() : null;

function parseAmount(value) {
  let n;
  if (typeof value === "number") n = value;
  else if (typeof value === "string" && /^\s*\$?\d{1,9}(\.\d{1,4})?\s*$/.test(value)) n = Number(value.replace("$", ""));
  else if (value && typeof value === "object") return parseAmount(value.value ?? value.amount);
  else return null;
  if (!Number.isFinite(n) || n < 0) return null;
  const dollars = EVERYORG.AMOUNT_IN_CENTS ? n / 100 : n;
  return dollars <= MAX_DONATION_USD ? dollars : null;
}

// Reads the fields we care about from an Every.org webhook payload. Returns
// { orderId, amount, recipient, currency, status, chargeId }: strings or null (amount: number|null).
export function parseWebhook(payload) {
  const W = EVERYORG.WEBHOOK;
  const layers = [payload];
  for (const w of W.wrappers) {
    if (payload[w] && typeof payload[w] === "object" && !Array.isArray(payload[w])) layers.push(payload[w]);
  }

  let orderId = pick(layers, W.orderIdFields);
  if (typeof orderId !== "string" || !orderId) {
    let meta = pick(layers, W.metadataFields);
    if (typeof meta === "string") meta = b64decodeJson(meta) ?? (() => { try { return JSON.parse(meta); } catch { return null; } })();
    orderId = meta && typeof meta === "object" && typeof meta.order === "string" ? meta.order : null;
  }

  const lower = (v) => (shortString(v) ?? null)?.toLowerCase() ?? null;
  return {
    orderId: typeof orderId === "string" ? orderId.trim() : null,
    amount: parseAmount(pick(layers, W.amountFields)),
    recipient: lower(pick(layers, W.recipientFields)),
    currency: lower(pick(layers, W.currencyFields)),
    status: lower(pick(layers, W.statusFields)),
    chargeId: shortString(pick(layers, W.chargeIdFields)),
  };
}

// Why a parsed webhook must not unlock anything, or null if it may.
export function rejectReason(parsed, config) {
  if (parsed.recipient !== config.charity.slug.toLowerCase()) return "not a donation to the configured charity";
  if (parsed.currency !== null && parsed.currency !== EVERYORG.CURRENCY.toLowerCase()) return "not in USD";
  if (parsed.status !== null && !EVERYORG.SUCCESS_STATUSES.includes(parsed.status)) return "donation not completed";
  if (parsed.amount === null || parsed.amount < config.price - 0.01) return "amount too low";
  return null;
}
