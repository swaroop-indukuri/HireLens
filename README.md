# HireLens

Resume screener for any job category. The AI rates each criterion and quotes evidence; code
calculates the total; people make every decision. Runs entirely on free tiers
(Supabase + Render for the API + Vercel for the frontend).

See [CLAUDE.md](CLAUDE.md) for the product rules and constraints, and
[docs/SETUP.md](docs/SETUP.md) for click-by-click Supabase and Render setup.

## Layout

| Path | What |
|---|---|
| `backend/` | FastAPI, SQLAlchemy 2, Alembic, pytest |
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

## Screening engine (`backend/app/screening/`)

Pure Python, no database, no network. Wired to the app in later steps.

| Module | Job |
|---|---|
| `redact.py` | Removes name, contact, address, age, gender, religion, caste, marital status and photo lines before any AI call. Contact details are returned separately for the recruiter. Best effort: pattern matching cannot catch everything. |
| `schema.py` | Strict Pydantic models for the AI reply (profile + one rating per criterion). Extra fields, such as a total, are rejected. |
| `quotes.py` | Checks each evidence quote really appears in the resume text. |
| `scoring.py` | Computes the 0-100 total from weights, picks the band, routes unclear must-haves to Review. Never rejects anyone. |
| `flags.py`, `hidden.py` | Prompt-injection phrases; white, tiny or hidden text in PDF and DOCX files. |
| `engine.py` | `screen_resume()` (one AI call; a second only if the reply is invalid JSON) and `rescore()` (new weights, no AI call). |
| `provider.py` | `LLMProvider` protocol and a free `MockProvider`. |

Scoring: `total = sum(weight * rating / 4) / sum(weight) * 100`. Bands: Strong >= 70,
Possible 40-69, Not yet matched < 40, and Review whenever a must-have is unclear. A rating
whose quotes cannot be verified counts as 0 and is flagged.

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
