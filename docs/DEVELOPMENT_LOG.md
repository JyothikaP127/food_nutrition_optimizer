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
