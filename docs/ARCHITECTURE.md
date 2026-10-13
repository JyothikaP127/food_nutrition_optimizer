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
- **Schema (17 tables)**, see `docs/DATA_SOURCES.md` for data provenance:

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
- **Later phases** (designed, not built): `app_user`, `favorite (user, recipe)`, `meal_plan (user, week_start)`,
  `meal_plan_entry (date, slot breakfast|lunch|dinner|snacks, recipe_id or free text, servings)`, and a cached
  `recipe_nutrition` with coverage figures.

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
| `CORS_ORIGINS` | backend | Comma-separated browser origins allowed to call the API |
| `DATABASE_URL` | backend | App connection (secret). Neon: pooled string |
| `MIGRATION_DATABASE_URL` | backend | Migrations and imports (secret). Neon: direct string. Optional locally |
| `TEST_DATABASE_URL` | backend tests | Local `food_intelligence_test` only; never in production |
| `ENVIRONMENT` | backend | `development`, `test`, `staging` or `production`. **Defaults to `production` if unset** (fail safe) |
| `ALLOW_UNAPPROVED_RECIPE_SOURCES` | backend | Show `pending_review` recipes for local evaluation; rejected unless `ENVIRONMENT` is development or test, and **always rejected when `RENDER` is set** (any Render service) |
| `PANTRY_STAPLES` | backend | Comma-separated catalogue names never counted as missing in search (default `water,salt`; empty disables) |
| `VITE_API_BASE_URL` | frontend (build time) | API origin if not same-origin |
| `VITE_DEV_PROXY_TARGET` | frontend (dev only) | Where the dev server proxies `/api` |

## Deployment design (target: Phase 8)

The structure was chosen so that production differs from development only in configuration:

1. **Frontend**: `npm run build` → upload/serve `frontend/dist/` (Nginx, or a static host).
   Configure SPA fallback (`try_files $uri /index.html`) so client-side routes work.
2. **Backend**: run `uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers N`
   (or Gunicorn with Uvicorn workers) in a container or as a system service, with production env vars.
3. **Reverse proxy** on one domain: `/` → static frontend, `/api/` → backend. Same origin means no CORS,
   one TLS certificate, and it works the same on the internet or an intranet hostname.
4. **PostgreSQL**: a dedicated **Neon** project (`food-intelligence`), separate from every other project. The app
   uses the pooled string as `DATABASE_URL`, and Render's pre-deploy step runs `alembic upgrade head` with the
   direct string as `MIGRATION_DATABASE_URL`. USDA data is imported with the same checksum-verified importer.
   **Production is populated only by migrations + approved, verified imports, never by restoring a local
   database dump**, which could contain unapproved (e.g. Mendeley) recipe data. See `docs/DATA_SOURCES.md`.
   Free plan (verified 2026-10-13): 1 GB per project, scale-to-zero after 5 minutes. Not created yet.
5. **Secrets** are injected as environment variables by the host or container platform, never baked into images.

Planned artefacts: `backend/Dockerfile`, `frontend/Dockerfile` (multi-stage: Node build → Nginx),
`deploy/nginx.conf`, `docker-compose.yml`.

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
