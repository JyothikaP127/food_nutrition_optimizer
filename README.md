# Food Intelligence

A full-stack web application to help people cook with what they already have. When finished, users will be able to:

- enter the ingredients they have and find suitable recipes
- see nutrition information (calories, protein, etc.)
- save favourite recipes
- create meal plans

A food-assistant chatbot will be developed separately as a shared component for several projects and
integrated later. It is intentionally **not** part of this codebase yet.

> **Current status: Phase 3 (recipe search and nutrition) implemented locally, not yet committed.** Ingredient-based
> recipe search, recipe details, recipe nutrition and a USDA-backed Nutrition Explorer work end to end. **No recipe
> source is approved for publication yet**, so the public recipe list is empty by design (see `docs/DATA_SOURCES.md`).
> Favorites and meal plans aren't persisted yet (they need user accounts, Phase 5). See
> [`docs/PROJECT_PLAN.md`](docs/PROJECT_PLAN.md) for the roadmap and
> [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md) for progress.

## Tech stack

| Layer     | Technology                                                       |
|-----------|------------------------------------------------------------------|
| Frontend  | React 19, TypeScript, Vite 8, Tailwind CSS 4 (`@tailwindcss/vite`), React Router 8 |
| Backend   | Python 3.11, FastAPI, Uvicorn, Pydantic Settings                 |
| Database  | PostgreSQL 18 (local) / Neon (production), SQLAlchemy 2, psycopg 3, Alembic |
| Testing   | pytest + FastAPI TestClient / httpx2 (backend)                   |

## Repository layout

```
.
├── backend/              FastAPI application
│   ├── app/
│   │   ├── main.py       App factory, CORS, router registration
│   │   ├── config.py     Settings loaded from environment / .env
│   │   ├── db.py         Engine/session (app URL vs migration URL)
│   │   ├── models/       SQLAlchemy models (sources, nutrition, ingredients, recipes)
│   │   ├── importers/    fdc.py (USDA), mendeley_recipes.py (local evaluation only)
│   │   ├── recipes/      Ingredient-line parser, publication (visibility) rules
│   │   ├── reference_data.py  Units, nutrients, USDA source records
│   │   ├── nutrition_rules.py Documented energy/sugars selection rules
│   │   └── api/health.py GET /api/health
│   ├── alembic/          Database migrations (alembic.ini in backend/)
│   ├── scripts/setup_local_db.sql  One-time local role + database creation
│   ├── data/raw/         Downloaded datasets (git-ignored)
│   ├── tests/            pytest tests (DB tests use TEST_DATABASE_URL only)
│   ├── requirements.txt  Runtime dependencies
│   ├── requirements-dev.txt  + test dependencies
│   └── .env.example      Template for backend/.env
├── frontend/             React + Vite + TypeScript + Tailwind
│   ├── src/main.tsx      Entry point (mounts the router)
│   ├── src/router.tsx    Route table (pages are code-split)
│   ├── src/pages/        One component per page
│   ├── src/components/   Layout (navbar, footer), UI kit, shared widgets
│   ├── src/lib/          API client, search/URL helpers, style helpers
│   ├── src/index.css     Tailwind import + design tokens (colours, fonts)
│   ├── vite.config.ts    Tailwind plugin + /api dev proxy
│   └── .env.example      Template for frontend/.env.local
├── docs/                 Project plan, architecture, data sources, development log
├── sessions/             Exported Claude Code transcripts (one folder per session)
├── scripts/              Helper scripts (transcript → HTML converter)
└── tests/                Future end-to-end / integration tests
```

## Prerequisites

- **Node.js** 22.22+ (required by React Router 8; developed with Node 24) and npm
- **Python** 3.11+
- **Git**
- **PostgreSQL** 18 (developed with 18.6). Its `bin` folder needs to be on PATH for `psql`, or call it by full path.

## First-time setup

Run these from the project root in a VS Code PowerShell terminal.

### Backend

```powershell
cd backend
python -m venv .venv                       # skip if .venv already exists
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env                # then edit .env (see "Database" below)
cd ..
```

### Database (local PostgreSQL)

1. Create the app role and the two local databases. This is safe to re-run; it never drops anything.
   It asks for the `postgres` password, then for a new password for `food_intelligence_app`.
   Use letters and digits only.
   ```powershell
   & "C:\Program Files\PostgreSQL\18\bin\psql.exe" -h localhost -U postgres -d postgres -f backend\scripts\setup_local_db.sql
   ```
2. In `backend\.env`, put that password into `DATABASE_URL` and `TEST_DATABASE_URL` (see `.env.example`).
3. Create the tables and import USDA nutrition data. The raw files must be in `backend\data\raw\usda_fdc\`;
   see `docs/DATA_SOURCES.md` for the URLs and checksums.
   ```powershell
   cd backend
   .\.venv\Scripts\python -m alembic upgrade head
   .\.venv\Scripts\python -m app.importers.fdc          # ~40 s; safe to re-run; verifies each archive's SHA-256 first
   .\.venv\Scripts\python -m app.importers.ingredients  # curated Indian ingredient list + verified USDA mappings
   cd ..
   ```
4. Optional, **local evaluation only**: the Mendeley Indian recipes dataset. Its rights are unresolved,
   so it's stored as `pending_review` and never shown unless `ALLOW_UNAPPROVED_RECIPE_SOURCES=true`.
   ```powershell
   cd backend
   .\.venv\Scripts\python -m app.importers.mendeley_recipes   # ~150 s; refuses non-local or production targets
   .\.venv\Scripts\python -m app.importers.link_ingredients   # links recipe lines to catalogue ingredients (exact matches)
   .\.venv\Scripts\python -m app.evaluation                  # read-only coverage report (see docs/NUTRITION_METHOD.md)
   cd ..
   ```
   Optional: Wikibooks Cookbook recipes (CC BY-SA 4.0; also stored as `pending_review`), and the permission tool:
   ```powershell
   cd backend
   .\.venv\Scripts\python -m app.importers.wikibooks fetch    # pins page revisions into data\raw\wikibooks (network)
   .\.venv\Scripts\python -m app.importers.wikibooks import   # local database only (unless --allow-remote)
   .\.venv\Scripts\python -m app.sources show                 # permission and publication status of every source
   cd ..
   ```
   No recipe is public until its source's permission review is verified and it is published: see
   `docs/SOURCE_REVIEW.md`.
   To browse these recipes locally, set `ALLOW_UNAPPROVED_RECIPE_SOURCES=true` in `backend\.env` (development only;
   the app refuses to start with it in staging/production) and restart the backend. Never deploy with it.

| Database | Used by | Configured in |
|---|---|---|
| `food_intelligence` (local) | the app, migrations, importers | `DATABASE_URL` (+ optional `MIGRATION_DATABASE_URL`) |
| `food_intelligence_test` (local) | pytest only | `TEST_DATABASE_URL` |
| Neon project (owner creates it; see `docs/DEPLOYMENT.md`) | production | Render: pooled `DATABASE_URL` (secret); direct `MIGRATION_DATABASE_URL` only in your own shell for migrations |

Configuration notes: `ENVIRONMENT` defaults to **production** when unset, so keep `ENVIRONMENT=development` in your local
`backend\.env`. `PANTRY_STAPLES` (default `water,salt`) lists ingredients that recipe search never counts as missing.

Production is populated only by `alembic upgrade head` and the checksum-verified USDA importer. **Never** restore
a local database dump there: local databases may contain unapproved recipe data (see `docs/DATA_SOURCES.md`).

**Accounts** (C5): visitors can register with email and password, then save favorites and meal plans to their
account. Public recipe search and the Nutrition Explorer work without an account. Sessions use an httpOnly cookie
and CSRF protection; passwords are hashed with Argon2id. Details: `docs/ARCHITECTURE.md`, "Accounts".

**Deployment** (Render + Neon) is prepared but not done: `render.yaml` and the step-by-step guide in
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md). In staging/production the backend refuses to start with unsafe settings
(no TLS database URL, `DEBUG`, wildcard/http CORS, test database configured, unapproved sources enabled).

> If you'd rather "activate" the venv (`.\.venv\Scripts\Activate.ps1`) and PowerShell blocks
> scripts, run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` once. The commands in this
> README call `.venv\Scripts\python` directly, so activation is optional.

### Frontend

```powershell
cd frontend
npm install
Copy-Item .env.example .env.local          # optional; defaults work locally
cd ..
```

## Running locally

Use **two terminals** (in VS Code, open a second one with the `+` button in the terminal panel).

**Terminal 1: backend** (http://localhost:8000)

```powershell
cd backend
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

**Terminal 2: frontend** (http://localhost:5173)

```powershell
cd frontend
npm run dev
```

### Verify it works

1. Open http://localhost:8000/api/health. You should see
   `{"status":"ok","service":"Food Intelligence API","version":"0.1.0","environment":"development"}`.
2. Open http://localhost:8000/api/health/ready. With the database migrated you should see
   `{"status":"ready","database":"ok","schema_revision":"0004","expected_revision":"0004"}` (HTTP 200).
   If the database is unreachable, unconfigured or not migrated, it returns HTTP 503 with the reason.
3. Open http://localhost:8000/api/docs to see the interactive API documentation (Swagger UI).
4. Open http://localhost:5173. The footer's **Status** column should say "All services online".
   If you stop the backend and reload, it shows "Service unavailable" with a Retry button, which
   proves the page really calls the API.
5. Click through the pages in the navigation bar:

   | URL | Page |
   |---|---|
   | `/` | Home: ingredient search, features, healthy eating, nutrition |
   | `/recipes?ingredient=onion&ingredient=tomato` | Find Recipes: real search. With no approved recipes it shows "Our recipe collection is being expanded" |
   | `/recipes/<slug>` | Recipe Details with nutrition (only for visible recipes; otherwise "Recipe not found") |
   | `/nutrition` | Nutrition Explorer: search USDA foods (e.g. "lentils"), pick an amount, see values |
   | `/meal-planner` | Meal Planner: weekly planner (in memory only) |
   | `/favorites` | Favorites: empty state |
   | any other path, e.g. `/xyz` | Not-found page |

## Tests and builds

```powershell
# Backend tests. Database tests run only if TEST_DATABASE_URL is set; otherwise they are skipped.
cd backend
.\.venv\Scripts\python -m pytest -v
.\.venv\Scripts\python -m ruff check .     # lint (config: backend/ruff.toml)
.\.venv\Scripts\python -m alembic check      # models and migrations in sync
.\.venv\Scripts\python -m tests.verify_golden_records   # golden-test USDA records match the local import (read-only)
cd ..

# Frontend unit/component tests (Vitest + Testing Library, mocked API), type-check + build, lint
cd frontend
npm test
npm run build
npm run lint
cd ..
```

## How frontend and backend communicate

- The frontend always calls relative URLs such as `/api/health`.
- **Locally**, the Vite dev server proxies `/api/*` to `http://localhost:8000` (see `frontend/vite.config.ts`).
- **In production**, a reverse proxy (e.g. Nginx) serves the built frontend and forwards `/api/*` to
  the backend on the same domain, so no CORS is needed. If the API is hosted on a different
  domain instead, set `VITE_API_BASE_URL` at build time and add the frontend URL to `CORS_ORIGINS`
  in the backend.

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for details and the deployment plan.

## Configuration and secrets

- Configuration comes only from environment variables (or a local `.env` file, which is git-ignored).
- `backend/.env.example` and `frontend/.env.example` list every variable. Copy them, don't edit them in place.
- **Never commit real passwords, API keys or database credentials.** Frontend `VITE_*` variables
  are embedded in the public JavaScript bundle, so they must never contain secrets.

## Session records (course requirement)

At the end of **every** development session, export the Claude Code conversation and convert it to a
standalone HTML page with sequentially numbered turns and responses collapsed by default:

```powershell
# inside Claude Code
/export transcript.md

# then in the terminal
New-Item -ItemType Directory -Force sessions\YYYY-MM-DD
Move-Item transcript.md sessions\YYYY-MM-DD\transcript.md
python scripts\transcript_to_html.py sessions\YYYY-MM-DD\transcript.md
```

Full procedure: [`sessions/README.md`](sessions/README.md).
