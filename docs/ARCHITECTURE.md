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
- **State in the URL:** the recipe search (ingredients, cuisine, diets, max time) is encoded in query
  parameters, so searches are linkable and survive reloads and the back button.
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
- **PostgreSQL**, accessed with SQLAlchemy 2 and the psycopg 3 driver
  (`postgresql+psycopg://...` URLs). Schema changes will be managed with Alembic migrations.
- Not connected yet (Phase 2). `DATABASE_URL` is already part of the settings.

## API conventions
- JSON over HTTP, prefix `/api`, plural resource nouns (e.g. `/api/recipes`, `/api/ingredients`).
- Pydantic models define every request/response, so OpenAPI docs are generated automatically.
- `GET /api/health`: liveness check (no external dependencies). Phase 2 will add a readiness check
  that also verifies the database.

## Configuration

| Variable | Where | Purpose |
|---|---|---|
| `APP_NAME`, `ENVIRONMENT`, `DEBUG` | backend | Basic app metadata/behaviour |
| `CORS_ORIGINS` | backend | Comma-separated browser origins allowed to call the API |
| `DATABASE_URL` | backend | PostgreSQL connection string (secret) |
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
4. **PostgreSQL**: managed service or a container with a persistent volume and backups.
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
