# HireLens

Resume screener for any job category. The AI rates each criterion and quotes evidence; code
calculates the total; people make every decision. Runs entirely on free tiers
(Supabase + Render for the API + Vercel for the frontend).

See [CLAUDE.md](CLAUDE.md) for the product rules and constraints, and
[docs/SETUP.md](docs/SETUP.md) for click-by-click Supabase and Render setup.

## Layout

| Path | What |
|---|---|
| `backend/` | FastAPI, SQLAlchemy 2, Alembic, pytest, Dockerfile |
| `frontend/` | React, Vite, TypeScript, Tailwind, TanStack Query, React Router |
| `render.yaml` | Render Blueprint (API web service) |
| `frontend/vercel.json` | Vercel config (SPA rewrite) |
| `.github/workflows/ci.yml` | Lint and tests for both halves |

## Run locally

Backend (Python 3.12):

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows; use `source .venv/bin/activate` on macOS/Linux
pip install -r requirements-dev.txt
cp ../.env.example .env       # then edit DATABASE_URL (or leave it for a local SQLite file)
uvicorn app.main:app --reload
```

Open http://localhost:8000/health. Without `DATABASE_URL` set it uses a local SQLite file so
`/health` works out of the box. Real Postgres is required from Step 2 onward.

Frontend (Node 22+):

```bash
cd frontend
cp .env.example .env
npm install
npm run dev
```

Open http://localhost:5173/status.

## Checks

```bash
cd backend  && ruff check . && pytest -q
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

## Environment variables

See [.env.example](.env.example), [frontend/.env.example](frontend/.env.example) and the table
in [docs/SETUP.md](docs/SETUP.md). Never commit `.env`.

## Free-tier notes

- The Render free API sleeps after ~15 minutes idle; the first request takes 30-60 s. The
  Status page keeps retrying while it wakes.
- Local files are lost on restart, so uploads will go to Supabase Storage (later steps).
