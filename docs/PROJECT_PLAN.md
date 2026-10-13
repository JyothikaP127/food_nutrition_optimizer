# Project Plan: Food Intelligence

## Vision

A web application where users enter the ingredients they have, find suitable recipes, understand
their nutrition, save favourites and plan meals. It must be **deployable to production** and reachable
over the internet or an intranet, not only on localhost.

**Chatbot boundary:** a food-assistant chatbot will be developed **separately**, as one common, reusable
component for the student's three projects, and integrated later (Phase 7). Until then, no chatbot code,
UI or placeholder belongs in this repository.

## Working method

- Build **incrementally**: one phase (or part of a phase) per session, each ending in a working, tested state.
- Each session: read `DEVELOPMENT_LOG.md` → agree on the session goal → implement → test → update docs → export transcript.
- Keep `main` deployable. Commit small, meaningful changes.

## Course requirement: session transcripts

At the **end of every development session**:

1. Run `/export transcript.md` in Claude Code.
2. Move the file to `sessions/YYYY-MM-DD/transcript.md`.
3. Convert it into a **standalone, clickable HTML page** with **turns numbered sequentially** and
   **responses collapsed by default**: `python scripts/transcript_to_html.py sessions/YYYY-MM-DD/transcript.md`.
4. Add an entry to `docs/DEVELOPMENT_LOG.md` and commit both files.

Details: `sessions/README.md`.

## Phases

Status: ✅ done · 🔄 in progress · ⏳ not started

### Phase 0: Foundation ✅
- Folder structure (frontend, backend, docs, tests, sessions, scripts)
- React + Vite + TypeScript + Tailwind CSS v4 frontend
- FastAPI backend in a virtual environment, settings from environment variables
- `GET /api/health` endpoint + pytest tests
- Dev proxy so the frontend calls the backend at `/api/...`
- `.gitignore`, `.env.example`, Git repository, README, docs
- Transcript → HTML converter script

### Phase 1: Frontend layout, navigation and page structure ✅
- Client-side routing with React Router 8: Home, Find Recipes, Recipe Details (`/recipes/:id`), Nutrition
  Explorer, Meal Planner, Favorites, not-found page and a route error page; pages are code-split
- Design system: Tailwind v4 theme tokens (palette + fonts), Button/ButtonLink, Container, PageHeader, Chip,
  Icon set, Empty/Error/Loading/Preview states, hand-made SVG food illustrations
- Responsive navbar (menu button below 1024 px, Escape and route change close it), skip link, footer with live API status
- Working UI without backend features: ingredient chip input, recipe search + filters stored in the URL,
  servings stepper, serving-size selector, in-memory weekly meal planner
- No invented data: recipe/nutrition areas show labelled layout examples, "—" values or empty states

### Phase 1b: Testing and tooling 🔄
- ✅ Frontend tests (Vitest + Testing Library): 42 tests in C2 (API client, `useApi`, ingredient input, navbar,
  Home, Find Recipes, Recipe Details, Nutrition Explorer)
- ⏳ Meal-planner component tests (with C5, when it becomes persistent)
- ✅ Backend linting with Ruff (C4; `backend/ruff.toml`, lint only). ⏳ Static type checking (mypy) not set up
- Optional: CI workflow running tests, lint and build on each push

### Phase 2: Database and data layer ✅ (committed as `85e6d27`)
Done (tested against a temporary PostgreSQL 18.6 instance):
- ✅ PostgreSQL 18.6 installed by the user; idempotent local setup script (role `food_intelligence_app`,
  databases `food_intelligence` and `food_intelligence_test`)
- ✅ Settings with separate app / migration / test URLs; engine and session module; Neon pooled vs direct handling
- ✅ SQLAlchemy models and Alembic migration `0001` (17 tables: sources and releases, units, nutrients, foods,
  food nutrients, food portions, ingredients, aliases, ingredient→food mappings, recipes, ingredient lines,
  instructions, cuisines, courses, diet tags)
- ✅ USDA FoodData Central download (Foundation 2026-04-30, SR Legacy 2018-04) with checksums, and a re-runnable
  importer (8,262 foods, 54,962 nutrient values, 14,636 portions) with documented energy and sugars rules
- ✅ Recipe ingredient-line parser (no guessing) and publication-status rules (unapproved sources hidden)
- ✅ Mendeley dataset: provenance investigated (see `docs/DATA_SOURCES.md`); local-only evaluation importer
  (stores everything as `pending_review`)
- ✅ Local databases created by the user. `food_intelligence` migrated to `0001` and the USDA data imported
  (8,262 foods, 54,962 nutrient values, 14,636 portions; re-import verified idempotent)
- ✅ `GET /api/health/ready`: 200 only if the database answers and the schema is at the Alembic head, otherwise 503

- ✅ Migration `0002` (full precision for nutrient values, exact unit factors) applied locally; USDA re-imported with
  pinned SHA-256 verification; 0 values differ from the published archives
- ✅ Ingredient catalogue `indian-ingredients-v1`: 82 ingredients, 327 aliases, 65 verified USDA mappings, 17 unresolved
- ✅ Parser fixes ("Cloves (Laung)", "Salt to taste", no crash on "1/0"); unapproved recipes can't be shown in staging either
- ✅ Tests: 77 passed against `food_intelligence_test`

Remaining (blockers for publishing recipes, not for starting Phase 3 locally):
- ⏳ **Public recipe source.** Mendeley needs written permission from Archana's Kitchen. Alternative to
  evaluate: IndicRecipeNutri's factual layer (CC BY-NC-SA 4.0, no instructions). Fallback: Wikibooks. See `docs/DATA_SOURCES.md`.
- ⏳ Owner review of the 65 catalogue mappings; dal/curry leaves/jaggery/paneer need a defensible nutrition source
- Later (Phases 5–6): users, favorites and meal-plan tables (design in `docs/ARCHITECTURE.md`)

### Phase 3: Recipe search and nutrition integration 🔄 (implemented locally; C1 fixes applied; awaiting review/commit)
- ✅ API: ingredient autocomplete (aliases), recipe search with explainable ranking, filters from real data, details,
  recipe nutrition, USDA food search/nutrition; visibility enforced everywhere (unpublished recipes return 404)
- ✅ Exact-match linking of recipe lines to the catalogue; catalogue v2 (89 ingredients, 68 verified, 21 unresolved)
- ✅ Nutrition engine (Phase 4 core): exact/estimated grams, complete/partial/unavailable status, never treats missing as 0
- ✅ Frontend: central API client; Find Recipes, Recipe Details and Nutrition Explorer use real data, with loading,
  empty, error and "collection being expanded" states
- ✅ Tests: 99 backend tests (22 new for the API, ranking, nutrition and visibility)
- ⏳ **Blocker for public recipes:** no approved recipe source (see `docs/DATA_SOURCES.md` §5)
- ⏳ Catalogue coverage: ~70% of recipe lines link; dals, curry leaves, jaggery and paneer still have no nutrition source
- ⏳ Count units ("2 onions") and ambiguous portions can't be converted, so most recipe totals are partial

### Pre-Phase-4 completion checkpoints (agreed 2026-10-13)
Decisions: non-commercial academic project; built-in email/password accounts (secure hashing, httpOnly session
cookies, CSRF protection, login rate limiting) pulled forward before Phase 4; Render + a separate Neon production
database (no custom domain yet; the owner creates the cloud resources); water and salt are configurable pantry staples;
Vitest + Testing Library for frontend tests (Playwright optional); the transcript is exported at the end of the project.
- **C1** ✅ (awaiting review): Phase 3 fixes (optional-line qualification, fail-safe `ENVIRONMENT`, Render override
  refusal, bounded diet filters, recipe-view reset) and the pantry-staples rule
- **C2** ✅ committed `ea36cfd`: Vitest + Testing Library (42 tests), frontend review fixes (ingredient autocomplete,
  page numbers in the URL, focus after search, readable single-paragraph instructions, h1 on the not-found page,
  `useApi` stale-response fix). Backend lint (Ruff) moved to C4.
- **C3** ✅: repeatable coverage measurement (`app.evaluation`); catalogue v3, reviewed by the owner (77 verified,
  7 still proposed, 42 unresolved; garlic → SR with "1 clove = 3 g"; Kashmiri chilli no longer cayenne); parser fixes
  (spaced fractions, "(optional)"); calculator: published clove/sprig weights, density-checked volume scaling,
  SR "tablespoon" portions, exact portion ratios; 16 golden nutrition tests on real USDA records.
  Linking 70.4% → 80.5%; recipes with complete energy still 0.
- **C4** ✅ (awaiting review): `render.yaml` (validated against Render's schema) and `docs/DEPLOYMENT.md`; fail-safe
  production settings (TLS database URL, no debug, explicit https CORS); security headers (API and static site CSP);
  in-process rate limiting (429), request-size limits (413/414); redacted JSON logs and safe error responses; Ruff;
  production-mode smoke test and a browser CSP check. **Not deployed**: the owner creates Neon/Render (DEPLOYMENT.md).
- **C5** ✅ (awaiting review): email/password accounts (Argon2id, httpOnly server-side sessions, CSRF token + Origin
  check, generic errors, rate limits, account deletion), migration `0003` (additive), persistent favorites and meal
  plans with ownership and visibility checks, sign-in/register/account pages, favorites and planner on the API.
  Verified in a browser end to end (local). Not deployed.
- **C6** ✅ (awaiting review): source permission reviews (migration `0004`, append-only review records, CHECK
  constraint, visibility requires a verified permission), `python -m app.sources` (review/publish/approve/unpublish);
  Wikibooks licence verified and importer built (pinned snapshot, per-recipe attribution, licence link); 25 recipes
  imported locally as pending. Mendeley and Wikibooks both stay hidden: their reviews are `pending` until the owner's
  evidence (Archana's Kitchen) or decision (Wikibooks share-alike) is recorded.
- **C7** 🔄 Deployment and handover. Checklist:
  - ✅ C6 committed (`65b8d46`)
  - ✅ local search verified with real data: development override, Mendeley + 25 Wikibooks recipes
  - ✅ Wikibooks per-recipe provenance review (25 clean, 3 excluded); `recipesummary` spelling fix
  - ✅ production audit; app accepts Neon `postgresql://` URLs
  - ✅ guarded `python -m app.provision` (database) and `app.provision wikibooks` (typed licence acceptance)
  - ✅ Neon project `food-intelligence` created (free plan, Singapore, Postgres 18, empty)
  - ⏳ owner: run `python -m app.provision` (needs the Neon connection string, which the assistant may not handle)
  - ⏳ owner: create the Render Blueprint and enter `DATABASE_URL` (render.com is not accessible to the assistant)
  - ⏳ live verification: pages, API, accounts, cookies, CSRF through the rewrite, rate limits, proxy hops, cold start
  - ⏳ optional owner decision: publish Wikibooks (`app.provision wikibooks`) so the deployed search has results
  - ⏳ final documentation, transcript export (end of project)

### Phase 4: Nutrition information (remaining) ⏳
- Nutrition-based filters (e.g. high-protein, calorie range) once totals are complete enough to filter on
- Owner review of catalogue mappings (C3 proposals: `docs/CATALOG_REVIEW.md`); defensible sources for the unresolved
  Indian staples (dals, curry leaves, paneer, jaggery…), which block complete recipe totals

### Phase 5: User accounts ✅ (C5)
- ✅ Registration/login/logout/account deletion: Argon2id, server-side sessions in httpOnly cookies, CSRF protection
- ✅ Account-only pages and API endpoints; the backend is authoritative
- ⏳ Optional later: password change/reset (needs an email service; not in scope)

### Phase 6: Favourites and meal plans 🔄
- ✅ Save/unsave favourite recipes (C5)
- ✅ Weekly meal planner with notes, saved recipes and servings, persisted per account (C5)
- ⏳ Daily nutrition totals for planned meals: deferred until recipe nutrition is complete enough (Phase 4)
- Optional: shopping list generated from a meal plan

### Phase 7: Shared chatbot integration ⏳
- The chatbot is built **outside this project** as a common, reusable component for three projects
- This phase only integrates it: embed its UI and connect it to this app's recipe/nutrition data as agreed
- Any provider keys stay on a backend, from environment variables only, never in the frontend

### Phase 8: Production deployment ⏳
- Dockerfiles for backend and frontend (Nginx serving `dist/` + proxying `/api`)
- `docker-compose.yml` for app + PostgreSQL
- Deploy target (choose: university intranet server, a VPS, or a PaaS such as Render/Railway/Fly.io + managed PostgreSQL)
- HTTPS, production env vars, CORS locked to the real domain, database backups, logging

## Out of scope for now
Mobile apps, payments, social features, image recognition of ingredients (possible future extension).
