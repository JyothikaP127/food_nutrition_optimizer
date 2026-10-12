# Cross-cutting tests

Unit tests live next to the code they test:

- **Backend:** `backend/tests/` (pytest). Run with `cd backend; .\.venv\Scripts\python -m pytest`.
- **Frontend:** `frontend/src/**/*.test.tsx` (Vitest, to be added in Phase 1).

This top-level `tests/` folder is reserved for **end-to-end and integration tests** that
exercise the frontend and backend together, e.g. Playwright browser tests and API smoke
tests against a deployed environment. They will be added once real user flows exist (see
`docs/PROJECT_PLAN.md`).
