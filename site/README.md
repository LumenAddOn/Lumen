# Lumen website

The official site for Lumen (Anki, with AI built in: one add-on that does it all): one **Cloudflare Pages** project with static pages and a small backend (Pages Functions).

The site starts in **free mode**: **Get Lumen** downloads the latest GitHub release, with no donation, no database and no secrets to set up. See [Quick start: free mode](#quick-start-free-mode).

Later you can turn on **donations**: getting Lumen from the site then takes either a **$3 donation to a charity through [Every.org](https://www.every.org)** or a **promo code**. The money goes straight from the donor to the charity through Every.org; this site never sees card details or holds funds. Lumen is still free, MIT-licensed software: its source code and GitHub releases stay public. See [Turning donations on](#turning-donations-on).

```
site/
├── public/             static site: HTML, CSS, JS, images (built separately)
├── functions/          backend (Cloudflare Pages Functions, plain ES modules, no dependencies)
│   ├── _lib/           shared code: config, crypto, tokens, orders, D1 storage, HTTP helpers
│   │   └── everyorg.js every Every.org-specific URL and field name, in one block
│   ├── api/            /api/config, /api/order, /api/status, /api/redeem, /api/stats
│   │   └── everyorg/[secret].js   Every.org donation webhook
│   └── download.js     /download?t=…  streams lumen.ankiaddon from the latest GitHub release
├── tools/promo.mjs     make and manage promo codes
├── tests/api.test.mjs  end-to-end tests against `wrangler pages dev`
├── wrangler.toml       project config: [vars] and the D1 binding
└── .dev.vars.example   template for local secrets (copy to .dev.vars, which is gitignored)
```

## How it works

**Free mode** (`VERIFY_MODE = "free"`, the default): **Get Lumen** opens a sheet with a **Download Lumen** button. It points at `/download`, which redirects to `https://github.com/<GITHUB_REPO>/releases/latest/download/lumen.ankiaddon`, so the download is always the newest release. `/api/config` answers `"mode":"free"`; every other `/api` path is a 404, and the thanks page just leads back to the download. The donation copy on the page (the Give back section, the donation questions, the price) stays hidden.

**With donations on** (`"webhook"` or `"honor"`):

1. The visitor clicks **Get Lumen**. The page calls `POST /api/order` and gets an order id and an Every.org donate link that carries the order id.
2. They donate on every.org. Every.org sends them back to `/thanks.html?order=<id>`.
3. **Webhook mode** (default): Every.org calls `POST /api/everyorg/<WEBHOOK_PATH_SECRET>` about the donation. The order is marked paid and the donation counted in the stats only if the donation went to **your** charity (`EVERYORG_SLUG`), is in USD, is complete (when the webhook gives a status), is at least the price, and the order exists. Each donation is counted once, however often the webhook is replayed.
4. The thanks page polls `GET /api/status?order=<id>`. Once the order is paid, it gets a download link `/download?t=<token>`. One order can make up to 10 links in all (one per visit to the thanks page), so a shared thanks-page URL stops working after that.
5. `/download` checks the signed token (valid 1 hour, up to 5 downloads) and streams `lumen.ankiaddon` from `https://github.com/<GITHUB_REPO>/releases/latest/download/lumen.ankiaddon`.

A promo code skips the donation: `POST /api/redeem {"code": "…"}` returns a download link straight away.

**Honour mode** (`VERIFY_MODE = "honor"`): use this only if the Every.org webhook isn't available to you yet. With no way to confirm donations, an order counts as paid the first time the thanks page checks it at least 20 seconds after it was created. Anyone patient enough (or any script) can skip donating, and `/api/config` says `"mode":"honor"` publicly. The stats stay at zero and `/api/config` reports `"stats": false` so the page hides them. Keep it to a short launch window and follow [Leaving honour mode](#leaving-honour-mode) afterwards.

Webhook-mode deployments ignore orders that only an honour-mode deployment marked paid, and download links are signed with a key derived from both `TOKEN_SECRET` and `VERIFY_MODE`, so links made in honour mode never work in webhook mode.

### API

| Method and path | Answer |
|---|---|
| `GET /api/config` | `{"price":3,"currency":"USD","charity":{"name","url","slug"},"mode":"webhook"\|"honor"\|"free","stats":true\|false}`, plus `"download":"/download"` in free mode |
| `POST /api/order` (no body) | `200 {"order","url"}` · `429 {"error"}` |
| `GET /api/status?order=<id>` | `{"status":"pending"\|"paid"\|"expired"}`, plus `"download"` when paid (`"expired"` too once a paid order has made 10 links) · `400` bad id · `429` |
| `POST /api/redeem` `{"code"}` | `200 {"download"}` · `400 {"error":"That code isn't valid."}` · `429 {"error":"Too many tries. Try again in a few minutes."}` · `413` over 2 KB · `415` not JSON |
| `GET /download` (free mode) | `302` to the latest release's `lumen.ankiaddon`; no token needed |
| `GET /download?t=<token>` | the file (`Content-Disposition: attachment; filename="lumen.ankiaddon"`) · `410` friendly page if expired, used up or invalid · `502` page if GitHub is down (doesn't use up the link). `HEAD` checks the link and returns the same headers without the file or using up a download. |
| `POST /api/everyorg/<secret>` | Every.org's webhook. `200` for any well-formed call to the right secret path (`"result"` says whether it unlocked anything) · `404` wrong secret or method · `400` bad JSON |
| `GET /api/stats` | `{"donations":n,"dollars":x}`: verified webhook donations only, cached about 60 s |

Every API response has `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. There are no CORS headers, and `POST` requests from other origins are refused (403).

## Quick start: free mode

All you need is a Cloudflare account (the free plan works). Nothing to install, no database, no secrets.

1. In the Cloudflare dashboard: *Workers & Pages → Create → Pages → Connect to Git* (it may say *Import an existing Git repository*). Let Cloudflare's GitHub app see the Lumen repository and pick it.
2. Set **Project name** `lumen-site`, **Production branch** `main`, **Framework preset** None, **Build command** empty, **Build output directory** `public`, and under *Root directory (advanced)* `site`. Then **Save and Deploy**.
3. After a minute the site is live at `https://lumen-site.pages.dev` (or the name Cloudflare gives you if that one is taken). Every push to `main` redeploys it.

The download button always gives the newest GitHub release, so publishing a release is all it takes to update it.

## Turning donations on

Follow the steps below, set `VERIFY_MODE` to `"webhook"` (or `"honor"` for a short while, see above), uncomment the `[[d1_databases]]` block, and push. If the site is already connected to Git, skip the *Create the Pages project* step.

You need a Cloudflare account (the free plan works) and Node.js 18 or newer for `npx wrangler`. Run the commands below from the `site/` folder.

### 1. Log in and create the D1 database

```sh
npx wrangler login
npx wrangler d1 create lumen-site
```

Copy the `database_id` it prints into `wrangler.toml` under `[[d1_databases]]` (replace `REPLACE_WITH_YOUR_D1_DATABASE_ID`) and uncomment that block. The tables are created automatically the first time the site uses the database; there is no migration to run.

(Recommended: also run `npx wrangler d1 create lumen-site-preview` and uncomment the `[env.preview]` block in `wrangler.toml`, so preview deployments of other branches get their own database. See [Preview deployments](#preview-deployments).)

### 2. Fill in `wrangler.toml`

| Variable | What to put |
|---|---|
| `SITE_URL` | Leave empty (the default) and Every.org returns donors to whatever address they are on. Set it (no trailing slash) only to force one address, and then **check it is really yours**: if the `lumen-site` project name was taken, Cloudflare gives you a different `*.pages.dev` name, and donors (with their order ids) would be sent to someone else's site. |
| `GITHUB_REPO` | `owner/repo` of Lumen on GitHub. Its latest release must have `lumen.ankiaddon` attached (the release workflow does this). |
| `PRICE_USD` | The donation, in dollars (`"3"`). It is both the suggested and the minimum amount. |
| `CHARITY_NAME`, `CHARITY_URL` | Shown on the site. |
| `EVERYORG_SLUG` | The charity's Every.org slug: the last part of `https://www.every.org/<slug>`. |
| `VERIFY_MODE` | `"free"` (no donations), `"webhook"` or `"honor"` (see above). Unset means `"webhook"`. |

Keep `name = "lumen-site"` or change it; it is the Pages project name used by the commands below.

### 3. Create the Pages project

**With Git (deploys on every push).** In the Cloudflare dashboard: *Workers & Pages → Create → Pages → Connect to Git*, pick the Lumen repository, then set:

- **Project name:** the `name` from `wrangler.toml` (`lumen-site`)
- **Production branch:** `main`
- **Framework preset:** None
- **Build command:** leave empty
- **Build output directory:** `public`
- **Root directory (advanced):** `site`

Cloudflare reads `site/wrangler.toml` (vars and the D1 binding) and `site/functions` automatically.

**Or upload from your computer:**

```sh
npx wrangler pages project create lumen-site --production-branch main
npx wrangler pages deploy
```

### 4. Set the secrets

Generate long random values, one per secret:

```sh
openssl rand -hex 24      # 48 random characters; or:
node -e "console.log(require('crypto').randomBytes(24).toString('hex'))"
```

Then set each one. `wrangler` asks you to paste the value:

```sh
npx wrangler pages secret put TOKEN_SECRET --project-name lumen-site          # 32+ random characters, signs download links
npx wrangler pages secret put WEBHOOK_PATH_SECRET --project-name lumen-site   # 32+ random URL-safe characters (shorter is refused)
npx wrangler pages secret put PROMO_CODES --project-name lumen-site           # JSON from tools/promo.mjs; use {} for none
npx wrangler pages secret put EVERYORG_WEBHOOK_TOKEN --project-name lumen-site  # optional, see step 5 (not actually secret)
```

You can also set them in the dashboard: *your project → Settings → Variables and Secrets → Add → type Secret*. Set them for **Production only**; leave the Preview environment without `TOKEN_SECRET`, so preview deployments can't make download links. Secrets and variables take effect on the **next deployment**, so redeploy afterwards (push a commit, *Deployments → Retry deployment*, or `npx wrangler pages deploy`).

`WEBHOOK_PATH_SECRET` is the webhook's only protection: anyone who knows it can mark orders paid and add to the public total. Use a random value, never a word, and keep the full webhook URL out of screenshots, tickets and shared logs (Cloudflare's request logs show it).

Rotating `TOKEN_SECRET` immediately invalidates download links that are still open; that's harmless (people can get a new one from their thanks page or by redeeming again). Rotating `WEBHOOK_PATH_SECRET` means giving Every.org the new URL.

### 5. Set up Every.org

1. Find the charity on every.org and note its slug (`EVERYORG_SLUG`).
2. **Check `functions/_lib/everyorg.js` against [docs.every.org](https://docs.every.org).** It was written without access to Every.org's documentation, so every Every.org-specific name (donate link shape, query parameters, webhook fields, dollars vs cents) sits in one commented block at the top for you to confirm. Fixing a name is a one-line change. After changing it, update the URL assertions in `tests/api.test.mjs` and rerun the tests.
3. Ask Every.org for donation webhooks (partner webhooks are usually set up by Every.org's team on request) and give them this URL:

   ```
   https://<your site>/api/everyorg/<WEBHOOK_PATH_SECRET>
   ```

   If they issue a webhook token, save it as `EVERYORG_WEBHOOK_TOKEN`. It is added to donate links as `webhook_token` so Every.org knows to call your webhook. It is **not** a secret and proves nothing (every visitor receives it in their donate link), so the site doesn't use it to check webhooks; the secret path does that. If Every.org offers signed webhooks (a signature header), add a check for it in `functions/api/everyorg/[secret].js`.
4. Until the webhook works, either keep the site in webhook mode (donations can't unlock downloads yet, so share promo codes instead) or switch to `VERIFY_MODE = "honor"` for a short while (then see [Leaving honour mode](#leaving-honour-mode)).

### 6. Custom domain (optional)

*Your project → Custom domains → Set up a domain.* Then change `SITE_URL` to the new address and redeploy.

### 7. Check it works

```sh
curl https://<your site>/api/config
curl -X POST https://<your site>/api/order        # open the "url" it returns: it should show the charity's donate form at $3
```

Make a real $3 donation, confirm the thanks page unlocks the download, and that `/api/stats` counts it (within about a minute). If the thanks page keeps waiting, the webhook's `result` explains why (for example `ignored: not a donation to the configured charity` means the recipient field name in `everyorg.js` needs fixing); you can see it under *your project → Functions → Real-time logs*.

### 8. Rate-limit rule (recommended)

The site limits requests per IP in D1, which stops casual abuse. A Cloudflare rule stops floods before they reach the site at all (and before they use up the free plan's D1 writes). With a custom domain: *your domain → Security → WAF → Rate limiting rules → Create rule*, matching `URI Path` `starts with` `/api/` and `Request Method` `equals` `POST`, for example 20 requests per 10 seconds per IP, action *Block*. (Rules apply to custom domains, not to `*.pages.dev`.)

### Leaving honour mode

Every Cloudflare Pages deployment stays reachable at its own `<hash>.lumen-site.pages.dev` address with the settings it was deployed with. When you switch from `"honor"` to `"webhook"`:

1. Deploy with `VERIFY_MODE = "webhook"`.
2. *Your project → Deployments*: open each deployment made in honour mode and choose **Delete deployment**.
3. Rotate `TOKEN_SECRET` (set a new value and redeploy) for good measure.

The current code already ignores honour-mode orders and links in webhook mode, but old deployments of older code don't know that, so delete them.

### Preview deployments

Pushes to branches other than production get preview deployments at their own addresses. To keep them away from production data, give them their own database (the commented `[env.preview]` block in `wrangler.toml`) and don't give the Preview environment a `TOKEN_SECRET`. To keep previews private altogether: *your project → Settings → General → Enable access policy* (Cloudflare Access).

## Promo codes

Codes are stored only as SHA-256 hashes in the `PROMO_CODES` secret, mapped to how many times each can be used (`0` = unlimited). Use counts are kept in D1 (`promo:<hash>:used`) and updated atomically, so a 1-use code works exactly once even if many people try it at the same moment. Codes are matched ignoring case and surrounding spaces.

```sh
node tools/promo.mjs gen --uses 100             # best: makes a random 12-character code, prints it once, adds it
node tools/promo.mjs add SUMMER25 --uses 100    # add your own code (8+ characters), or change its limit
node tools/promo.mjs add --uses 0               # same, typing the code at a hidden prompt (unlimited uses)
node tools/promo.mjs remove SUMMER25
node tools/promo.mjs list                       # hashes and limits (the codes themselves can't be shown)
node tools/promo.mjs print | npx wrangler pages secret put PROMO_CODES --project-name lumen-site
```

The tool keeps the current list in `site/promo-codes.json` (gitignored), or reads it from `--file <path>` or from stdin. After each change it prints the new JSON and the exact `wrangler` command. Redeploy for the change to take effect.

Word-like codes (`FRIENDS`, `LUMEN2026`) can be guessed, even with the 10-tries-per-15-minutes limit, by someone with many IP addresses; random codes from `gen` can't. A code typed on the command line ends up in your shell history; `gen` and the hidden prompt avoid that. A used-up code gets the same "That code isn't valid." answer as a wrong one, by design.

## Local development

```sh
cp .dev.vars.example .dev.vars                   # local secrets, gitignored
npx wrangler pages dev                           # http://localhost:8788 with a local D1
```

Every.org can't reach your computer, so test the webhook by posting to it yourself:

```sh
curl -X POST http://localhost:8788/api/everyorg/<WEBHOOK_PATH_SECRET from .dev.vars> \
  -H 'Content-Type: application/json' \
  -d '{"partnerDonationId":"<order id>","amount":"3.00","toNonprofit":{"slug":"your-charity-slug"}}'
```

## Tests

```sh
npm i --no-save wrangler                         # wrangler isn't a repo dependency
node --test tests/api.test.mjs
```

The suite starts everything itself: a local stand-in for GitHub (through the test-only `ASSET_URL` variable, which is ignored unless the request is to localhost), and two `wrangler pages dev` servers (webhook and honour mode) in temporary folders with a fresh local D1. It writes nothing into the repo. It covers the config, order creation and the Every.org URL, the webhook (wrong secret, recipient/currency/status checks, low and absurd amounts, field spellings, idempotent and parallel replays, per-donation counting), status and download tokens, the 10-links-per-order cap, streaming, HEAD, expiry, the 5-download limit (also under parallel requests), a GitHub outage, honour-mode links on a webhook deployment, promo codes (valid, invalid, used up, raced, bad input), the rate limits (also in a burst) and honour mode. It takes about 30 seconds, mostly honour mode's 20-second wait.

## Limits and caveats

- **Limits:** `/api/order` 20 per hour, `/api/redeem` 10 per 15 minutes, `/api/status` 120 per minute, per IP address (IPv6 per /64). The order and redeem limits, the 5-downloads-per-link limit, the 10-links-per-order cap and promo-code limits are exact: each is one atomic D1 statement.
- **The `/api/status` limit is kept in memory** per Cloudflare isolate, so it is only a light brake. The thanks page polls every 2 seconds and a database write per poll would add up; what a paid order can get out of it is capped at 10 links instead.
- **D1 free plan:** 100,000 rows written and 5 million read a day. One purchase costs about 6 writes (order, rate limit, webhook, link, download), a wrong promo code 1. A determined flood from many IPs could still use up the day's writes; the [rate-limit rule](#8-rate-limit-rule-recommended) stops that, and Workers Paid ($5/month) raises the limits a lot.
- **Honour mode can't verify anything.** Use it only as a stopgap, then [leave it properly](#leaving-honour-mode).
- **Webhook checks depend on Every.org's field names**, which must be confirmed against their docs (step 5). Until the recipient field is right, donations won't unlock anything (the safe failure).
- **Stats** count each verified donation once (by Every.org charge id), are cached for about a minute, and ignore amounts over $100,000 as bogus.
- **Lumen stays free and open source.** With donations on, the donation step is a friendly default, not DRM: the same add-on is on GitHub under the MIT license.
- **The page is written for free mode first.** With donations on, the donation copy appears once `/api/config` answers (a moment after the page loads).
- Donations to the charity are made on every.org under Every.org's terms; refunds and receipts are handled by Every.org.
