# Deployment guide: Render + Neon

**Status: prepared, not deployed.** `render.yaml` and this guide were written and checked locally in checkpoint C4.
Nothing has been created on Render or Neon, and no production migration has been run. The project owner creates the
cloud resources and enters every secret privately. The application must not be called production-ready until the
steps below have been carried out and the live checks in step 8 pass.

## 1. What gets deployed

| Piece | Where | Defined in |
|---|---|---|
| FastAPI backend (`food-intelligence-api`) | Render Web Service, Python 3.11.9, region Singapore | `render.yaml` |
| React/Vite frontend (`food-intelligence`) | Render Static Site, Node 24.19.0 | `render.yaml` |
| PostgreSQL | a **separate Neon project** used only for production | created by hand (step 2) |

**How the browser reaches the API:** the browser only talks to the static site. Its first rewrite rule forwards
`/api/*` to the backend (Render documents that a rewrite destination may be "a full, publicly accessible URL"). The
API is therefore same-origin:
- the CSP can say `connect-src 'self'`
- CORS isn't needed (`CORS_ORIGINS` is empty)
- the login cookies planned for C5 stay first-party. Separate `*.onrender.com` subdomains are different *sites*,
  because `onrender.com` is on the Public Suffix List, so direct cross-site cookies would be third-party and are
  blocked by many browsers.

The second rule (`/*` → `/index.html`) serves the single-page app. Render never rewrites a path that exists as a
file, so built assets are served directly.

**Three databases, never mixed:**

| Database | Used by | Where |
|---|---|---|
| `food_intelligence` | local development | your PC |
| `food_intelligence_test` | pytest only | your PC |
| Neon production database | the deployed app | Neon |

Production is filled **only** by migrations plus the checksum-verified USDA import (docs/DATA_SOURCES.md, "How
production is populated"). Never restore a local dump there: local databases contain `pending_review` recipes.

## 2. The Neon project (created in C7, 2026-10-14)

- **Project:** `food-intelligence` (id `sparkling-wind-68191442`), free plan, **AWS Asia Pacific 1 (Singapore)**, next
  to the Render region.
- **Branch and database:** branch `production`, PostgreSQL **18** (same major version as local development),
  database **`food_intelligence`**.
- **Services:** object storage, functions, AI gateway and Neon Auth are all off. The app has its own accounts and
  shares nothing with third parties.
- **Separate from everything else:** this project is separate from the account's other Neon project, which
  belongs to a different app and is not used.
- **Connection strings (Neon console → Connect, database `food_intelligence`):** there are two, both containing the
  password. Copy them yourself; they go **only** into the provisioning prompt (step 4) and Render's `DATABASE_URL`
  (step 5), never into a file, chat or issue.
  - **pooled** (host contains `-pooler`) → Render's `DATABASE_URL`
  - **direct** (host without `-pooler`) → the provisioning command in step 4

  The app accepts the `postgresql://…?sslmode=require` form Neon shows and switches to its psycopg driver itself.

## 3. Environment variables

| Variable | Service | Secret? | Value |
|---|---|---|---|
| `DATABASE_URL` | backend | **yes** (`sync: false`, entered in the Dashboard) | Neon *pooled* string, `postgresql+psycopg://…-pooler…?sslmode=require` |
| `ENVIRONMENT` | backend | no | `production` (also the default when unset) |
| `CORS_ORIGINS` | backend | no | empty (same-origin). If you ever call the API directly from another origin: its `https://` URL |
| `ALLOW_UNAPPROVED_RECIPE_SOURCES` | backend | no | `false`. The app refuses to start otherwise on Render |
| `TRUSTED_PROXY_HOPS` | backend | no | `1`; confirm in step 8 |
| `CSRF_TRUSTED_ORIGINS` | backend | no | the frontend's URL, e.g. `https://food-intelligence.onrender.com` (browsers send it as `Origin` on sign-in, favorites and meal-plan changes); **required** in production |
| `SESSION_TTL_HOURS` | backend | no | `336` (14 days) |
| `SESSION_COOKIE_SECURE` | backend | no | leave unset (automatically `Secure` in production; `false` is refused) |
| `LOG_FORMAT` / `LOG_LEVEL` | backend | no | `json` / `INFO` (`DEBUG` is refused) |
| `RATE_LIMIT_*`, `MAX_REQUEST_BODY_BYTES`, `MAX_URL_LENGTH` | backend | no | defaults (see `backend/.env.example`) |
| `GEMINI_API_KEY` | backend | **yes** (`sync: false`, entered in the Dashboard) | Google AI Studio key for AI recipe suggestions. Optional: without it the AI action answers "isn't set up" and everything else works |
| `GEMINI_MODEL` | backend | no | `gemini-3.5-flash-lite` (stable, free tier; checked 2026-10-15) |
| `MEALDB_API_KEY` | backend | no (test key) | leave unset: the default `1` is TheMealDB's test key for development and educational use. A supporter key would be secret |
| `PYTHON_VERSION` | backend | no | `3.11.9` (the version the project is tested with) |
| `NODE_VERSION` | frontend | no | `24.19.0` (package.json `engines`: `>=22.22.0 <25`) |
| `VITE_API_BASE_URL` | frontend | no | empty (same-origin). Values are built into public JavaScript: never put secrets in `VITE_*` |
| `MIGRATION_DATABASE_URL` | **not on Render** (free plan) | **yes** | Neon *direct* string, set only in your own shell for step 4 |
| `TEST_DATABASE_URL` | **never deployed** | — | the app refuses to start in production if it is set |

**The backend refuses to start in production** (with a message that names the setting, never its value) if:
- `DATABASE_URL` is missing or doesn't use TLS (`sslmode` must be `require`, `verify-ca` or `verify-full`)
- `DEBUG` is true or `LOG_LEVEL` is `DEBUG`
- `CORS_ORIGINS` is unset, `*`, `http://` or localhost
- `CSRF_TRUSTED_ORIGINS` is not set explicitly to `https://` frontend origins, or `SESSION_COOKIE_SECURE=false`
- `TEST_DATABASE_URL` is set
- unapproved recipe sources are enabled

## AI recipe suggestions and TheMealDB (2026-10-15)

**TheMealDB** needs no setup: the backend calls its free API with the test key `1`.
- **Terms:** the provider's terms describe that key as for development and educational use, and ask publicly
  released apps to use a production (supporter) key. This coursework demonstration relies on the educational use.
- **Wider release:** for anything beyond that, get a key at https://www.themealdb.com/api.php and set
  `MEALDB_API_KEY`.

**Gemini** (optional) needs a key:
1. **Create the key:** sign in at https://aistudio.google.com/apikey with a Google account and create an API key.
   Check in AI Studio that the project is on the **free tier**; adding billing moves it to paid usage.
2. **Keep it private:** don't paste it into chat, code, commits or `VITE_*` variables.
   - **Locally:** add `GEMINI_API_KEY=…` to `backend/.env` (git-ignored).
   - **On Render:** `food-intelligence-api` → **Environment** → add `GEMINI_API_KEY` with the key as its value. It's
     declared `sync: false` in `render.yaml`, so the Blueprint never contains it.
3. **Model:** `GEMINI_MODEL` is `gemini-3.5-flash-lite` by default. Change it only to another model listed with a
   free tier at https://ai.google.dev/gemini-api/docs/pricing.
4. **Deploy and check:** search the live site with ingredients that have few TheMealDB matches, press **Generate
   recipes with AI** once, and check the results are labelled AI-generated.
   - **Without a key:** the message is "AI recipe generation isn't set up on this server."
   - **Quota used up:** "The free AI quota is used up for now…"
5. **Your exact free limits:** they are shown in AI Studio (the rate-limit docs page lists none). Daily quotas reset
   at midnight Pacific time. The app allows at most 30 generations per hour for the whole service (and 5 per minute
   per client), so one person can't burn through the quota. Each generation is one Gemini request.

**What is sent and stored:** only the ingredient names are sent to Gemini. Google's pricing page says free-tier
content may be used to improve Google's products. Nothing generated, and nothing from TheMealDB, is stored.

**CSP:** the static site's `img-src` allows `https://www.themealdb.com` for recipe thumbnails. No other external
source is allowed, and the browser never contacts Gemini or TheMealDB directly: the backend does.

## 4. Provision the database before the backend's first deploy (owner, ~5 minutes)

Render runs a pre-deploy command for **paid** web services only. The Blueprint uses the **free** plan, so you
provision the database from your PC with one guarded command:

```powershell
cd backend
.\.venv\Scripts\python -m app.provision
```

What happens:
1. **Prompt:** it asks for the Neon **direct** connection string with hidden input and never prints it.
2. **Safety checks:** it refuses unless the host is a Neon direct endpoint (not `-pooler`), the database is
   `food_intelligence`, the URL requires TLS, the live connection is encrypted, and the database is empty or at a
   known revision of this project.
3. **Plan:** it shows the migration plan (`0001 -> 0002 -> 0003 -> 0004` on an empty database) and waits for you to
   type `PROVISION`.
4. **Work:** it applies the migrations, imports the checksum-verified USDA data and loads the ingredient catalogue
   (all additive/upserts; nothing is dropped or reset).
5. **Report:** it prints the revision, row counts and the golden-record check (all 12 must match). It imports **no
   recipes**.

Re-running it is safe. Optional, only if you accept CC BY-SA 4.0 for the reviewed Wikibooks recipes
(docs/SOURCE_REVIEW.md):

```powershell
.\.venv\Scripts\python -m app.provision wikibooks
```

This imports the 25 reviewed recipes (pending), shows the licence obligations, and publishes them **only** after
you type `I ACCEPT CC BY-SA 4.0` and your name, which is recorded as the verified permission review.

Notes:
- **Don't run the Mendeley importer.** It refuses non-local hosts anyway.
- **Recipes only after their permission review is `verified`** (docs/SOURCE_REVIEW.md). For Wikibooks use
  `python -m app.provision wikibooks` (above). Without it the public site shows no recipes, by design.
- **Local `.env` stays safe:** its `ENVIRONMENT=development` and `DATABASE_URL` are untouched. The importers and
  Alembic prefer `MIGRATION_DATABASE_URL` when it is set.
- **Readiness blocks un-migrated deploys:** the health check `/api/health/ready` answers 200 only when the
  database's Alembic revision equals the code's. A deploy against an un-migrated or outdated database fails its
  health check, and Render keeps the previous version.
- **On a paid plan:** uncomment `preDeployCommand: python -m alembic upgrade head` in `render.yaml`. Then add
  `MIGRATION_DATABASE_URL` (secret, `sync: false`) to the backend, so migrations run automatically and a failure
  cancels the deploy.

## 5. Create the services from the Blueprint (owner)

1. Render Dashboard → **New → Blueprint** → connect GitHub if asked, and choose `JyothikaP127/food_nutrition_optimizer`,
   branch `main`. Blueprint name: e.g. `food-intelligence`.
2. Render reads `render.yaml` and lists two services: `food-intelligence-api` (Python, free) and
   `food-intelligence` (static). It asks for `DATABASE_URL`, the only `sync: false` value: paste the Neon
   **pooled** string. Then apply.
3. Check both assigned URLs (names are global, so Render may add a suffix):
   - if the backend isn't `https://food-intelligence-api.onrender.com`, edit the `/api/*` rewrite destination;
   - if the frontend isn't `https://food-intelligence.onrender.com`, edit `CSRF_TRUSTED_ORIGINS`.

   Then commit and sync the Blueprint. A wrong `CSRF_TRUSTED_ORIGINS` makes every sign-in fail with
   "This request isn't allowed from this site." 
4. Both services have `autoDeployTrigger: off`: you deploy deliberately, after migrations.

## 6. Deploy the backend and verify readiness

1. Deploy `food-intelligence-api`.
2. `https://<backend>.onrender.com/api/health` → `{"status":"ok", "environment":"production", …}`
3. `https://<backend>.onrender.com/api/health/ready` → 200 with `"database":"ok"` and `"schema_revision":"0004"`.
   A 503 says which part failed (`not_configured`, `unavailable`, `not_migrated`, `outdated`) without any details.
4. `/api/docs` and `/api/openapi.json` → 404 (API docs are local-only).
5. The logs show one JSON object per line and no URLs, passwords, IP addresses or query strings.

## 7. Deploy the frontend

Deploy `food-intelligence`. The build runs `cd frontend && npm ci && npm run build` and publishes `frontend/dist`.

## 8. Verify the live application

| Check | Expected |
|---|---|
| Open `https://<frontend>.onrender.com/` and every page (Home, Find recipes, Nutrition explorer, Meal planner, Favorites, an unknown URL) | pages render; reloading a deep link (e.g. `/recipes`) works (SPA rewrite) |
| Nutrition explorer: search "lentils" | USDA foods listed, through `/api/*` on the **frontend's** origin |
| Browser devtools console | no Content-Security-Policy violations |
| Response headers of the page | `Content-Security-Policy`, `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Strict-Transport-Security` |
| Find recipes | no recipes yet: no recipe source is approved for publication (docs/DATA_SOURCES.md) |
| **Accounts** | create an account, sign in, sign out, delete the account; the session cookie is `HttpOnly; Secure; SameSite=Lax; Path=/api` (devtools → Application → Cookies) and `document.cookie` is empty |
| **Favorites / meal plan** | once a recipe source is approved: save a favorite, plan it with servings, reload, check that both persist; sign out and confirm the pages ask you to sign in |
| **Rewrite behaviour** (not verifiable locally) | API responses arrive through the rewrite with their status codes; check that the backend's security headers are present on `/api/health` |
| **`TRUSTED_PROXY_HOPS`** | the request logs record `forwarded_entries`, the *number* of X-Forwarded-For entries (never the addresses). **Don't** set `TRUSTED_PROXY_HOPS` from that count: on Render it differs between the frontend (6) and direct (3) paths, and no entry was shown to identify the visitor (see "Client addresses behind Render's proxies" below). The service-wide budgets protect the service instead |

## Deployed (C7, 2026-10-14)

| | |
|---|---|
| Frontend (static site) | https://food-intelligence-1ods.onrender.com (Render added the `-1ods` suffix) |
| Backend (web service) | https://food-intelligence-api.onrender.com |
| Database | Neon `food-intelligence`, Singapore, Postgres 18, revision `0004`, USDA data + catalogue imported |
| `CSRF_TRUSTED_ORIGINS` | `https://food-intelligence-1ods.onrender.com` (verified live; `render.yaml` updated to match) |
| Public recipes | 0: every recipe source is pending review (by design) |

### Client addresses behind Render's proxies, and the service-wide budgets
**Confirmed (2026-10-15):** per-visitor rate limits don't work on the frontend path.
- **The test:** 45 concurrent searches through the frontend, all sent within 52 ms, all returned 200 with the app's
  `x-request-id`. With one stable key, the 30/min search limit would have refused about 13 of them.
- **Ruled out:** multiple workers (one uvicorn process) and configuration overrides (no `RATE_LIMIT_*`,
  `WEB_CONCURRENCY`, `UVICORN_*` or `FORWARDED_ALLOW_IPS` variables). So the key itself, the last `X-Forwarded-For` entry with `TRUSTED_PROXY_HOPS=1`,
  changes between requests.
- **Correction:** an earlier C7 check (about 35 *sequential* searches) was reported as proving this. It couldn't:
  - at the observed 0.3–0.8 s per request, the bucket refills 0.5 tokens per second;
  - so even a stable key would first get a 429 only after about 36–50 requests.

**No trustworthy per-visitor address is available on the frontend path.**
- **Chain lengths differ:** `X-Forwarded-For` has 6 entries through the frontend and 3 directly, so no single
  `TRUSTED_PROXY_HOPS` fits both, and clients can add entries.
- **The edge headers don't match:** `CF-Connecting-IP` equals `True-Client-IP` on each path, but the value differs
  between the frontend and direct paths for the same visitor, so on at least one path it is not the visitor.
  Neither header is trusted.
- **Forged requests:** requests carrying both a forged `X-Forwarded-For` and `CF-Connecting-IP` got a 403 without the
  app's `x-request-id`, so most likely from an edge component rather than the app (inferred, not proven). Which
  component, and how each header is handled on its own, is unknown.
- **Documentation:** Render documents no client-address header or proxy addresses.
  - A Render staff reply (2021) says the first `X-Forwarded-For` entry is the client.
  - A 2024 user report says Render only appends to that header, so the first entry can be forged.

**What protects the service instead (C7):** service-wide budgets per endpoint group (`RATE_LIMIT_SERVICE_*`, see §9).
- **How they work:** they are shared by all clients and keyed on nothing a client sends, so rotating proxies and
  forged headers can't escape them.
- **Per-client limits:** still applied first, and still effective where the address is reliable (locally, or behind
  a single trusted proxy). On Render they are effectively inert.
- **Per-email login limit:** unchanged, still bounding guessing against one account.

**To revisit if Render documents a trusted client-address header:** use the temporary diagnostic
`LOG_CLIENT_IP_FINGERPRINTS=true` (default off). It logs salted, per-process fingerprints of the peer and of
`CF-Connecting-IP`, `True-Client-IP`, `X-Real-IP` and each `X-Forwarded-For` entry; never addresses. A source may be
trusted only if all of these hold:
- its fingerprint is the same across one visitor's requests on **both** paths;
- it differs for a second network;
- a forged value is shown to be overwritten.

Turn the diagnostic off afterwards.

## 9. Security measures and their limits

- **Rate limiting is in-process.** Every running backend process keeps its own counters in memory:
  - limits are **not shared** between instances or workers; N instances allow N × the configured rate
  - counters reset on every restart, deploy, and free-plan spin-down
  - acceptable for one free/starter instance; scaling out needs a shared store (e.g. Render Key Value/Redis)

  The limits are per client, **per endpoint group** (`/api/health*` is exempt):

  | Endpoint group | Limit |
  |---|---|
  | search | 30/min |
  | lookups | 120/min |
  | accounts (from C5) | 10/min |
  | AI recipe generation | 5/min |
  | everything else | 300/min |

  Clients are identified by a salted hash of their address (the salt is random per process), so no address is kept
  or logged.

  Every request must also fit a **service-wide budget** for its group, shared by all clients and independent of any
  address. These budgets are what work on Render (see "Client addresses behind Render's proxies"):

  | Endpoint group | Service-wide budget (`RATE_LIMIT_SERVICE_*`) |
  |---|---|
  | search | 240/min |
  | lookups | 1,200/min |
  | accounts | 60/min |
  | AI recipe generation | 30/hour |
  | everything else | 3,000/min |

  - **Order:** the per-client limit is checked first, so requests it refuses don't use up the shared budget.
  - **Trade-off:** one client that rotates addresses or arrives through Render's proxies can use up a group's budget.
    Everyone then gets mostly 429 for that group for as long as the flood lasts; the budget refills fully within a
    minute after it stops. That is preferred to unbounded database load and unbounded password guessing across
    accounts.
  - **Logs:** refusals are logged as `rate_limited` with the group and which limit applied (`client` or `service`),
    never an address. At most one such line per group and limit every 10 seconds, with `unlogged_since_last`
    counting the refusals in between, so a flood can't multiply log volume. Every request still has its own
    `request` line with status 429.
- **Request limits:** bodies over 64 KiB (declared or streamed) get 413, and URLs over 2,048 characters get 414.
  Query parameters are bounded per endpoint (at most 20 ingredients, 50 results per page, etc.).
- **Errors:**
  - unexpected errors return `{"detail": "Internal server error", "request_id": …}`
  - database failures return a generic 503
  - validation errors list the fields but never echo submitted values
  - details go only to the redacted logs, findable by `request_id`
- **Security headers:**
  - the API sends `default-src 'none'` CSP, `nosniff`, `DENY` framing, `no-referrer`, a restrictive
    `Permissions-Policy`, `Cross-Origin-Resource-Policy: same-origin`, `Cache-Control: no-store`, and HSTS when deployed
  - the static site's headers are set in `render.yaml` (Render applies them; FastAPI can't)
  - the site's CSP allows only its own scripts and `connect-src`, plus Google Fonts CSS/fonts. It has **no
    `unsafe-inline`**, which works because the build has no inline scripts or styles (tested in
    `tests/test_deployment_config.py`)
- **Log redaction** only covers the app's own log handler. A platform or tool that attaches another handler to
  Python logging would receive unredacted records. Production uses only the app's handler, and Uvicorn's access log
  is off.
- **Free-plan behaviour:**
  - the backend sleeps after 15 minutes without traffic and needs about a minute to wake
  - Neon's free compute also suspends
  - the first request after a quiet period is slow, and the readiness check may briefly report `unavailable`
- **Not yet verified on Render:** how the external rewrite forwards non-GET requests, request bodies, cookies
  (`Set-Cookie` back to the browser) and client addresses, and whether the site headers also apply to rewritten
  responses. **Accounts depend on this.** If sign-in fails only when deployed, check this first (step 8).
- **No custom domain** at this stage, so HSTS covers only the two `onrender.com` hosts (`includeSubDomains` is not
  set, deliberately).

## 10. How C4 was checked locally (2026-10-14)

- **Backend:** tests for production settings, CORS, headers, rate limits, size limits, safe errors, log redaction
  and `render.yaml` assumptions (`tests/test_config_and_safety.py`, `tests/test_security.py`,
  `tests/test_deployment_config.py`).
- **`render.yaml` schema:** validated against Render's published schema (`https://render.com/schema/render.yaml.json`).
  A deliberately broken copy was rejected.
- **Production-mode smoke test:** Uvicorn ran locally with `ENVIRONMENT=production` and the local *test* database
  URL plus `sslmode=require`. Local PostgreSQL has no TLS, so the database was correctly unreachable.
  - Unsafe configurations were refused at startup with value-free messages: no database, no TLS, `DEBUG`, `*` CORS,
    the unapproved-source override.
  - The running server sent HSTS and the security headers, and no `Server` header.
  - Readiness reported 503 `unavailable`; database-backed endpoints gave a generic 503; docs gave 404.
  - CORS answered only the configured origin.
  - The 4th search within a minute got 429 with `Retry-After`, and other clients were unaffected.
  - Oversized requests got 414 and 413; 422 responses didn't echo values.
  - All 29 log lines were JSON, with no password, client address or query string.
- **Browser check of the static-site headers:** a local stand-in served the production build with `render.yaml`'s
  headers and rewrite rules, proxying `/api/*` to a local development backend. In Chrome:
  - all pages rendered, and the Google fonts loaded
  - autocomplete and Nutrition Explorer worked through the proxy, with no CSP violations
  - framing was refused
  - an injected inline script, a third-party image and a third-party fetch were blocked, proving the policy is enforced

  Render's own handling of the rewrite can only be confirmed after deployment (step 8).
