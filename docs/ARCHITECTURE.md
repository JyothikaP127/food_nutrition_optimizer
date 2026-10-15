# Architecture: Food Intelligence

## Overview

```
                 Browser (React SPA)
                        │  HTTP: /  and  /api/*
                        ▼
 ┌──────────────────────────────────────────────┐
 │ Development: Vite dev server :5173            │
 │   - serves the React app with hot reload      │
 │   - proxies /api/* → FastAPI :8000            │
 │                                               │
 │ Production:  Reverse proxy (e.g. Nginx)       │
 │   - serves frontend/dist (static files)       │
 │   - proxies /api/* → FastAPI (Uvicorn)        │
 └──────────────────────────────────────────────┘
                        │
                        ▼
              FastAPI backend (Python)
                        │  SQLAlchemy (psycopg 3)
                        ▼
                   PostgreSQL
```

## Components

### Frontend (`frontend/`)
- **React 19 + TypeScript**, bundled by **Vite 8**.
- **Tailwind CSS v4** through the official `@tailwindcss/vite` plugin. With v4 there's no
  `tailwind.config.js` or PostCSS config; `src/index.css` contains `@import 'tailwindcss';`.
- **React Router 8** (data router, `createBrowserRouter`). The route table is in `src/router.tsx`. Every page
  renders inside `AppLayout` (skip link, sticky navbar, footer). Pages are lazy-loaded (`src/pages/lazyPages.ts`),
  so each page is its own small JS chunk, with a `Suspense` loading state. A route `errorElement` shows a
  recoverable error page inside the layout, and `path: '*'` shows the not-found page.
- **Structure:** `pages/` holds one component per route. `components/layout/` has the navbar, footer, logo and API status.
  `components/ui/` has the design-system primitives (Button/ButtonLink, Container, PageHeader, Chip, Icon,
  EmptyState/ErrorState/PageLoader/PreviewNotice). `components/` also has shared widgets (IngredientInput,
  ServingControl, NutritionPanel, SVG illustrations). `lib/` holds non-UI logic (API client, recipe-search URL
  encoding, nutrient metadata, week dates, class-name helpers).
- **Design system:** colour and font tokens are defined once with Tailwind v4 `@theme` in `src/index.css`
  (cream / herb green / paprika / saffron / warm "ink" neutrals; Fraunces display + Plus Jakarta Sans body,
  loaded from Google Fonts with system-font fallbacks). Shared class strings for buttons, cards and inputs
  are in `src/lib/styles.ts`.
- **State in the URL:** the recipe search (ingredients, cuisine, diets, max time, page) is encoded in query
  parameters, so searches are linkable and survive reloads, and back/forward move between result pages.
  After a search or page change started by the user, focus moves to the results region.
- **Ingredient autocomplete:** `IngredientInput` (Home and Find Recipes) follows the ARIA combobox pattern and
  suggests catalogue names and regional aliases from `/api/ingredients` (debounced). If the request fails,
  typing still works.
- **Data fetching:** all requests go through `src/lib/api.ts` (typed, user-safe error messages) and the
  `useApi` hook (aborts superseded requests and ignores their late answers, retry via `reload()`).
- **Tests:** Vitest + Testing Library in jsdom (`npm test`), configured in `vite.config.ts` (`test` block) with
  `src/test/setup.ts`. Tests use mocked API responses shaped like the backend contracts (`src/test/fixtures.ts`)
  and never call the network or use unapproved recipe data.
- **No fake data:** features that depend on later phases show a labelled `PreviewNotice`, `EmptyState` or "—"
  values instead of invented recipes or nutrition numbers.
- `src/lib/api.ts` is the single place that knows the API base URL. It reads `VITE_API_BASE_URL`
  (empty = same origin). All feature code should call the API through this module.
- Builds to static files in `frontend/dist/`, which any static web server can host.

### Backend (`backend/`)
- **FastAPI** app created by `create_app()` in `app/main.py` (factory pattern, which makes testing and
  configuration overrides easy).
- **All routes live under `/api`** (`API_PREFIX`). This lets one domain serve both the SPA and the API
  behind a reverse proxy without path clashes. API docs: `/api/docs`, schema: `/api/openapi.json`.
- `app/config.py` uses **pydantic-settings**: every setting comes from an environment variable
  or a git-ignored `.env` file. Nothing secret is in source code.
- Routers live in `app/api/` (one module per feature area). Planned additions:
  `app/models/` (SQLAlchemy), `app/schemas/` (Pydantic), `app/services/` (business logic),
  `app/db.py` (engine/session), `alembic/` (migrations).
- Served by **Uvicorn** (ASGI).

### Database
- **PostgreSQL 18**, accessed with SQLAlchemy 2.1 (typed ORM models in `app/models/`) and psycopg 3
  (`postgresql+psycopg://` URLs). Schema changes go through **Alembic** (`backend/alembic/`; revisions `0001` initial schema, `0002` precision widening).
- **Connections** (`app/db.py`, `app/config.py`):
  - `DATABASE_URL` is used by the running app. On Neon, use the **pooled** (`-pooler`) string. For pooled hosts,
    psycopg's automatic prepared statements are disabled as a PgBouncer precaution.
  - `MIGRATION_DATABASE_URL` is used by Alembic and bulk importers (falls back to `DATABASE_URL`). On Neon, use the
    **direct** string: Neon's docs say migrations must not run through PgBouncer transaction pooling.
  - `TEST_DATABASE_URL` is used only by pytest. It must be a local database named `food_intelligence_test`,
    different from the other two. Each test run migrates its own temporary schema and drops only that schema.
- **Local roles:** `backend/scripts/setup_local_db.sql` creates a non-superuser `food_intelligence_app` that owns
  `food_intelligence` and `food_intelligence_test`. The app never needs superuser rights.
- **Schema (22 tables since C6; 21 in C5, 17 before)**, see `docs/DATA_SOURCES.md` for data provenance:

```
data_source ──< data_source_release (version, file, size, sha256)
     │                 │
     ├──< food >───────┘ (source_food_id = FDC fdc_id)
     │      ├──< food_nutrient  (amount_per_100g, as published; missing = no row) >── nutrient (per FDC nutrient id)
     │      └──< food_portion   (household measure → gram_weight; unit only if unambiguous) >── unit
     │
     └──< recipe (source_recipe_id, source_url, attribution_text, publication_status, servings, times)
            ├──< recipe_instruction (step_number, text)
            ├──< recipe_ingredient  (original_text ALWAYS kept; quantity/quantity_max, unit, preparation,
            │                        parse_status; grams only with grams_method mass_unit|fdc_portion)
            │          >── ingredient ──< ingredient_alias
            │                    └──< ingredient_food_mapping (proposed|verified|rejected, rationale) >── food
            ├──< recipe_diet_tag (basis: source|derived) >── diet_tag
            ├── cuisine (self-parent: Kerala → South Indian → Indian)
            └── course
```

- **Integrity rules in the database:**
  - grams require a method, and `fdc_portion` requires a portion reference
  - quantity ranges must be valid
  - mass units have an exact gram factor; volume units never do
  - at most one *verified* food per ingredient
  - names are normalised
  - publication status is limited to approved / pending_review / excluded
- **Traceability for nutrition (Phase 4):** recipe_ingredient → ingredient → verified ingredient_food_mapping →
  food → food_nutrient → data_source_release. Only `verified` mappings will be used.
- **Source permissions (C6, migration `0004`):**
  - **`data_source.permission_status`:** unreviewed / pending / verified / rejected.
  - **`source_permission_review` (append-only):** decision, basis, licence, evidence *reference*, scope, attribution
    requirements, restrictions, reviewer and date.
  - **CHECK:** a recipe source can only be `approved` with a `verified` permission.
  - **Visibility:** recipe approved **and** source approved **and** permission verified.
  - **Tools:** reviews are made with `python -m app.sources`; recipes are imported by the Mendeley (local only) and
    Wikibooks importers, always as `pending_review`. See docs/SOURCE_REVIEW.md.
- **Accounts (C5, migration `0003`, additive):**

```
user_account (email normalised + unique, Argon2id password_hash, last_login_at)
     ├──< user_session (token_hash unique = SHA-256 of the cookie token, expires_at, revoked_at)
     ├──< favorite_recipe (unique per user+recipe) >── recipe
     └──< meal_plan_entry (plan_date, slot breakfast|lunch|dinner|snacks, recipe_id and/or note ≤80, servings 1–50;
                          unique per user+date+slot) >── recipe
```
  Deleting a user cascades to their sessions, favorites and plan entries. Recipes are never deleted through these
  tables; if one ever is, its favorites and plan entries go with it. Whether a referenced recipe may be **shown** is
  decided at read time by the publication rules, so a favorite or planned recipe whose source isn't published is
  never revealed. A "meal plan" is a user's entries in a date range; the planner shows one week.
- **Later:** a cached `recipe_nutrition` with coverage figures.

## API conventions
- JSON over HTTP, prefix `/api`, plural resource nouns (e.g. `/api/recipes`, `/api/ingredients`).
- Pydantic models define every request/response, so OpenAPI docs are generated automatically.
- `GET /api/health`: liveness check (no external dependencies); used by the frontend's status indicator.
- `GET /api/health/ready`: readiness check for deploy probes. Returns 200 only when the database answers and its
  `alembic_version` equals the newest migration shipped with the code; otherwise 503 with `database` set to
  `not_configured`, `unavailable`, `not_migrated` or `outdated`. No hosts, URLs or error text are ever returned.
  Database connections use a 10-second connect timeout.

### Recipe and nutrition API (Phase 3)
| Endpoint | Purpose |
|---|---|
| `GET /api/ingredients?q=` | Autocomplete over catalogue names and regional aliases; says whether verified nutrition exists |
| `GET /api/recipes/search?ingredient=...&cuisine=&course=&diet=&max_minutes=&limit=&offset=` | Ranked matches with matched/missing ingredients, unrecognised lines, coverage, and `public_recipe_count` |
| `GET /api/recipes/filters` | Cuisines, courses and diet tags that occur among **visible** recipes (no invented metadata) |
| `GET /api/recipes/{slug}` | Details, ingredient lines as written, steps, source attribution and licence |
| `GET /api/recipes/{slug}/nutrition?servings=` | Calories, protein, carbohydrates, fat, fibre with status/coverage/estimated flags and a per-line breakdown (grams, method and its USDA basis) |
| `GET /api/foods/search?q=`, `GET /api/foods/{id}/nutrition?grams=` | USDA foods for the Nutrition Explorer (approved sources only) |

### Accounts API (C5)

Write requests (POST/PUT/DELETE) need a trusted `Origin`; signed-in writes also need `X-CSRF-Token`.

| Endpoint | Purpose |
|---|---|
| `POST /api/auth/register` | `{email, password}` → always **202** with the same message (no account discovery); never signs in |
| `POST /api/auth/login` | sets the session cookie; returns `{email, csrf_token}`. Failures: always 401 "Email or password is incorrect." |
| `GET /api/auth/me` | `{email, csrf_token}` or 401 |
| `POST /api/auth/logout`, `/logout-everywhere` | revoke this session / delete all of the user's sessions |
| `POST /api/auth/delete-account` | `{password}`; deletes the account and everything it owns |
| `GET /api/me/favorites`, `PUT`/`DELETE /api/me/favorites/{slug}` | list (visible recipes only) / add (404 if not visible) / remove (always 204) |
| `GET /api/me/meal-plan?start=&end=` (≤31 days), `PUT`/`DELETE /api/me/meal-plan/{date}/{slot}`, `DELETE /api/me/meal-plan?start=&end=` | entries; body `{note?, recipe_slug?, servings?}`; a recipe no longer visible comes back as `recipe: null, recipe_unavailable: true` |

### Accounts: security design (`app/auth/`, `app/api/auth.py`, `app/api/me.py`)

- **Passwords:**
  - Argon2id (`argon2-cffi` defaults: 64 MiB, t=3, p=4); hashes are upgraded on login if parameters change.
  - 10–128 characters; not the email address, not a few repeated characters.
  - Unknown emails get the same hashing work (a dummy verify), so timing doesn't reveal accounts.
- **Emails:** NFKC, trimmed, lower-cased; a deliberately simple format check; at most 254 characters.
- **Sessions:**
  - **Token:** an opaque 256-bit random token in cookie `fi_session` (`HttpOnly`, `SameSite=Lax`, `Path=/api`,
    `Secure` when deployed). Only its SHA-256 hash is stored, so a database leak yields no usable session.
  - **Lifetime:** absolute, 14 days by default. Revocable by logout, logout-everywhere and account deletion.
  - **Login:** revokes any session the browser presented, then creates a new one (no fixation), and purges the
    user's expired and revoked sessions.
- **CSRF:**
  - **Per session:** state-changing requests by a signed-in user must send `X-CSRF-Token` =
    SHA-256(`"fi-csrf:"` + session token). Only the server can derive it, since the cookie is httpOnly.
  - **Delivery:** the frontend gets it from `/api/auth/me` (same-origin, `no-store`) and keeps it in React memory
    only; nothing is stored in localStorage or sessionStorage.
  - **Origin check:** every POST/PUT/PATCH/DELETE must come from the API's own origin or `CSRF_TRUSTED_ORIGINS`
    (`Origin`, else a same-site `Referer`, else refused). This also covers login and registration, which happen
    before a session exists.
- **Authorisation:**
  - Every `/api/me/*` query is filtered by the session's user id; no user id is ever accepted from the client.
  - Another user's data behaves exactly like missing data.
- **Rate limits:**
  - **Per client:** register, login and delete-account are in the strictest group (10/min per client).
  - **Per email:** an in-process limit of 10 attempts per 15 minutes per email (salted hash) slows guessing
    against one account. It can delay that account's logins but never locks it.
- **Logs:** `login_failed`, `login_succeeded` (user id only) and `account_deleted`; never emails, passwords,
  cookies or tokens (tested).
- **Frontend:**
  - **Auth state:** `AuthProvider` (`src/lib/auth.tsx`) holds `{email, csrf}` in memory and asks `/api/auth/me` on load.
  - **Pages:** `/sign-in` (only same-site `next` redirects), `/register` and `/account` (sign out, delete with
    password). Hiding account UI is convenience; the server is authoritative.
  - **Requests:** all go through `src/lib/api.ts` with `credentials: 'same-origin'`.

- **Visibility:** every recipe query goes through `app/recipes/visibility.py`. A recipe that isn't visible returns 404
  (it isn't revealed). Filters only describe visible recipes.
- **Linking** (`app/recipes/linking.py`, command `python -m app.importers.link_ingredients`): recipe lines get an
  `ingredient_id` only on an exact normalised match of the catalogue name or alias (whole text, text without
  parentheses, or a parenthetical). There's no fuzzy matching, and existing links are never changed.
- **Ranking** (`app/recipes/matching.py`): fewest missing, then most matched, then fewest unrecognised lines, then title.
  Every result returns its counts and coverage = matched / (matched + missing). Unrecognised lines never count as matched
  or missing. Only **required** lines count: a recipe never qualifies through an optional line alone, and a result with
  zero matched ingredients is never returned. Known limitation: a recipe with few recognisable lines can rank high when
  nothing is missing; the UI shows "n ingredients couldn't be compared".
- **Pantry staples** (`PANTRY_STAPLES`, default `water,salt`): catalogue ingredients assumed to be available. In search
  they are never missing and don't count as matched; they're returned as `assumed_staples`, and a staple alone never
  qualifies a recipe. Nutrition is unaffected: staple lines are calculated like any other line.
- **Input bounds:** at most 20 ingredients (80 characters each) and at most 10 diet filters (40 characters each) per
  search; violations return 422.
- **Nutrition** (`app/nutrition/calculator.py`, full method in `docs/NUTRITION_METHOD.md`): grams come only from a
  mass unit (exact), a USDA portion weight for the line's *verified* food and the same unit (cup/tbsp/tsp/fl oz, or a
  clove/sprig whose USDA portion is exactly that word), or another volume unit scaled from that food's volume portions
  when they all agree within 1% (both estimated; skipped if the portions disagree). Ranges, unsized counts, "to taste",
  and unlinked or unverified ingredients leave a nutrient **unknown, never 0**. The exception is a verified food whose
  value is exactly 0. Results are `complete`, `partial` (with coverage) or `unavailable`, flagged `estimated` when
  household measures were used; each line reports the `basis` of its grams. Negative carbohydrate-by-difference is
  treated as 0 in calculations. Hand-checked golden tests on real USDA records pin the rules down
  (`tests/test_golden_nutrition.py`).

## Configuration

| Variable | Where | Purpose |
|---|---|---|
| `APP_NAME`, `ENVIRONMENT`, `DEBUG` | backend | Basic app metadata/behaviour |
| `CORS_ORIGINS` | backend | Comma-separated browser origins allowed to call the API. Deployed: `https://` only, must be set explicitly (empty = same-origin) |
| `DATABASE_URL` | backend | App connection (secret). Neon: pooled string |
| `MIGRATION_DATABASE_URL` | backend | Migrations and imports (secret). Neon: direct string. Optional locally |
| `TEST_DATABASE_URL` | backend tests | Local `food_intelligence_test` only; never in production |
| `ENVIRONMENT` | backend | `development`, `test`, `staging` or `production`. **Defaults to `production` if unset** (fail safe) |
| `ALLOW_UNAPPROVED_RECIPE_SOURCES` | backend | Show `pending_review` recipes for local evaluation; rejected unless `ENVIRONMENT` is development or test, and **always rejected when `RENDER` is set** (any Render service) |
| `PANTRY_STAPLES` | backend | Comma-separated catalogue names never counted as missing in search (default `water,salt`; empty disables) |
| `RATE_LIMIT_ENABLED`, `RATE_LIMIT_SEARCH`/`_LOOKUP`/`_AUTH`/`_DEFAULT` | backend | In-process limits, e.g. `30/minute` |
| `TRUSTED_PROXY_HOPS` | backend | Proxies that append to X-Forwarded-For (0 locally, 1 on Render; confirm after deploy) |
| `MAX_REQUEST_BODY_BYTES`, `MAX_URL_LENGTH` | backend | Request size limits (413/414) |
| `LOG_FORMAT`, `LOG_LEVEL` | backend | `json` or `text`; `DEBUG` refused when deployed |
| `SESSION_TTL_HOURS`, `SESSION_COOKIE_SECURE` | backend | Session lifetime (default 14 days); cookie `Secure` is automatic when deployed (`false` refused) |
| `CSRF_TRUSTED_ORIGINS` | backend | Origins allowed to send write requests (local: Vite dev server; deployed: frontend `https://` URL, required) |
| `VITE_API_BASE_URL` | frontend (build time) | API origin if not same-origin |
| `VITE_DEV_PROXY_TARGET` | frontend (dev only) | Where the dev server proxies `/api` |

## Deployment design (prepared in C4; not deployed yet)

Full runbook: [DEPLOYMENT.md](DEPLOYMENT.md). Blueprint: `render.yaml`.

1. **Frontend**: Render Static Site. It builds `frontend/` with `npm ci && npm run build` (Node 24.19.0) and
   publishes `frontend/dist`. Its routes rewrite `/api/*` to the backend's URL, then `/*` to `/index.html` (SPA).
   The browser therefore talks to a single origin: no CORS, and first-party cookies for accounts (C5).
   Security headers (strict CSP without `unsafe-inline`, frame denial, HSTS…) are set in `render.yaml`.
2. **Backend**: Render Web Service (`rootDir: backend`, Python 3.11.9).
   - **Build:** `pip install -r requirements.txt -c constraints.txt` (exact tested versions).
   - **Start:** `uvicorn app.main:app` without its access log or `Server` header.
   - **Health check:** `/api/health/ready` (database reachable *and* schema at the expected revision).
3. **PostgreSQL**: a dedicated **Neon** project in the same region (Singapore).
   - **Connections:** the app uses the pooled string as `DATABASE_URL`, with TLS required. Migrations and the USDA
     import use the direct string as `MIGRATION_DATABASE_URL`.
   - **Running migrations:** on the free plan the owner runs them before a deploy, because Render's pre-deploy
     command is for paid plans; on a paid plan it can run as `preDeployCommand`.
   - **How production is filled:** only by migrations and approved, checksum-verified imports, **never by
     restoring a local dump**, which could contain unapproved (e.g. Mendeley) recipe data. See `docs/DATA_SOURCES.md`.
4. **Secrets** are entered in the Render Dashboard (`sync: false`), never in Git, `render.yaml` or `VITE_*` variables.

### Request handling and protection (`app/security.py`, `app/logging_config.py`, `app/main.py`)

Middleware order, outermost first:
1. **Hardening:** request id; one JSON log line per request (method, path, status, duration; no query, IP or
   headers); security headers on every response; unhandled exceptions become a generic JSON 500.
2. **CORS:** configured `https://` origins only, `GET`, `Accept`/`Content-Type`, no credentials yet. Empty when
   same-origin.
3. **Size limits:** 414 for URLs over 2,048 characters; 413 for bodies over 64 KiB, declared or streamed.
4. **Rate limits:** in-process token buckets per hashed client address and endpoint group, returning 429 with
   `Retry-After`.
   - **Groups:** search 30/min, lookups 120/min, accounts 10/min, others 300/min; health checks are exempt.
   - **Not shared:** counters aren't shared between instances and reset on restart (see DEPLOYMENT.md §9).
   - **Service-wide budgets (C7):** every group also has a budget shared by all clients and keyed on nothing they
     send (search 240/min, lookups 1,200/min, accounts 60/min, others 3,000/min). Behind Render's proxies no
     trustworthy per-visitor address exists on the frontend path, so these are what actually bound load there.

Exception handlers:
- **Validation errors** (422) list fields without echoing values.
- **Database errors** become a generic 503.
- **Logging:** both are logged through a formatter that redacts database URLs, passwords, hosts and
  `password=`/`token=`-style pairs.

**Deployed environments fail fast:** staging and production refuse to start without a TLS `DATABASE_URL`, with
`DEBUG`, without explicit `https://` CORS origins, with `TEST_DATABASE_URL` set, or with unapproved sources enabled.
The error names the setting and never its value. API docs (`/api/docs`) exist only in development and test.

## Key decisions

| # | Decision | Reason |
|---|---|---|
| D1 | Monorepo with `frontend/` and `backend/` side by side | One place for code, docs and session records; each half can still be deployed independently |
| D2 | All API routes under `/api` | Clean reverse-proxy routing; SPA and API can share a domain |
| D3 | Vite dev proxy instead of hard-coded `http://localhost:8000` in the frontend | Same relative URLs in dev and prod; no CORS needed locally |
| D4 | Tailwind v4 via `@tailwindcss/vite` | Officially supported setup for current Tailwind with Vite; no PostCSS/config files to keep in sync |
| D5 | pydantic-settings for config; `.env.example` committed, `.env` ignored | 12-factor config; secrets never in code or Git |
| D6 | Backend app factory (`create_app`) | Easy testing and per-environment configuration |
| D7 | SQLAlchemy 2 + psycopg 3 for PostgreSQL | Mature, well-documented, type-friendly; Alembic for migrations |
| D8 | Backend venv in `backend/.venv`, commands call `.venv\Scripts\python` directly | Works on Windows without changing PowerShell execution policy |
| D9 | React Router 8 data router; the only new frontend dependency in Phase 1 | Standard routing for React; error elements, scroll restoration, URL search params. Requires Node 22.22+ |
| D10 | Hand-written SVG icons and illustrations instead of icon libraries or stock photos | No extra dependencies, no licensing or hot-linking risk, works offline and on an intranet |
| D11 | Recipe search state lives in the URL query string | Shareable/bookmarkable searches; Home can hand off ingredients with a plain link; back button works |
| D12 | Placeholder content is always labelled (`PreviewNotice`, "Layout example", "—") | Never present invented recipes or nutrition values as real |
| D13 | No chatbot code or placeholder in this repo | A shared chatbot is developed separately for three projects and integrated later |
| D14 | Desktop nav from 1024 px (`lg`); menu button below | At 768 px the five links didn't fit on one line (found in testing) |
| D15 | Separate app / migration / test database URLs | Neon needs pooled vs direct connections; tests must never reach real data |
| D16 | Nutrients stored per FDC nutrient id, per 100 g, exactly as published; selection rules live in code | Energy methods differ by up to 25.8%; FDC sugar ids mean different things per dataset; negative carb-by-difference values exist |
| D17 | Grams derived only by `mass_unit` (exact factor) or `fdc_portion` (published gram weight for a verified food) | No guessed densities; every gram value is explainable |
| D18 | Every source and recipe has a publication status; public queries go through `app/recipes/visibility.py` | The Mendeley dataset's rights are unresolved and must stay out of production |
| D19 | Production database: a new, separate Neon project `food-intelligence`; Render backend env vars | Isolation from the user's other projects and their credentials |
| D20 | Nutrient amounts in unscaled `NUMERIC`; unit factors `NUMERIC(24,15)` (migration `0002`) | Foundation Foods publishes up to 8 decimals; exact unit definitions need 11 |
| D21 | USDA archive SHA-256 values pinned and checked before import; opt-out only via `--allow-unverified-checksum` (recorded as `-unverified`) | A swapped or corrupted file must never silently replace verified data |
| D22 | Production filled only by migrations + approved importers, never from a local dump | Local databases may hold unapproved recipe data |
| D23 | Ingredient→food mappings come from a reviewed catalogue in code (`app/ingredient_catalog.py`) with pinned FDC descriptions; uncertain ones stay unresolved | Mappings are reviewable in Git, re-loadable, and can't silently point at the wrong food |
| D24 | Nutrition is computed on request from stored data (no cached table yet) | Always consistent with the current catalogue and mappings; cache later if needed |
| D25 | Missing data is never zero; values are complete / partial (lower bound) / unavailable, plus an `estimated` flag | Users must not mistake partial or estimated numbers for verified totals |
| D26 | Unpublished recipes return 404 everywhere | Rights-restricted content isn't exposed, not even its title |
| D27 | Favorites and meal plans stay client-side until user accounts exist (scheduled for checkpoint C5) | No user/auth tables yet; persisting without accounts would need a redesign |
| D28 | `ENVIRONMENT` defaults to `production`; the unapproved-source override is refused on Render | A deployment that forgets its configuration must fail safe, never expose unapproved recipes |
| D29 | Pantry staples (water, salt) are a configurable search-only rule | Common recipe lines shouldn't count as missing; nutrition must stay unchanged |
| D30 | (C3, refines D17) A volume unit without its own USDA portion is scaled from the food's published volume portions only if they imply the same density within 1%; clove/sprig counts use a USDA portion with exactly that word. Grams from these are computed, not stored | Still only published weights for the same food; disagreement (e.g. ground vs whole, chopped vs sliced) means no value |
| D31 | (C3) Catalogue mappings found by the assistant are loaded as `proposed` and need the owner's approval before they become `verified` | Nutrition must rest on reviewed matches; proposals can still be measured with `python -m app.evaluation --include-proposed` |
| D32 | (C4) Render static site rewrites `/api/*` to the backend (same origin) instead of cross-origin API calls | `*.onrender.com` subdomains are different sites, so cross-origin cookies would be third-party; same-origin also allows `connect-src 'self'` and no CORS |
| D33 | (C4) Free plan; migrations run by the owner before deploys; readiness check gates deploys | Render's pre-deploy command is documented for paid services only; a deploy against an un-migrated database fails its health check instead of serving errors |
| D34 | (C4) In-process rate limiting, documented as per-process | One instance today; a shared store (Key Value/Redis) would add a paid service and is only needed when scaling out |
| D35 | (C4) Ruff for lint only (no `ruff format`), applied migrations exempt from style rules | Avoid repository-wide reformatting; applied migrations are historical records |
| D36 | (C5) Server-side sessions (opaque token, hash at rest) instead of JWTs | Instant revocation (logout, deletion) and nothing decodable in the browser |
| D37 | (C5) CSRF token derived from the session token + Origin check on every write | No extra stored secret; Origin check also protects login/registration (no session yet) |
| D38 | (C5) Registration always answers 202 and never signs in | Doesn't reveal whether an email is registered; the user signs in next |
| D39 | (C5) Recipes referenced by public slug, visibility re-checked on every read and write | Unpublished (e.g. Mendeley) recipes can't be saved, planned or revealed through favorites or plans |
| D40 | (C5) Meal plan = entries per (user, date, slot) rather than a separate plan table | Matches the weekly planner UI; any date range is a "plan"; simpler ownership checks |
| D41 | (C6) Public visibility also requires a recorded, verified permission review; enforced in the query AND by a CHECK constraint | Publication can't happen by accident (importer, manual SQL slip) and every approval is traceable |
| D42 | (C6) Reviews are append-only and store only an evidence *reference* | Auditable history; private correspondence never enters Git, the database, logs or the frontend |
| D43 | (C6) Wikibooks import in two stages: pinned snapshot (network) → import (offline) | Reproducible imports tied to exact revisions; attribution can always link the revision used |
| D44 | (C6) Pages with imported text or licence notices are skipped rather than auto-attributed | The extra attribution they need can't be determined reliably by a program |
| D46 | (C8) TheMealDB and Gemini through the backend, never stored | Real existing recipes without a rights review of our own (live, credited, linked back); AI suggestions only on an explicit click, labelled, validated, rate-limited per client and per service. Keys stay server-side; the publication gate for our own collection is unchanged |
| D45 | (C7) Service-wide rate budgets instead of trusting an unproven forwarded header | On Render no header was shown to identify the visitor (6 vs 3 forwarded entries; CF-Connecting-IP differs by path). A budget keyed on nothing the client sends can't be forged; the cost is that one abuser can limit everyone in a group while its flood lasts (refilled within a minute after) |
