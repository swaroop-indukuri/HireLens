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

## Accounts, organisations and isolation (Step 2)

- Sign-up and sign-in use Supabase Auth (email and password). The browser holds the session;
  the API only ever receives a bearer token and verifies it against the project's public keys
  (ES256 via JWKS). Passwords never reach the API.
- `POST /auth/bootstrap` turns the first sign-up into an organisation plus an admin. With
  `ALLOW_ORG_SIGNUP=false` (default) later sign-ups are told to ask for an invite (invites
  come in a later step). `true` lets everyone create their own organisation.
- Roles: `admin`, `recruiter`, `viewer`. Viewers read only; `/org/users` and `/audit` are
  admin only.
- Tenancy: every tenant table has `org_id`; children use composite foreign keys
  `(org_id, parent_id)`; code reads data only through `app/scoping.py`; `org_id` always comes
  from our `users` table, never from the request. Tests cover every table and endpoint with
  two organisations.
- Row level security is enabled on every table by migration `0002`, with `anon` and
  `authenticated` privileges revoked, so Supabase's public REST API returns nothing. The API
  connects as the table owner and enforces tenancy itself.
- Demo: the "Try demo" button signs in a shared viewer account (`VITE_DEMO_EMAIL`,
  `VITE_DEMO_PASSWORD`) that belongs to an organisation flagged `is_demo`; every write is
  refused. Create it with `python -m app.seed_demo` (see `.env.example`).
- Migrations: `cd backend && alembic upgrade head`.
- Tests run on in-memory SQLite. `tests/test_postgres_rls.py` checks RLS on a real Postgres
  and runs only when `TEST_DATABASE_URL` is set.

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
