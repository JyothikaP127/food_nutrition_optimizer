# Food Intelligence

A full-stack web application to help people cook with what they already have. When finished, users will be able to:

- enter the ingredients they have and find suitable recipes
- see nutrition information (calories, protein, etc.)
- save favourite recipes
- create meal plans

A food-assistant chatbot will be developed separately as a shared component for several projects and
integrated later. It is intentionally **not** part of this codebase yet.

> **Current status: Phase 1, frontend layout and navigation, done.** All pages, routing and the
> design system are in place. Recipe matching, nutrition data, accounts and saving are not
> connected yet; those pages show clearly labelled previews or empty states. See
> [`docs/PROJECT_PLAN.md`](docs/PROJECT_PLAN.md) for the roadmap and
> [`docs/DEVELOPMENT_LOG.md`](docs/DEVELOPMENT_LOG.md) for progress.

## Tech stack

| Layer     | Technology                                                       |
|-----------|------------------------------------------------------------------|
| Frontend  | React 19, TypeScript, Vite 8, Tailwind CSS 4 (`@tailwindcss/vite`), React Router 8 |
| Backend   | Python 3.11, FastAPI, Uvicorn, Pydantic Settings                 |
| Database  | PostgreSQL (SQLAlchemy 2 + psycopg 3), connected from Phase 2    |
| Testing   | pytest + FastAPI TestClient / httpx2 (backend)                   |

## Repository layout

```
.
├── backend/              FastAPI application
│   ├── app/
│   │   ├── main.py       App factory, CORS, router registration
│   │   ├── config.py     Settings loaded from environment / .env
│   │   └── api/health.py GET /api/health
│   ├── tests/            pytest tests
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
├── docs/                 Project plan, architecture, development log
├── sessions/             Exported Claude Code transcripts (one folder per session)
├── scripts/              Helper scripts (transcript → HTML converter)
└── tests/                Future end-to-end / integration tests
```

## Prerequisites

- **Node.js** 22.22+ (required by React Router 8; developed with Node 24) and npm
- **Python** 3.11+
- **Git**
- **PostgreSQL** 15+ (not needed yet; required from Phase 2)

## First-time setup

Run these from the project root in a VS Code PowerShell terminal.

### Backend

```powershell
cd backend
python -m venv .venv                       # skip if .venv already exists
.\.venv\Scripts\python -m pip install -r requirements-dev.txt
Copy-Item .env.example .env                # then edit .env if needed
cd ..
```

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
2. Open http://localhost:8000/api/docs to see the interactive API documentation (Swagger UI).
3. Open http://localhost:5173. The footer's **Status** column should say "All services online".
   If you stop the backend and reload, it shows "Service unavailable" with a Retry button, which
   proves the page really calls the API.
4. Click through the pages in the navigation bar:

   | URL | Page |
   |---|---|
   | `/` | Home: ingredient search, features, healthy eating, nutrition |
   | `/recipes` | Find Recipes: ingredient chips, filters, results layout |
   | `/recipes/example` | Recipe Details: labelled layout example (servings control works) |
   | `/nutrition` | Nutrition Explorer: breakdown layout, serving sizes |
   | `/meal-planner` | Meal Planner: weekly planner (in memory only) |
   | `/favorites` | Favorites: empty state |
   | any other path, e.g. `/xyz` | Not-found page |

## Tests and builds

```powershell
# Backend tests
cd backend
.\.venv\Scripts\python -m pytest -v
cd ..

# Frontend type-check + production build (output in frontend/dist)
cd frontend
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
