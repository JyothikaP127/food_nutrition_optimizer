# Project Plan: Food Intelligence

## Vision

A web application where users enter the ingredients they have, find suitable recipes, understand
their nutrition, save favourites, plan meals and ask an AI assistant food-related questions. It must
be **deployable to production** and reachable over the internet or an intranet, not only on localhost.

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

### Phase 1: Developer tooling and app shell ⏳
- Frontend routing (React Router) and layout: header, navigation, pages for Search / Favourites / Meal plans / Assistant (placeholders)
- Frontend tests (Vitest + React Testing Library)
- Backend linting/formatting (Ruff) and type checking
- Optional: GitHub repository + CI workflow running tests and build on each push

### Phase 2: Database ⏳
- Install PostgreSQL locally (or run it in Docker)
- SQLAlchemy models and session management; Alembic migrations
- Core tables: `ingredients`, `recipes`, `recipe_ingredients`, `nutrition` (per recipe/serving)
- Seed script with a starter recipe dataset (choose source; check licence)
- Health endpoint extended with a database connectivity check (`/api/health/ready`)

### Phase 3: Ingredient-based recipe search ⏳
- API: list/search ingredients (autocomplete); find recipes by ingredients, ranked by match percentage and missing ingredients
- Frontend: ingredient input with chips, results list, recipe detail page
- Tests for ranking logic and endpoints

### Phase 4: Nutrition information ⏳
- Nutrition per recipe and per serving (calories, protein, carbs, fat, fibre…)
- Decide data source: precomputed dataset vs. external nutrition API (e.g. USDA FoodData Central)
- Frontend nutrition panel; filters (e.g. high-protein, calorie range)

### Phase 5: User accounts ⏳
- Registration/login (hashed passwords, JWT or secure session cookies)
- Protected routes in frontend and backend

### Phase 6: Favourites and meal plans ⏳
- Save/unsave favourite recipes
- Weekly meal planner (assign recipes to days/meals) with daily nutrition totals
- Optional: shopping list generated from a meal plan

### Phase 7: AI food assistant ⏳
- Backend chat endpoint calling an LLM provider (API key from environment only, never in the frontend)
- Grounding in the app's recipe/nutrition data where possible; safety disclaimer for health/allergy advice
- Rate limiting and cost controls; frontend chat UI

### Phase 8: Production deployment ⏳
- Dockerfiles for backend and frontend (Nginx serving `dist/` + proxying `/api`)
- `docker-compose.yml` for app + PostgreSQL
- Deploy target (choose: university intranet server, a VPS, or a PaaS such as Render/Railway/Fly.io + managed PostgreSQL)
- HTTPS, production env vars, CORS locked to the real domain, database backups, logging

## Out of scope for now
Mobile apps, payments, social features, image recognition of ingredients (possible future extension).
