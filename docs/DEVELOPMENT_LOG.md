# Development Log

A running record of each development session: what was done, decisions taken, problems hit and
what comes next. **Read the latest entry at the start of a session** to resume where we left off.

Each session's full Claude Code transcript is archived in `sessions/YYYY-MM-DD/`
(`transcript.md` + `transcript.html`). See `sessions/README.md`.

---

## Session 1: 2026-10-13: Project foundation (Phase 0)

**Goal:** Set up the project foundation only, with no product features.

### Done
- Checked the project folder. It was empty, so no existing files were touched.
- Created the structure: `frontend/`, `backend/`, `docs/`, `tests/`, `sessions/`, `scripts/`.
- **Frontend:** scaffolded with `create-vite` (react-ts template): React 19.3, TypeScript 6.0, Vite 8.3.
  Added Tailwind CSS 4.3 through `@tailwindcss/vite` (no PostCSS or tailwind config needed).
  Replaced the template demo with a minimal landing page that calls `GET /api/health` and shows
  connected/error status. API base URL is centralised in `src/lib/api.ts`.
- **Vite dev proxy:** `/api/*` → `http://localhost:8000` (overridable with `VITE_DEV_PROXY_TARGET`).
- **Backend:** Python 3.11 venv in `backend/.venv`; FastAPI app factory, settings via pydantic-settings,
  CORS configured from `CORS_ORIGINS`, `GET /api/health`, Swagger UI at `/api/docs`.
  Installed SQLAlchemy 2.1 + psycopg 3.3 ahead of Phase 2 (not used yet). Versions: FastAPI 0.143,
  Uvicorn 0.54, Pydantic 2.14, pydantic-settings 2.15, pytest 9.1.
- **Tests:** `backend/tests/test_health.py` (health payload, CORS header for the dev origin, 404 for unknown routes).
- `.gitignore` files (root, frontend, backend) and `.env.example` files (frontend, backend). No secrets in code.
- Initialised Git (branch `main`). No commit made yet; the user will make the first commit.
- README, `docs/PROJECT_PLAN.md`, `docs/ARCHITECTURE.md`, this log, `sessions/README.md`, `tests/README.md`.
- `scripts/transcript_to_html.py`: converts a `/export` transcript into a standalone HTML page with
  sequentially numbered turns and responses collapsed by default (tested on a sample transcript).
- `.vscode/settings.json` points VS Code's Python interpreter and test runner at `backend/.venv`.

### Verification
- `npm run build`: passed (type-check + production build; Tailwind CSS emitted).
- `npm run lint`: passed, no warnings.
- `pytest`: 3 passed, no warnings (FastAPI 0.143, Starlette TestClient on `httpx2`).
- Live check: Uvicorn on :8000 and Vite on :5173 both running. `GET :8000/api/health` and
  `GET :5173/api/health` (through the proxy) both returned
  `{"status":"ok","service":"Food Intelligence API","version":"0.1.0","environment":"development"}`;
  `/api/docs` returned 200.

### Problems / notes
- The project sits inside **OneDrive**. `npm install` and `pip install` were very slow (several minutes),
  because OneDrive syncs every file in `node_modules/` and `.venv/`. Consider moving the project to a
  non-synced folder (e.g. `C:\dev\food-intelligence`) and using Git/GitHub for backup instead.
- Starlette warned that `httpx` is deprecated for its TestClient, so `requirements-dev.txt` now uses `httpx2`.
- PostgreSQL isn't installed on this machine yet. It's needed from Phase 2.
- The Windows `py` launcher defaults to Python 3.7 on this machine. Always use `python` (3.11.9) or the venv's python.

### Next session
- Make the first Git commit (and optionally create a GitHub repository).
- Start **Phase 1** (app shell, routing, frontend tests, linting/CI). Install PostgreSQL in preparation for Phase 2.
- At session end: export the transcript and convert it to HTML (see `sessions/README.md`).

---

## Session 2: 2026-10-13: Pre-Phase 1 verification

**Goal:** Verify the project state before starting the layout and navigation work. No new features.

### Checks (all passed)
- Backend: `pytest` 3/3 passed; `pip check` found no broken requirements.
- Frontend: `npm run build`, `npm run lint` and `tsc -b` passed; `package-lock.json` matches the installed `node_modules`.
- Live smoke test: `/api/health` returned ok both directly (:8000) and through the Vite proxy (:5173);
  `/api/docs` returned 200; CORS header present for `http://localhost:5173`.
- Git: branch `main`, no commits, nothing staged. A dry-run `git add .` lists 38 files: source, config
  templates and docs only. No `.env`, `.venv`, `node_modules`, `dist` or cache files. The only
  credential-like string is the placeholder `change-me` in `backend/.env.example`.

### Problems found
- Git `user.name` isn't configured (only `user.email` is), so the first commit would fail. The user
  has to set it themselves.
- This log said "React 19.2". npm installed 19.3.0 (allowed by `^19.2.8`), so the log is corrected.

### Next
- Set Git `user.name`, make the first commit, then start Phase 1 (layout and navigation).

---

## Session 3: 2026-10-13: Phase 1, frontend layout, navigation and pages

**Goal:** Build the website's layout, navigation and page structures with a polished food/nutrition look.
No chatbot, authentication, recipe matching, nutrition calculations, persistence or external APIs.

### Done
- **Routing:** React Router 8.4 (the only new dependency). `createBrowserRouter` in `src/router.tsx`.
  Pages are lazy-loaded (`src/pages/lazyPages.ts`) with a Suspense loader. A route `errorElement` shows a
  recoverable error page, and `*` shows the not-found page. Note: in v8, `RouterProvider` is imported from `react-router/dom`.
- **Design system:** Tailwind v4 `@theme` tokens in `src/index.css` (cream, herb, paprika, saffron, ink;
  Fraunces + Plus Jakarta Sans with system fallbacks). Shared class helpers in `src/lib/styles.ts`.
  UI kit in `src/components/ui/`. Hand-drawn SVG icon set and food illustrations (no stock photos, no icon library).
- **Layout:** skip link, sticky navbar (full nav from 1024 px; menu button below, closes on Escape and on
  navigation, `aria-expanded`), footer with nav links, live API status (loading / online / offline + Retry)
  and a "not medical advice" note. The old `App.tsx` landing page was removed; its health check moved into the footer.
- **Pages:**
  - Home (`/`): hero with ingredient chip input, quick-add suggestions and a "Discover recipes" button that
    opens Find Recipes with the ingredients in the URL; steps, feature, healthy-eating and nutrition sections.
  - Find Recipes (`/recipes`): ingredient input, filters for cuisine, diet and max prep time (collapsible on
    mobile), search stored in query params, empty state with an example search, a labelled "Recipe matching
    isn't connected yet" notice, a layout-example card showing **You have** vs **Missing** chips, and a legend.
  - Recipe Details (`/recipes/:recipeId`): only `/recipes/example` renders, as a labelled layout with image
    placeholder, facts, an ingredients list with a working servings stepper (1–12), instructions and a nutrition
    panel showing "—". Any other id shows "Recipe not found".
  - Nutrition Explorer (`/nutrition`): breakdown panel ("—" values) with a working serving-size selector,
    empty energy-split chart, nutrient explanations and a serving-size explainer.
  - Meal Planner (`/meal-planner`): week navigation, 7 days × breakfast/lunch/dinner/snacks, add/edit/remove
    entries, today highlighted, planned-meal counter and "Clear week". **In memory only**, with a notice saying so.
  - Favorites (`/favorites`): empty state with links to Find Recipes and Meal Planner.
- **Docs:** README (status, Node 22.22+ requirement, frontend layout, page URLs to verify), PROJECT_PLAN
  (Phase 1 done, tooling moved to Phase 1b, chatbot boundary, Phase 7 = integrate the shared chatbot),
  ARCHITECTURE (frontend structure, decisions D9–D14). Removed the `AI_API_KEY` placeholder from `backend/.env.example`.

### Verification
- `npm run lint`: no warnings. (It initially flagged fast-refresh exports in `router.tsx`, set-state-in-effect in
  `ApiStatus` and `new Date()` during render in `Footer`; all three were fixed, not suppressed.)
- `npm run build`: passed; main bundle 331 kB (105 kB gzip) plus a 1–9 kB chunk per page.
- `pytest`: 3 passed (backend unchanged apart from `.env.example`).
- Browser checks on the dev server (Chrome, scripted DOM interaction):
  - Home → Find Recipes hand-off, including a half-typed ingredient; normalisation (`"  Red  Onion "` → `red onion`)
    and de-duplication; filters → URL; back button restores the previous search; empty state → example search
  - Servings stepper clamps at 1 and 12; unknown recipe id shows "not found"; serving-size label updates
  - Meal planner add/save/edit/Escape/clear and week navigation; Favorites links; 404 page; deep-link reload
  - API status online, and offline + Retry with the backend stopped
  - Layout at 390 px and 768 px in an iframe: no horizontal overflow on any page
- **Found and fixed during testing:** at 768 px the desktop nav wrapped "Find Recipes" onto two lines, so the
  nav breakpoint moved from `md` to `lg`. The tomato illustration looked like a face, so it was redrawn.
- Not done: full visual screenshot review. The Chrome window was hidden, so screenshots timed out after the
  first one. Please click through the pages yourself (see README "Verify it works").

### Notes / known limitations
- Meal plans reset when you leave the page (by design until persistence exists).
- Fonts load from Google Fonts. On a network without internet access, the site falls back to system fonts.
- No frontend unit tests yet (planned for Phase 1b).

### Next
- Phase 1b (Vitest + React Testing Library, Ruff, optional CI), or go straight to Phase 2 (PostgreSQL schema,
  migrations, seed recipes), which recipe search depends on. Install PostgreSQL before Phase 2.

---

## Session 4: 2026-10-13: Phase 1 verification and commit

**Goal:** Verify the Phase 1 changes and commit them. No new features.

### Checks (all passed)
- Reviewed `git status` and the diff: 41 paths (Phase 1 source, docs, `package.json`/lock with the single new
  dependency `react-router`, removal of `src/App.tsx` and of the `AI_API_KEY` placeholder).
- Nothing forbidden staged: no `.env` files (only `.env.example`), `.venv`, `node_modules`, `dist`, caches or logs.
  The secret scan matched only the documented placeholder `change-me` in `backend/.env.example`.
  (The first scan pattern used `\s` inside a bracket expression, which grep treats literally, so it silently
  matched nothing. The corrected `[:space:]` pattern found the expected placeholder.)
- `npm run lint`: clean. `npm run build`: passed. `npm ls`: dependencies consistent. `pytest`: 3 passed.
- Git author resolves to the user's Windows account name (`user.name` isn't set in `.gitconfig`).

### Result
- Committed as **"Phase 1: frontend layout, navigation and pages"** on `main` (not pushed).

### Next
- Phase 2 (database), or Phase 1b (tests/tooling) first. PostgreSQL still needs to be installed before Phase 2.

---

## Session 5: 2026-10-13: Phase 2 research (database and data sources), findings only

**Goal:** Inspect the environment, research recipe/nutrition data sources, and propose a schema and plan.
Nothing implemented yet: no schema, no imports, no cloud resources.

### Environment (verified)
- Git: `main` at `412aacd`, in sync with `origin/main` (github.com/JyothikaP127/food_nutrition_optimizer).
  One uncommitted change that is not from Claude: `.vscode/settings.json` (`python.terminal.useEnvFile: true`).
- PostgreSQL: **not installed** (no `psql`/`pg_ctl` on PATH, no `C:\Program Files\PostgreSQL`, no service, nothing on port 5432).
- Docker: **not installed**. WSL is present with `Ubuntu-24.04` (WSL 2, stopped). Its contents weren't inspected.
- Dev servers were running on :8000 and :5173 and were left untouched.
- venv: SQLAlchemy 2.1.4, psycopg 3.3.6 (binary build, bundled libpq 18.0.4), Alembic **not installed**.
  `app/config.py` has `database_url: str | None`, which isn't used anywhere yet. No models, engine or migrations exist.

### Data sources (verified on 2026-10-13)
- **USDA FoodData Central (FDC):** data are public domain under **CC0 1.0**, "No permission is needed";
  suggested citation "U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, 2019. fdc.nal.usda.gov."
  Downloads (CSV/JSON): Foundation Foods 04/2026 (CSV 3.7 MB zipped / 32 MB unzipped); SR Legacy 04/2018, final
  (CSV 6.7 MB / 54 MB); FNDDS 2021–2023, released 10/2024 (CSV 200 MB / 1.6 GB, JSON 3.7 MB / 64 MB); Branded 04/2026 (~3 GB unzipped).
  API: free data.gov key, 1,000 requests/hour/IP (DEMO_KEY: 30/hour, 50/day).
  `food_portion` gives `gram_weight` per household measure, so nutrient per portion = amount_per_100g × gram_weight / 100.
- FDC coverage spot checks (API search): FNDDS has "Dal", "Dosa, plain", "Dosa, with filling", "Idli".
  SR Legacy has "Lentils, pink or red, raw"; Foundation has "Rice, white, long grain, unenriched, raw".
  A search for "curry leaves" returned only other leaves (drumstick, amaranth), so it's a coverage gap.
- **Indian Food Composition Tables 2017 (NIN):** 528 foods, 151 components; published as a PDF/app;
  copyright NIN/ICMR. No open data licence found. The GitHub CSV conversion (ifct2017) licenses its *code*
  under AGPL-3.0/MIT and states no data permission from NIN.
- **TheMealDB:** free test key "1" is for development; "you must become a supporter if releasing publicly".
  `filter.php?a=India` returns **15** recipes (e.g. Dal fry, Matar Paneer, Lamb Biryani), none South Indian.
  Measures are free text ("2-1/2 cups", "3 tbs"). No servings or time fields.
- **"6000+ Indian Food Recipes" (Mendeley Data, K. Jain, 2020):** labelled **CC BY 4.0**; fields include
  servings, prep/cook/total time, cuisine, course, diet, ingredients, instructions. It was "created using Archana's
  Kitchen Website" (scraped), so the uploader's right to relicense that content is doubtful.
- **Wikibooks Cookbook:** text under CC BY-SA. The Cuisine of India index links ~150 recipes, including South Indian.
- RecipeNLG: site unreachable (DNS failure), licence not verified.
- **Neon (docs):** use the **direct** (non-`-pooler`) connection for migrations/pg_dump, because PgBouncer transaction
  mode breaks session state. Connection strings use `sslmode=require`. Free plan: 100 projects, 1 GB storage per
  project, 100 CU-hours per project per month, 10 branches per project, scale-to-zero after 5 minutes (can't be disabled).

### Pending decisions (user)
- Which recipe source(s) to use, and how to set up local PostgreSQL (see the Session 5 report in the transcript).

---

## Session 6: 2026-10-13: Phase 2 implementation (database, migrations, USDA import)

**Decisions (user):**
- Mendeley Indian recipes dataset is the preferred primary *candidate*, for local evaluation only until rights are verified.
- Wikibooks is a fallback; the user's own recipes are optional.
- PostgreSQL 18.6 is installed on Windows.
- USDA Foundation and SR Legacy downloads approved.

### Environment
- `postgresql-x64-18` service running (automatic start), PostgreSQL 18.6 accepting connections on :5432.
  `psql` isn't on PATH in new shells (the user's PATH change was terminal-only); the full path
  `C:\Program Files\PostgreSQL\18\bin\psql.exe` works.
- Password authentication is required (`fe_sendauth: no password supplied`). `backend/.env` still holds the
  `.env.example` placeholder, so the **local databases have not been created yet**. That needs the user's
  passwords (see Next).
- So the code could be built and tested, a **temporary PostgreSQL 18.6 instance** was run from the user's
  binaries in Claude's scratch folder (port 55432, trust auth). It's separate from the user's service and was
  deleted at the end of the session.
- Alembic 1.20.0 installed into the existing venv (not recreated). `.vscode/settings.json` left untouched.

### Built
- `app/config.py`: `DATABASE_URL` (app), `MIGRATION_DATABASE_URL` (migrations/imports, falls back to the app URL),
  `ALLOW_UNAPPROVED_RECIPE_SOURCES` (rejected in production), `.env` path now absolute.
- `app/db.py`: engine and session; disables psycopg prepared statements for Neon `-pooler` hosts.
- `app/models/`: 17 tables. Alembic `0001` generated, reviewed and tested for upgrade → downgrade → upgrade,
  plus `alembic check` (no drift).
- `backend/scripts/setup_local_db.sql`: idempotent role and database creation. Tested on the scratch server:
  creates both databases on the first run and changes nothing on the second. The new-role password branch
  needs a real terminal and wasn't exercised.
- `app/importers/fdc.py` + `app/reference_data.py` + `app/nutrition_rules.py`: USDA importer and rules.
- `app/recipes/parsing.py`, `app/recipes/visibility.py`, `app/importers/mendeley_recipes.py` (local-only, refuses
  production or non-local targets, verifies the Mendeley-published SHA-256, stores `pending_review`).
- `docs/DATA_SOURCES.md`: licences, checksums, coverage, rules, Mendeley provenance evidence and options.

### Verified results
- USDA downloads: Foundation 3,825,741 B, sha256 `70457ee9…dc655`; SR Legacy 6,074,592 B, sha256 `b8081729…e6fd0`.
  Sizes match `Content-Length`; zip integrity OK. `backend/data/raw/` is git-ignored.
- USDA import on the scratch DB (22 s): 469 + 7,793 foods, 54,962 nutrient values, 14,636 portions
  (7,848 with a recognised unit). A second run gave identical counts (idempotent).
- Data findings: Foundation reports energy as 1008 (135 foods), 2047 (347) or 2048 (312), and 91 foods have
  none. Methods differ by a median of 2.2% and up to 25.8%. Sugar ids 1063/2000 swap meaning between datasets.
  10 Foundation foods have negative carbohydrate-by-difference. The first import failed on a `>= 0` check;
  the check was removed and values are stored as published.
- Mendeley CSV downloaded (24,151,935 B) and its SHA-256 matches Mendeley's published hash. Archana's Kitchen
  terms forbid copying or publication without written consent, so the dataset **can't be published** as is.
  Evaluation import on the scratch DB (~100 s, run twice, idempotent): 6,871 recipes, 83,600 ingredient lines
  (86.3% parsed, 5.2% partial, 8.5% unparsed), 1,473 South Indian-family recipes, 0 approved.
- Tests: `pytest` = **38 passed, 13 skipped** without `TEST_DATABASE_URL`; **51 passed** against the scratch
  `food_intelligence_test` (also as the non-superuser app role). A wrong `TEST_DATABASE_URL` makes the database
  tests error out before connecting. No leftover test schemas.

### Next
1. User runs `backend\scripts\setup_local_db.sql` and puts the chosen password into `backend\.env`
   (`DATABASE_URL`, `TEST_DATABASE_URL`).
2. Then: `alembic upgrade head`, `python -m app.importers.fdc`, `pytest` against the real local test database.
3. Decide the public recipe source (ask Archana's Kitchen for permission, and/or use Wikibooks).
4. Remaining Phase 2: `/api/health/ready`, a curated ingredient list with verified FDC mappings.

---

## Session 7: 2026-10-13: Local database connected, USDA data imported, readiness endpoint

### Password incident (resolved)
- The user's first app-role password contained `@`. That split the URL in the wrong place: part of the password
  was parsed as the host name, both connections failed, and Claude's diagnostic printed that host field. So a
  password fragment appeared in the session transcript.
- The safety check correctly rejected the test URL.
- Fixes: `app/db.py` `assert_well_formed_url()` detects unencoded `@`, `:` or `/` and reports it **without echoing
  any part of the URL**. The test-database guard and the Mendeley importer no longer print host names. A test
  covers this.
- The user changed the role password to an alphanumeric one and updated `backend/.env`. **When exporting this
  session's transcript, the old fragment can be redacted** (it's no longer valid).

### Verified (no hosts or URLs printed)
- `DATABASE_URL`: role `food_intelligence_app` (not a superuser) → database `food_intelligence`, PostgreSQL 18.6, owner `food_intelligence_app`.
- `TEST_DATABASE_URL`: same role → `food_intelligence_test`. The safety check passes: local host, exact test database
  name, different from the app URL. `MIGRATION_DATABASE_URL` is not set, so it falls back to `DATABASE_URL`.

### Done
- `alembic upgrade head` on `food_intelligence` (it had no tables). Now at `0001 (head)` with 17 tables + `alembic_version`.
  `alembic check`: no drift.
- USDA import (checksums re-verified before import), 39 s:
  - **sources 2 (both approved), releases 2, units 17, nutrients 10**
  - **foods 8,262** (Foundation 469, SR Legacy 7,793), **food_nutrient 54,962**
  - **food_portion 14,636** (7,848 with a recognised unit), recipes 0, ingredients 0
  - A second import run left every count unchanged.
- `GET /api/health/ready` (`app/api/health.py`): 200 `{"status":"ready","database":"ok","schema_revision":"0001",...}`
  when the database answers and is at the Alembic head. Otherwise 503 with `not_configured`, `unavailable`,
  `not_migrated` or `outdated`, and no connection details. All engines now use a 10 s connect timeout.
- Live check on a temporary Uvicorn (port 8001, stopped afterwards): `/api/health` 200, `/api/health/ready` 200 against `food_intelligence`.

### Test results
- Backend `pytest`: **57 passed** (all database tests against `food_intelligence_test`; temporary schemas cleaned up,
  `public` untouched). `alembic check` clean.
- Frontend: `npm run lint` exit 0; `npm run build` OK; frontend files unchanged.

### Remaining in Phase 2
- Public recipe source: written permission from Archana's Kitchen for the Mendeley data, or an openly licensed
  alternative. Mendeley stays `pending_review`, and nothing from it is in `food_intelligence`.
- Curated ingredient list + aliases + *verified* ingredient→FDC mappings for common Indian ingredients.
- Then Phase 3 (recipe search API) and Phase 4 (nutrition calculation).

---

## Session 8: 2026-10-13: Pre-commit fixes, ingredient catalogue, parser review

### Review fixes (approved as "Option A")
- **Migration `0002`** (`alembic/versions/20261013_0002_widen_numeric_precision.py`): widens
  `food_nutrient.amount_per_100g` to unscaled `NUMERIC` and unit factors to `NUMERIC(24,15)`. Only type changes; no
  drop, truncate or delete. Read-only preflight beforehand: revision 0001, no dependent views, 525 Foundation values
  rounded by 0001, checksums OK.
- **Applied to local `food_intelligence`** (now `0002 (head)`). USDA re-imported with the pinned SHA-256 check (47 s).
  Afterwards **0 stored values differ from the published archives**, `tsp`/`tbsp`/`fl_oz` are exact, and counts are unchanged
  (8,262 / 54,962 / 14,636). A third import changed nothing (idempotent).
- **USDA checksum verification:** expected hashes pinned in `DATASETS`, checked before parsing; `--file` is verified
  too; `--allow-unverified-checksum` is opt-in and recorded as `<version>-unverified`.
- **Docs:** production is populated only by migrations and approved importers, never by restoring a local dump.

### Ingredient catalogue
- `app/ingredient_catalog.py` (`indian-ingredients-v1`) and `app/importers/ingredients.py`: **82 ingredients,
  327 aliases, 65 verified USDA mappings, 17 unresolved**. Exact FDC descriptions are pinned and checked at load. The
  ambiguous aliases "pepper", "coconut", "dhania", "cottage cheese" and "lime juice" were removed before loading.
- Loaded into `food_intelligence`: dry run with rollback first, then two identical runs.
- The owner should review the mappings (they were prepared with assistant help from FDC searches).

### Parser, nutrition rules, visibility review
- Fixed: `"2 Cloves (Laung)"` read as unit "clove" (424 Mendeley lines affected); `"Salt to taste"` without a dash;
  a zero-denominator fraction raised `ZeroDivisionError` and could abort a whole import.
  Mendeley parse rates are still 86.3 / 5.2 / 8.5%.
- Fixed: `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` was accepted in `staging`; it's now only allowed in development/test.
- Nutrition rules (energy priority, sugars per source) reviewed with no change. Visibility query reviewed: no code path
  lists recipes without it yet; Phase 3 endpoints must use `visible_recipes()`.

### Recipe rights
- No new evidence of permission for the Mendeley data; it stays `pending_review` (and no recipes exist in `food_intelligence`).
- Alternatives checked: see `docs/DATA_SOURCES.md` §5. Most promising: **IndicRecipeNutri** (factual fields only, CC BY-NC-SA 4.0).

### Tests
- Backend `pytest`: **77 passed** against `food_intelligence_test` (53 passed + 24 skipped without a test database);
  the test database was left clean.
- Alembic: `food_intelligence` at `0002 (head)`, `alembic check` reports no drift.
- `food_intelligence` (read-only check): 8,262 foods, 54,962 nutrient values, 14,636 portions, 82 ingredients,
  327 aliases, 65 verified mappings (0 other), 0 recipe sources, 0 recipes, 0 publicly visible recipes.
- `GET /api/health/ready`: 200 `{"status":"ready","database":"ok","schema_revision":"0002","expected_revision":"0002"}`.
- Frontend: lint exit 0, build OK (no frontend changes in Phase 2).

---

## Session 9: 2026-10-13: Phase 2 committed; Phase 3 (recipe search and nutrition) implemented locally

### Phase 2 commit
- Staged exactly the 42 approved paths (list compared with the actual changes first; no `.vscode`, `.env`, raw data
  or caches; secret scan of the staged diff clean). Committed as **`85e6d27`** and pushed normally
  (`412aacd..85e6d27`); `main` = `origin/main`.
- Note: the approved commit message still says "57 tests"; at commit time there were 77, plus the ingredient
  catalogue and migration `0002`. It was used verbatim as approved, and history was not rewritten.

### Phase 3: what exists now (verified)
- **Backend API** (`app/api/recipes.py`, `app/api/foods.py`, `app/api/schemas.py`):
  - `/api/ingredients`, `/api/recipes/search`, `/api/recipes/filters`, `/api/recipes/{slug}`,
    `/api/recipes/{slug}/nutrition`, `/api/foods/search`, `/api/foods/{id}/nutrition`
  - Every recipe query goes through `visible_recipes()`; unpublished recipes return 404.
- **Linking** (`app/recipes/linking.py`, `python -m app.importers.link_ingredients`): exact normalised matches only.
  Fixed during testing: bulk UPDATE left already-loaded objects stale in the same session; they're now expired.
- **Ranking** (`app/recipes/matching.py`): fewest missing, then most matched, then fewest unrecognised lines, then title.
  The first version ranked coverage before matched count, so a "1 of 1" recipe beat a "5 of 6" one. Changed after the
  browser check, with a regression test.
- **Nutrition** (`app/nutrition/calculator.py`): exact (mass units) or estimated (USDA portion for the verified food and
  the same unit) grams. Unknown is never 0, except for verified foods whose value is exactly 0. Status is
  complete/partial/unavailable with coverage and an `estimated` flag. Negative carbohydrate-by-difference counts as 0.
  Per-serving values are only given when the recipe states its servings.
- **Catalogue v2:** 89 ingredients, 349 aliases, 68 verified, 21 unresolved (adds water, honey, salted butter and common
  recipe spellings; see `docs/DATA_SOURCES.md`). Loaded into `food_intelligence` (dry run, then two identical runs).
- **Frontend:**
  - `lib/api.ts` (typed client, user-safe errors, env-based URL) and `lib/useApi.ts` (abortable requests, retry, HTTP status).
  - Find Recipes: real search, filters from `/api/recipes/filters`, ranked cards with have/missing chips, paging,
    unknown-term notice, and a "collection being expanded" state when nothing is published. The layout-example card
    and the hard-coded cuisine/diet lists were removed.
  - Recipe Details: real data, source attribution, licence and link; nutrition panel with Complete / Partial (≥, %) /
    Estimated / Not available labels; a servings control that keeps the last values while recalculating; a per-line breakdown.
  - Nutrition Explorer: USDA food search, amounts of 50–250 g, real values, an approximate energy split and the citation.
  - Favorites and Meal Planner are unchanged: there are no user or meal-plan tables and no auth (Phase 5).

### Local evaluation (unapproved data stays local and hidden)
- Mendeley imported into **local** `food_intelligence` as `pending_review` (6,871 recipes), then linked: 53,873 of
  76,487 named lines (70.4%). Public settings: **0 visible recipes**, search total 0, detail and nutrition 404 (verified).
- Browser check through Vite with a temporary backend that had `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` set for that
  process only (`.env` unchanged; the process was stopped afterwards): search, filters, paging, details, nutrition
  and the 404 page all work. Screenshots time out because the Chrome window is hidden, so the visual review is still
  for the owner.
- Nutrition on 400 random recipes: energy partial 338, unavailable 61, complete 1, so totals are mostly lower bounds.

### Verification
- Backend: **99 passed** against `food_intelligence_test` (54 passed + 45 skipped without it). Alembic `0002 (head)`, no drift.
- Frontend: `tsc` clean, lint exit 0, build OK.

### Remaining / blockers
- **No approved public recipe source.** Mendeley needs written permission from Archana's Kitchen. IndicRecipeNutri
  (CC BY-NC-SA 4.0, factual fields only) needs a field review and a decision on the site's commercial status (the owner's decision).
- Catalogue coverage (olive oil, capsicum, ajwain, chaat masala, …), unresolved staples (dals, curry leaves, jaggery, paneer),
  and count units: these limit how often nutrition is complete.
- Favorites and meal plans need accounts (Phase 5) before persistence.
- Not production-ready: no deployment config yet, no auth, no rate limiting.

---

## Session 10: 2026-10-13: Pre-Phase-4 plan agreed; checkpoint C1 (Phase 3 fixes, pantry staples)

**Decisions (owner):**
- Non-commercial academic project.
- Accounts, favorites and meal plans pulled forward before Phase 4, using built-in email/password auth (secure
  hashing, httpOnly session cookies, CSRF, login rate limiting).
- Render plus a separate Neon database; no custom domain; the owner creates the cloud resources.
- Water and salt are configurable pantry staples.
- Vitest and Testing Library for frontend tests.
- The transcript is exported at the end of the project.
- The owner reports having received approval from Archana's Kitchen. Not yet reviewed or documented, so the
  Mendeley source stays `pending_review` until checkpoint C6.

### C1 changes
- **Optional-line qualification** (`app/recipes/matching.py`): the qualifying subquery now requires a required
  (`is_optional = false`) line, and results with zero matched ingredients are dropped defensively. Measured on the local
  evaluation data: 72 of 3,850 results had zero matches before the fix; 0 after.
- **Fail-safe configuration** (`app/config.py`):
  - `ENVIRONMENT` defaults to `production` (the local `.env` and `.env.example` keep `development`).
  - `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` is refused whenever `RENDER` is set, whatever the environment.
  - `hide_input_in_errors=True`: found during validation, the settings error message had echoed a truncated dump of
    all loaded values (which can include `DATABASE_URL`); it now shows only the message.
- **Diet filter bounds** (`app/api/recipes.py`): at most 10 values of at most 40 characters; otherwise 422, matching the
  existing ingredient-limit convention.
- **Pantry staples** (`PANTRY_STAPLES`, default `water,salt`): staples are never missing and don't count as matched;
  they're returned as `assumed_staples` and shown on result cards. A staple alone never qualifies a recipe. Nutrition is
  unchanged (tested: identical nutrition with and without the rule).
- **Frontend:**
  - `RecipeView` is keyed by slug, so switching recipes resets servings.
  - Result cards show "Assumed in your pantry: ...".
  - Removed the unused `RecipeImagePlaceholder`.
  - The `eslint-disable` comment in `useApi.ts` was **not** obsolete, contrary to the Phase 3 review: oxlint honours it
    and enforces `react-hooks/exhaustive-deps`. Removing it brought the warning back, so it was restored with a clearer
    explanation.
- **Docs:** ARCHITECTURE (config table, ranking, staples, bounds, D28–D29), README configuration notes, `.env.example`,
  PROJECT_PLAN (Phase 2 marked done as `85e6d27`, C1–C7 checkpoint list).

### C1 validation (all run)
- Backend: **111 passed** against `food_intelligence_test` (12 new tests); without a test database 58 passed and
  53 database tests skipped with "TEST_DATABASE_URL is not set".
- Alembic: local `food_intelligence` at `0002 (head)`, `alembic check` reports no drift (no migration or import run).
- Startup with `RENDER=true ENVIRONMENT=development ALLOW_UNAPPROVED_RECIPE_SOURCES=true`: refused (`ValidationError`);
  without `RENDER`: starts. No `.env` → `production`.
- Public endpoints with default settings, for a real pending recipe: search total 0, detail 404, nutrition 404.
- Frontend: no frontend tests exist yet (Vitest arrives in C2); `tsc` exit 0, lint exit 0, build OK.

---

## Session 11: 2026-10-13: Phase 3 + C1 committed; checkpoint C2 (frontend quality and tests)

### Commit
- Phase 3 + C1 staged as exactly 29 approved paths (list matched the working tree; staged-diff secret scan clean;
  every intended item verified in the staged diff). Committed as **`3a09e46`** with the owner's exact one-line
  message (so no Co-Authored-By trailer), pushed normally (`85e6d27..3a09e46`). `main` = `origin/main`.

### C2 changes
- **Test tooling:** Vitest 5.0.4, jsdom 30.1.2, Testing Library (react 16.3.3, dom 10.4.2, user-event 14.6.8,
  jest-dom 7.0.1) as dev dependencies (`npm install`: 0 vulnerabilities). `test` block in `vite.config.ts`,
  `src/test/setup.ts`, scripts `npm test` / `npm run test:watch`. Test helpers: `src/test/mockApi.ts` (fetch mock),
  `src/test/fixtures.ts` (responses shaped like the backend schemas; titles prefixed "Fixture"), `src/test/render.tsx`.
- **42 frontend tests** across 8 files: `api.ts`, `useApi`, `IngredientInput`, `Navbar`, Home, Find Recipes,
  Recipe Details, Nutrition Explorer.
- **Bugs found by the new tests or the browser review, and fixed:**
  - `useApi`: a superseded request that resolved late could overwrite the newer result and leave the UI on
    "loading". Results of aborted requests are now ignored.
  - Focus after search worked in jsdom but not in Chrome: `document.getElementById` could reach the outgoing copy of
    the results section during navigation. The page now uses a React ref and focuses on the next animation frame.
    Verified in Chrome: focus moves after Next, Previous and a new search; a plain page load doesn't move focus.
  - The recipe "not found" and "couldn't load" states had no `<h1>`. `EmptyState`/`ErrorState` gained a
    `headingLevel` option.
  - One test fixture produced an impossible API response (a null value marked "partial"); it now mirrors the backend.
- **Features and review fixes:**
  - Ingredient autocomplete (ARIA combobox, regional aliases, "no nutrition data yet" hint) in the shared
    `IngredientInput`, so Home and Find Recipes both get it.
  - Page numbers in the URL (`page=`), so back/forward work, with "Page x of y" and a "past the end" state.
  - Single-paragraph instructions are shown as a paragraph, not as "step 1".
  - Nutrition Explorer announces how many foods matched.

### Browser review (Chrome, scripted DOM checks; Vite dev server plus a temporary local backend, stopped afterwards)
- Every page (Home, Find Recipes empty/with results, Recipe Details, not-found, Nutrition Explorer, Favorites,
  Meal Planner, 404) at 390, 768 and 1280 px: **no horizontal overflow**, exactly one `<h1>` (after the fix), no
  heading-level skips, no unlabelled inputs/selects. Filters collapse behind a toggle at 390 and 768 px.
- Pages with real data were checked with a temporary backend running local evaluation mode
  (`ALLOW_UNAPPROVED_RECIPE_SOURCES=true` for that process only; `.env` unchanged).
- Live: "jeera" suggests "cumin seeds (jeera)" and Enter adds it; page 2 → Back returns to page 1 with the same results.
- **Not done:** visual screenshot review. The Chrome window was hidden and screenshots time out, so colour, spacing
  and visual polish still need the owner's eyes.

### Validation (all run)
- Frontend: **42 passed** (8 files); `tsc` exit 0; oxlint exit 0; build OK.
- Backend: **111 passed** against `food_intelligence_test`. Alembic: `0002 (head)`, no drift (no migration or import run).

---

## Session 12: 2026-10-13: C2 committed; checkpoint C3 (ingredient and nutrition quality)

### Commit
- C2 staged as exactly the 26 approved paths (list matched the working tree; staged-diff secret scan clean; useApi fix,
  focus behaviour, autocomplete, URL pagination, heading levels and all 8 test files confirmed in the staged diff).
  Committed as **`ea36cfd`** with the owner's exact message, pushed normally (`3a09e46..ea36cfd`). `main` = `origin/main`.
  `.vscode/settings.json` stays unstaged.

### Baseline (before any C3 change)
- New read-only command `python -m app.evaluation`: fixed sample of 500 recipes (seed 20261013), refuses non-local
  targets, prints aggregates only. Baseline: 53,873 / 76,487 named lines linked (70.4%); sampled energy partial 425,
  unavailable 75, **complete 0**. Line outcomes: unrecognised 2,220, unit not convertible 1,286, ok 1,063, no verified
  food 985, to taste 353.

### Changes
- **Parser:** "1 / 2 cup" (115 lines) was read as quantity **1**; now ½. "(Optional)" in parentheses (296 lines) recognised.
- **Calculator:**
  - clove/sprig counts use a USDA portion named exactly "clove(s)"/"sprig(s)"
  - volume units without their own portion are scaled from the food's volume portions, only when those agree within 1%
  - SR portions spelled "tablespoon"/"teaspoon" are recognised, using the importer's rule, which was extended too
  - each line reports the `basis` of its grams
  - `mapping_statuses` lets only the evaluation command count proposed mappings
- **Bugs found and fixed:**
  - the golden tests showed portion weights were rounded to 4 decimals before use (2 coriander sprigs = 4.4444 g, not 40/9 g)
  - the API schema allowed only `mass_unit|fdc_portion`, so a scaled line would have failed response validation (500).
    Fixed in the schema, the frontend type and the "(estimated)" label; API and frontend tests added; checked live on
    a real local recipe (HTTP 200, "scaled to tsp … from USDA portion: 1 cup = 244 g")
- **Catalogue v3** (124 ingredients, 433 aliases): 68 verified (unchanged), **17 proposed** (16 new ingredients + garlic
  Foundation → SR for "1 clove = 3 g"), 19 new unresolved. The loader stores proposals as `proposed`, withdraws dropped
  ones and never revives someone else's rejection. Evidence and questions: `docs/CATALOG_REVIEW.md`.
  - Some rationale figures were first written from memory: maize flour, chicken skin fat, instant oats.
    They were checked against FDC and replaced with exact values and ids.
  - A fresh-cream fat figure that could not be verified was removed.
- **Golden tests:** 16 tests, 14 hand-checked recipes, on 12 real SR records transcribed in the test.
  `python -m tests.verify_golden_records`: all 12 match the local import.

### Local data operations (all local `food_intelligence`; no migration)
- Catalogue v3 loaded (re-run: identical). The Mendeley import was re-run once on the pinned file to apply the parser
  fixes (72,094 parsed / 4,393 partial / 7,113 unparsed), then re-linked: **61,098** lines linked.
  Still `pending_review`, **0** public recipes. DB at `0002`.

### After (same method)
- Linked 79.9%. Sampled energy: verified only, partial 432 / unavailable 68 / **complete 0**; if all proposals
  were approved, 440 / 60 / 0. Lines with grams: 1,063 → 1,353 (1,612 if approved). Line-level energy coverage
  (new metric): 28.1% (32.4% if approved).
- No recipe became complete: almost every recipe still has an unsized count, an unresolved staple or "to taste".

### Validation
- See the C3 report; all checks were run after the last code change.

### C3 review and final decisions (2026-10-14)
- **Owner's rules:**
  - activate only defensible matches; keep corn flour and cornstarch separate
  - replace garlic only after verification
  - "whole egg" only if the target is whole egg; "caster sugar" only if defensible
  - remove "kashmiri chilli powder" from cayenne
- **Applied:**
  - **10 activated:** bell peppers ×3, vanilla extract, baking soda, dried oregano, saffron, parsley, cornstarch, and
    garlic → SR 169230. Garlic was checked in the pinned SR archive: "Garlic, raw", Vegetables, "1 clove = 3 g" /
    "3 cloves = 9 g", water 58.6 vs Foundation 63.1 g, so both are raw.
  - **7 kept proposed:** olive oil (grade), mushrooms (raw not stated), poppy seeds (colour), basil (tulsi?),
    sweet corn (frozen/boiled?), pistachios (salted?), broccoli (two records).
  - "whole egg" was added. Caster sugar is its own unresolved entry: no published caster-sugar volume weights.
    Kashmiri chilli powder is now its own unresolved entry.
- **Loader:** removes aliases the catalogue no longer lists, and doesn't count an approved proposal as "withdrawn".
  New `link_ingredients --refresh` (`refresh_stale_links`) re-points links an alias removal leaves unsupported.
- **Local data:**
  - catalogue reloaded twice; the second run made no changes
  - refresh: 0 links changed; 493 newly linked
  - no import or migration; 0 public recipes
- **Final metrics** (same method): 80.5% linked, 1,518 sampled lines with grams, line-level energy coverage 30.9%,
  recipes with complete energy still **0**.

---

## Session 13: 2026-10-14: C3 committed; checkpoint C4 (production preparation and security)

### C3 commit
- Final catalogue decisions applied (see Session 12 addendum). 26 approved paths staged, staged-diff secret scan
  clean. Committed as **`d7101f7`** with the owner's exact message, pushed normally (`ea36cfd..d7101f7`).

### Research (Render documentation and published Blueprint schema)
- **Rewrite destinations:** a static-site rewrite destination may be "a full, publicly accessible URL", and paths
  that exist as files are never rewritten.
- **Pre-deploy command:** documented for **paid** web services; free instances sleep after 15 min.
- **Version pinning:** `PYTHON_VERSION` / `NODE_VERSION` env vars take precedence over files.
- **A documentation conflict:** whether `staticPublishPath` is relative to `rootDir` (the YAML reference says the
  repo root, the monorepo page says rootDir), so the static site doesn't use `rootDir`.
- **Schema:** the Blueprint was validated against `render.com/schema/render.yaml.json`, and a deliberately broken
  copy fails.

### Changes
- **`render.yaml`:**
  - **Backend web service:** free plan, Singapore, `rootDir: backend`, pinned build, readiness health check,
    `autoDeployTrigger: off`, `DATABASE_URL` as `sync: false`.
  - **Static site:** `/api/*` rewrite to the backend (same origin) plus the SPA fallback, a strict CSP and other headers.
  - **`backend/constraints.txt`:** exact tested runtime versions; resolves to Linux wheels for CPython 3.11.
- **Fail-safe settings** (`app/config.py`): staging/production refuse to start with no or non-TLS database URLs,
  `DEBUG`, implicit/`*`/http/localhost CORS, `TEST_DATABASE_URL`, `LOG_LEVEL=DEBUG` or unapproved sources.
  Messages name the setting, never the value.
- **`app/security.py`:**
  - **Hardening:** request id, JSON request log, security headers on every response, generic 500.
  - **Size limits:** 413/414.
  - **Rate limits:** in-process token buckets keyed by a salted client hash, with 429 + `Retry-After`; per-process
    by design (documented).
- **`app/logging_config.py`:** JSON logs that redact database URLs, passwords, hosts and secret-like pairs, with
  Uvicorn's access log off.
- **`app/main.py`:**
  - CORS restricted (GET, Accept/Content-Type, no credentials yet)
  - 422 without echoed input, DB errors → generic 503
  - API docs local-only
  - `create_app(settings)` for tests
- **Ruff** (`ruff.toml`, lint only): import order fixed in 7 files and 5 long lines wrapped. Applied migrations
  are exempt from style rules; catalogue data is exempt from line length.
- **Frontend:**
  - a 429 message in `api.ts`
  - `engines` in `package.json`
  - Vitest and Testing Library timeouts raised. Under the current machine load, page tests intermittently exceeded
    the 1 s/5 s defaults. The assertions are unchanged; 4 consecutive full runs passed afterwards.
- **Tests:**
  - **New:** `test_security.py` (28), `test_deployment_config.py` (7), and 29 production-configuration cases in
    `test_config_and_safety.py`.
  - **Existing helpers** now state `environment="test"` explicitly; a bare `Settings()` is production and refuses
    to load without a database URL.
  - **Shared test app:** its rate limits are off.

### Smoke tests (local only; nothing deployed)
- **Production mode, local test database URL plus `sslmode=require`** (local PostgreSQL has no TLS, so the
  database is unreachable):
  - unsafe configurations are refused at startup, and no password appears in the output
  - headers present, including HSTS, and no `Server` header
  - readiness 503 `unavailable`; search returns a generic 503; docs 404
  - CORS answers only the configured origin
  - 429 on the 4th search, with other clients unaffected
  - 413 and 414; 422 without echoed values
  - 29 log lines, all JSON, with no password, IP address or query string
- **Static-site headers in Chrome** (local stand-in serving the production build with `render.yaml`'s headers and
  rewrites, `/api` proxied to a development backend):
  - all pages render and the fonts load
  - autocomplete and Nutrition Explorer work, with 0 CSP violations
  - framing is refused
  - an injected inline script, a third-party image and a third-party fetch are blocked (negative control)

### Environment note
- Test runs were 3–4× slower than in C3 across the board, including code C4 didn't touch. OneDrive sync was the top
  CPU consumer.

---

## Session 14: 2026-10-14: C4 committed; checkpoint C5 (accounts, favorites, meal plans)

### C4 commit
- 32 approved paths staged; staged-diff secret scan clean; Blueprint, guide, config checks, headers, rate limiting,
  logging, request protections and Ruff config confirmed in the diff. Committed as **`243c214`** with the owner's
  exact message, pushed normally (`d7101f7..243c214`).

### Database: migration `0003` (additive)
- **New tables:** `user_account`, `user_session`, `favorite_recipe`, `meal_plan_entry`, with FKs, unique
  constraints, checks and indexes. The draft was autogenerated, then reviewed. Two design fixes were made before applying:
  - the stored CSRF hash was dropped (the token is derived instead);
  - planned meals cascade with their recipe: SET NULL would have violated the "recipe or note" check and blocked
    recipe deletes.
- **Local development database:** the target was confirmed local (`food_intelligence`, development). The offline
  SQL contains only CREATE TABLE/INDEX statements and the version bump. Applied: `0002 → 0003`. Every existing table
  has identical row counts before and after (8,262 foods, 54,962 nutrient values, 6,871 recipes, 83,600 lines…),
  and `alembic check` reports no drift.
- **Test database:** every test session migrates its own schema to head; the upgrade/downgrade round-trip test now
  covers `0003`.

### Backend
- **`app/auth/`:**
  - **Passwords:** Argon2id via `argon2-cffi` 25.1.0 (pinned with its dependencies; Linux wheels checked), with a
    dummy verify for unknown emails.
  - **Emails:** normalised (NFKC, trimmed, lower-cased).
  - **Sessions:** opaque 256-bit token, SHA-256 at rest, `HttpOnly; SameSite=Lax; Path=/api`, `Secure` when deployed;
    expiring and revocable.
  - **CSRF:** a token derived from the session token.
- **`app/security.py`:**
  - **`OriginCheckMiddleware`:** every write must come from the API's own origin or `CSRF_TRUSTED_ORIGINS`.
  - **Rate limits:** the strict "auth" group is now login/register/delete-account only.
- **`app/api/auth.py`:**
  - **Registration:** always 202, never signs in.
  - **Login:** generic 401, a new session each time, the old one revoked.
  - **Other endpoints:** me, logout, logout-everywhere, and delete-account (password plus CSRF; cascades).
  - **Per-email limit:** 10 per 15 min.
- **`app/api/me.py`:**
  - **Favorites:** list (visible only), add (404 if not visible), remove (always 204).
  - **Meal plan:** a range of at most 31 days, upsert per date+slot, delete, clear range.
  - **Visibility and ownership:** visibility is re-checked on every read; everything is scoped to the session's user.
- **Production settings:** deployed environments refuse missing or non-https `CSRF_TRUSTED_ORIGINS` and
  `SESSION_COOKIE_SECURE=false`. `render.yaml` sets `CSRF_TRUSTED_ORIGINS` to the static site's default URL.

### Frontend
- **API client and auth state:**
  - `api.ts` has one request function with `credentials: 'same-origin'`, the CSRF header and opt-in server messages
    (accounts and meal plans only; the generic messages remain the default).
  - `AuthProvider` keeps `{email, csrf}` in memory only.
- **Pages and navigation:**
  - New pages `/sign-in` (same-site `next` only), `/register` and `/account` (sign out, delete with password).
  - A navbar account link; a "Save to favorites" toggle on recipe pages.
  - Favorites and Meal Planner run on the API, with loading, empty, error/retry and expired-session states. The
    planner works in memory for signed-out visitors.
- **Bug found by a new test:** while the account check was still loading, the planner showed the signed-out grid. A
  click in that moment opened a form that then closed when the signed-in plan appeared. The grid now waits for the
  auth state.

### Tests
- **Backend: 258** passed, up from 209: 40 account tests plus configuration cases.
  - **Two users:** cross-user reads, writes and CSRF reuse are refused for every resource.
  - **Visibility:** hidden recipes can't be saved or planned, and recipes hidden later are never revealed.
  - **Sessions:** expired and revoked sessions, fixation, logout and account-deletion cascade.
  - **Requests and logs:** cookie attributes (local and production), Origin checks, rate limits, and no credentials
    in logs.
- **Frontend: 66** passed, up from 44: sign-in/register/account flows, favorites, the favorite button and the planner
  (signed-out/loading/empty/error/retry/expired, CSRF headers and request bodies). Every auth test asserts that no
  web storage is written.

### Browser check (Chrome, your Vite dev server plus a temporary local backend)
- **Setup:** the backend ran with `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` for that process only, since no recipe is
  approved; `.env` unchanged.
- **Flow:**
  - registered, then signed in
  - `document.cookie` was empty (httpOnly) and localStorage empty
  - saved a favorite, which persisted across a reload
  - planned it with 3 servings and a note, which persisted across a reload
  - signed out (`/me` → 401)
  - a second account was deleted through the UI, and signing in again was refused
- **Cleanup:** the throwaway `@example.test` account that couldn't be deleted through the UI (its password was lost
  with the page reload) was removed locally; 0 accounts remain. Temporary backend stopped.

### Validation
- Backend 258 passed; Ruff clean; Alembic `0003 (head)`, no drift; golden records match.
- Frontend 66 passed; type-check, oxlint and build clean.
- Default settings: public search 0 results, Mendeley detail and nutrition 404.

---

## Session 15: 2026-10-14: C5 committed; checkpoint C6 (recipe-source permissions and Wikibooks)

### C5 commit
- 46 approved paths. Re-checked before committing: backend 258, frontend 66, Ruff, Alembic, build, golden records;
  staged secret scan clean.
- Migration `0003` re-reviewed: its upgrade only creates tables and indexes.
- Committed as **`0e479ac`** with the owner's exact message (no trailer), pushed normally (`243c214..0e479ac`).
  The commit holds exactly the 46 files.

### Permission workflow (migration `0004`)
- **Schema:**
  - `data_source.permission_status` (unreviewed / pending / verified / rejected, default unreviewed)
  - append-only `source_permission_review`: decision, basis, licence, evidence **reference** (≤500 chars), scope,
    attribution requirements, restrictions, reviewer, date; a verified review must be complete
  - CHECK: a recipe source can't be `approved` without a verified permission
- **Fail-closed data step:** approved-but-unverified recipe sources are set to `pending_review` (none existed). Nutrition
  sources are unaffected.
- **Applied locally after confirming the target** (local `food_intelligence`, development): `0003 → 0004`. Every table
  kept the same row counts; `alembic check` reports no drift.
- **Visibility:** recipe approved **and** source approved **and** permission verified. The local evaluation override
  never shows a `rejected` source. This applies to search, detail, nutrition, favorites and meal plans.
- **`python -m app.sources`:**
  - `show`, `review`, `publish`, `approve-recipes`, `unpublish`; dry run unless `--yes`
  - `publish` and `approve-recipes` are refused unless the permission is verified with attribution requirements
  - any non-verified review unpublishes the source
- **Recorded locally as `pending`:**
  - **Mendeley:** basis "written permission" as reported by the owner, evidence not yet provided, scope unknown.
  - **Wikibooks:** licence verified; owner decision on share-alike pending.
  - Real-data check: publish refused (exit 4), public search 0, Mendeley and Wikibooks detail/nutrition 404.

### Wikibooks
- **Licence checked** on Wikibooks:Copyrights, the Wikimedia Terms of Use §7 and the API `rightsinfo`: text is CC BY-SA
  4.0, mostly also GFDL. Imported text can carry extra attribution requirements, and media have separate licences.
- **Importer** (`app/importers/wikibooks.py`, manifest `indian-v1`, 28 curated pages):
  - **Fetch:** pinned snapshot (git-ignored), batched into 2 API calls with `Retry-After` handling. The first
    one-request-per-page attempt hit HTTP 429.
  - **Import:** offline from the snapshot.
  - **Provenance:** per-recipe attribution (revision permalink, history link, licence and link, changes note);
    snapshot SHA-256 as the release.
  - **Safe re-runs:** idempotent, no silent overwrite (`--update` needed), statuses never changed, non-local database
    refused without `--allow-remote`.
- **The provenance screen was improved during the work:**
  - The first keyword set missed two talk pages recording text **moved from Wikipedia** (Coconut Chutney, Uppittu).
    Wikipedia/transwiki/history markers were added.
  - "moved from" matched inside "removed from" (Aloo Gobi); word boundaries fixed it.
  - Final: 25 importable; 3 skipped for manual review (Sambar I, Coconut Chutney, Uppittu).
- **Local import:** 25 recipes, `pending_review`, 129 lines linked. Re-run: 0 changes.
- **API and frontend:** the recipe source now includes `license_url`, shown as a link next to the licence name
  (CC BY-SA licence notice).

### Tests
- **Backend: 303** passed (was 258):
  - `test_sources.py` (26): review rules, append-only history, fail-closed unpublishing, a 7-state visibility matrix
    across search/detail/nutrition, the override vs rejected, favorites/plans losing access when permission is
    withdrawn, attribution and licence link, and migration `0004` fail-closed + round trip
  - `test_wikibooks.py` (19): parsing, provenance flags, pending-only import, attribution, idempotency, the update
    path preserving review decisions, skipped/malformed/duplicate pages, refused licence
  - fixtures updated: approved recipe sources now need `permission_status="verified"`
- **Frontend:** 66 passed; licence-link assertion added.
- **Also passing:** Ruff, `alembic check` (`0004`), golden records, type-check, oxlint, build.

---

## Session 16: 2026-10-14: C6 committed; C7 deployment (part 1)

### C6 commit
- 27 approved paths; snapshot confirmed git-ignored and untracked; migration `0004` reviewed (additive plus one narrow
  fail-closed UPDATE; the downgrade removes only what it added). Checks re-run: backend 303, frontend 66, Ruff,
  Alembic, golden records, build; staged secret scan clean.
- Committed as **`65b8d46`** with the owner's exact message, pushed normally (`0e479ac..65b8d46`).

### Local search with real data (development override; production gate unchanged)
- **Aliases:** "jeera"/"dahi" resolve to cumin/curd; unknown terms are reported.
- **Ranking:** follows the documented C1 rule (fewest missing, then most matched). Recipes whose other lines aren't
  in the catalogue can rank high: a catalogue-coverage limit, not changed.
- **Filters and pagination:** 82 cuisines, 20 courses; rice + South Indian + ≤30 min → 19; rice + vegetarian → 198;
  pagination disjoint (229 total for rice).
- **Wikibooks recipes:** appear with the licence link, revision permalink and labelled partial nutrition.
- **Public mode:** 0 results, 404s.

### Wikibooks provenance review (per recipe)
- **The 25 imported pages:**
  - templates: only recipe layout/summary templates (no transcluded outside content)
  - talk pages: cooking questions only
  - images and external links: removed
  - stored attribution: complete in all 25
- **Still excluded:** Sambar I, Coconut Chutney, Uppittu.
- **Bug fixed:** 10 pages spell the template `{{recipesummary}}`, so their servings were missed. The parser now reads
  both spellings, and `--update` re-applies an improved parse to the same revision. Local result: 8 of 25 have servings.

### Production preparation
- `python -m app.provision`:
  - **Input:** hidden-input connection string, never printed.
  - **Refuses:** non-Neon, pooled, wrong-database, non-TLS, unencrypted or unknown-schema targets.
  - **Confirms:** shows the migration plan and needs a typed `PROVISION`.
  - **Runs:** migrations, USDA import, catalogue, counts, golden-record check.
- `python -m app.provision wikibooks`: imports the reviewed recipes (pending), shows the CC BY-SA 4.0 obligations,
  and publishes only after the owner types the acceptance phrase and a name, which becomes the verified review.
- **Config:** `postgresql://` / `postgres://` URLs are normalised to the psycopg driver, so Neon's strings work as given.
- **Neon:**
  - **Created in the owner's signed-in console:** project `food-intelligence` (`sparkling-wind-68191442`), free plan,
    Singapore, Postgres 18, database `food_intelligence`; optional services off. The account's other project was
    left untouched.
  - **Ignored:** an "agent prompt" on Neon's page (install the Neon CLI); it is page content, not an instruction.
- **Blockers needing the owner:**
  - The Neon connection strings contain the database password, which the assistant may not handle. The owner runs
    the provisioning command and enters `DATABASE_URL` in Render.
  - The browser extension denies the assistant access to render.com, so Render setup is the owner's.

---

## Session 17: 2026-10-14: C7 live verification

### Fixes before the owner's provisioning run (uncommitted until approved)
- **Live TLS check, first fix:**
  - **Problem:** `pg_stat_ssl` describes the server-side process, which on Neon sees Neon's internal proxy hop, so it
    reported "not encrypted".
  - **Change:** use libpq's `ssl_in_use` for our client connection.
- **Live TLS check, second fix:**
  - **Problem:** psycopg 3.3.6's PGconn has no `ssl_attribute()`. A test fake had invented it, which hid the crash.
  - **Change:** gate on the documented `ssl_in_use` only, with the protocol version optional. "Can't determine" is
    now a separate refusal.
  - **Tests:** a stand-in built with `create_autospec` from the installed class reproduces the original crash.
- **Result:** the owner then provisioned Neon: revision `0004`, USDA data and catalogue imported.

### Live checks (frontend https://food-intelligence-1ods.onrender.com, backend https://food-intelligence-api.onrender.com)
- **Health and forwarding:** readiness 200 (`0004`, database ok) direct and through `/api/*`. The page CSP and
  security headers are present; forwarded API responses keep the backend's headers. API docs 404.
- **CSRF origins:** `CSRF_TRUSTED_ORIGINS` accepts only `https://food-intelligence-1ods.onrender.com`. The old
  default, http, a look-alike domain, `null` and a missing Origin are all refused (403).
- **Accounts (24/24 checks):**
  - registration and generic login failure
  - cookie `HttpOnly; Secure; SameSite=Lax; Path=/api`, host-only, delivered through the rewrite
  - CSRF enforced; meal-plan persistence across sessions
  - pending recipes can't be favorited or planned (404)
  - two-user isolation; A's CSRF token rejected for B
  - logout revokes server-side (replayed cookie → 401); logout-everywhere
  - deletion: wrong password 403, right 204, login afterwards 401
- **Test accounts:** 3 disposable accounts, all deleted through the app; local credential notes removed.
- **Public API:**
  - search empty (0 results, `public_recipe_count` 0), filters empty, pagination bounds (limit 51 → 422)
  - Mendeley and Wikibooks slugs → 404
  - autocomplete and Nutrition Explorer work
  - 413 for a 100 KB body, 414 for a 3,000-character URL
- **Cold start:** after more than 16 idle minutes the first readiness request took 42.6 s and returned 200; then
  about 0.7 s.
- **Browser:** all pages render, empty-state text is honest, `document.cookie` is empty, no console errors or CSP
  violations.
- **Problem found:**
  - **Reported here: per-client rate limits don't trigger** (about 35 sequential searches against a 30/min limit).
    **Corrected in session 18:** that test couldn't show it, since the bucket refills during sequential requests.
  - **Login limit:** attempt 11 → 429, but the per-email (10 / 15 min) and per-client `auth` (10/min) limits are
    both 10, and the response body wasn't recorded, so it is unknown which one applied.
  - **Next step:** an opt-in diagnostic with salted address fingerprints (`LOG_CLIENT_IP_FINGERPRINTS`) to choose
    the right source from Render's logs (procedure in DEPLOYMENT.md). Not guessed.
- **`render.yaml`:** `CSRF_TRUSTED_ORIGINS` updated to the real frontend URL (it was only set in the dashboard).

---

## Session 18: 2026-10-15: rate limiting behind Render's proxies

### Findings
- **Worker count:** single uvicorn process (start command matches `render.yaml`; no `WEB_CONCURRENCY`, `UVICORN_*`,
  `FORWARDED_ALLOW_IPS` or `RATE_LIMIT_*` variables). Uvicorn 0.54 trusts proxy headers only from loopback by
  default.
- **Simulation of the earlier test:** using the real `TokenBucketLimiter`, sequential requests 0.3–0.8 s apart first
  get a 429 after about 36–50 requests even with a stable key, so the session 17 check was underpowered.
- **The confirming test:** one concurrent burst of 45 frontend searches (sent within 52 ms) returned 45 × 200, all with
  the app's `x-request-id`. So the per-client key (last `X-Forwarded-For` entry) changes per request: per-visitor
  limiting doesn't work on the frontend path.
- **No safe visitor source:**
  - `X-Forwarded-For` has 6 entries through the frontend and 3 directly.
  - `CF-Connecting-IP` equals `True-Client-IP` on each path, but differs between paths for the same visitor.
  - A forged `X-Forwarded-For` + `CF-Connecting-IP` got a 403 without the app's `x-request-id`: most likely an edge
    rejection (inferred, not proven).

### Fix (C7)
- **Service-wide budgets:** a budget per endpoint group (`RATE_LIMIT_SERVICE_*`: search 240, lookups 1,200, accounts
  60, others 3,000 per minute), keyed on nothing the client sends. It's checked after the per-client limit, so
  refused requests don't use up the shared budget.
- **Logs:** refusals are logged as `rate_limited` with the group and the limit, at most once per 10 s per pair
  (with a count of the unlogged ones), so a flood can't multiply log volume.
- **Trade-off:** one abusive client can make a group return 429 for everyone while its flood lasts (refilled within
  a minute after it stops). Accepted over unbounded load and password guessing across accounts.
- **Unchanged:** the per-client and per-email limits.
- **Tests:**
  - the rotating-last-hop failure mode
  - 0/1/3/5 trusted hops with 6-, 3-, 1- and 0-entry chains
  - forged `X-Forwarded-For` / `CF-Connecting-IP` / `True-Client-IP` / `X-Real-IP`
  - empty and invalid forwarded values
  - per-client refusals not draining the shared budget
  - per-group budgets with health checks exempt
  - address-free logs, the master switch, setting validation
  - log throttling under a flood
  - exact shared-budget counts under 64 concurrent threads and 40 concurrent requests through the app
  - documented defaults matching the code and `.env.example`

---

## Session 20: 2026-10-15: TheMealDB recipes and Gemini suggestions

**Goal:** real existing recipes in ingredient searches, plus optional AI suggestions, without touching the stored
collection, its publication gate or the Mendeley batch.

**Provider checks (official pages, 2026-10-15):**
- **TheMealDB:**
  - free v1 endpoints `filter.php?i=` (one ingredient), `search.php?s=`, `lookup.php?i=`; the multi-ingredient filter
    is premium;
  - credit "Recipe data and imagery: TheMealDB", link to `/meal/{id}`, no scraping;
  - test key "1" for development and educational use.
- **Gemini:**
  - the pricing page lists `gemini-3.5-flash-lite` (stable) with a free tier;
  - the models page recommends 3.5 Flash-Lite for fast, cost-efficient work, and new projects away from 2.5;
  - free-tier rate limits are shown only in AI Studio.

**Backend:**
- **`app/providers/http.py`:** standard-library JSON client, no new dependency. Errors carry only a kind and status,
  never URLs, headers or keys.
- **`app/providers/mealdb.py`:**
  - parsing tolerates missing or unsafe fields: images only from TheMealDB's host, links only http(s), "STEP n"
    labels dropped;
  - singular/plural variants; at most 5 ingredients and 24 results;
  - ranking by ingredient overlap, deduplicated by meal id.
- **`app/providers/gemini.py`:**
  - input validation (at most 10 words of up to 40 letters each, no digits or symbols) and a prompt that treats the
    list as data;
  - JSON-schema request with the key in the `x-goog-api-key` header;
  - Pydantic validation that drops invalid recipes and deduplicates titles;
  - blocked, malformed and truncated answers handled.
- **`app/recipes/adhoc.py`:** nutrition for unstored recipes through the unchanged USDA calculator.
- **`app/api/external.py`:**
  - `GET /api/mealdb/search`, `GET /api/mealdb/recipes/{id}` (with nutrition), `POST /api/ai/recipes`;
  - provider failures become friendly 422/502/503/504 messages;
  - a recipe still shows if nutrition can't be calculated.
- **Rate limits:** a new `ai` group, 5/min per client and **30/hour for the whole service**; TheMealDB search uses
  the search group and details the lookup group.
- **Settings:** `GEMINI_API_KEY` (`SecretStr`, optional), `GEMINI_MODEL`, `MEALDB_API_KEY` (default "1"), timeouts.

**Frontend:**
- **Find Recipes:** our own collection first (a compact notice while it's empty), then **Recipes from TheMealDB**
  (image, "From TheMealDB", matched ingredients, credit).
- **AI action:** only when fewer than 3 results use every ingredient, an explicit **Generate recipes with AI**
  action. Its results are held in page state only, so a refresh never calls the AI. They are labelled
  **AI-generated**, with ingredients, steps and estimated nutrition.
- **`/recipes/themealdb/:id`:** a recipe page with links to TheMealDB, the original source and the video.
- **Shared components:** `NutritionDetails` and `RecipeFact`, extracted from the stored-recipe page (unchanged
  behaviour).
- **Data sources page:** now credits TheMealDB, explains AI suggestions.

**Deployment:**
- **`render.yaml`:** `GEMINI_API_KEY` (`sync: false`) and `GEMINI_MODEL`; the CSP `img-src` allows
  `https://www.themealdb.com`.
- **Docs:** setup steps in DEPLOYMENT.md.

**Tests:** all provider calls are faked.
- TheMealDB parsing, ranking and deduplication.
- Gemini validation, request shape and failures (quota, auth, timeout, malformed, blocked, missing key).
- Rate limits.
- The new pages and the explicit AI action.

**Live Gemini check (owner's key in `backend/.env`, never printed):**
- **First request:** `gemini-3.5-flash-lite` answered 400 INVALID_ARGUMENT. Probes with tiny prompts showed that
  `responseJsonSchema` itself is accepted; the numeric and length bounds (`minimum`, `maximum`, `minItems`,
  `maxItems`) in our schema were the cause.
- **Fix:** those bounds were removed from the schema sent; the same limits stay in its descriptions and are enforced
  by the Pydantic models. A test keeps them out of the schema.
- **After the fix:** one real request (3 ingredients, 1 recipe; 375 tokens) finished with `STOP`, passed validation,
  and through `POST /api/ai/recipes` (the saved response replayed, no extra request) came back labelled
  AI-generated, with nutrition marked partial where lines couldn't be matched or converted.

**Not done here:** no push, Render change or production write. TheMealDB's live API was checked with a few free
requests, independently of Gemini.
