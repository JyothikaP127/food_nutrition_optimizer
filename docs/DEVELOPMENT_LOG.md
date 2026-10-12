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
