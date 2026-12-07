# Deploy HireLens from scratch (all free tiers)

About 45 minutes. Do the parts in order. Anything in `<angle brackets>` is yours to fill in.
Never paste a secret into chat, a commit or a screenshot.

What runs where:

| Piece | Service | Free-tier behaviour |
|---|---|---|
| Database, login, resume files | Supabase | Pauses after a week of no use; restore from the dashboard |
| API and the processing queue | Render web service | Sleeps after ~15 min idle; first request takes 30-60 s |
| Website | Vercel Hobby | Always on |
| AI | Google Gemini (AI Studio key) | Daily and per-minute limits; the app throttles and pauses |

## Part 1. Supabase

### 1.1 Project and database URL
1. https://supabase.com > **New project**. Name `hirelens`, free plan, region near Render's
   Singapore (**Southeast Asia (Singapore)**). Generate a database password and save it in a
   password manager.
2. Click **Connect** (top bar) > **Session pooler** > copy the URI. Put your password in place of
   `[YOUR-PASSWORD]`; URL-encode special characters (`#` becomes `%23`, `@` becomes `%40`).
   This is `DATABASE_URL`.
   - If you ever pasted your password anywhere public (including chat), reset it now:
     **Project Settings > Database > Reset database password**, then rebuild the URL.

### 1.2 API values
**Project Settings > API Keys** (the labels move; look for these three):
- **Project URL**: `https://<ref>.supabase.co`. This is `SUPABASE_URL` / `VITE_SUPABASE_URL`.
- **Publishable (anon) key**: safe in the browser. This is `VITE_SUPABASE_ANON_KEY`.
- **Secret (service_role) key**: **server only**. This is `SUPABASE_SERVICE_KEY`. It goes into
  Render and nowhere else.

Login tokens are checked with the project's public signing keys, so no JWT secret is needed.
If **Project Settings > JWT Keys** offers ECC (P-256), use it (the app accepts asymmetric keys only).

### 1.3 Private storage bucket for resumes
1. **Storage > New bucket**. Name exactly `resumes`. Leave **Public bucket** **off**. Create.
2. Do not add any policies. The API reaches it with the secret key; browsers cannot.

### 1.4 Login settings
**Authentication > Sign In / Providers**: keep **Email** on.
**Authentication > URL Configuration**: set **Site URL** to your Vercel URL (you get it in
Part 3; come back and set it) and add the same URL under **Redirect URLs**.
For a first test it is simplest to turn **Confirm email** off (Authentication > Sign In /
Providers > Email). Turn it on again once you have set up Supabase's email limits, because the
free built-in mailer only sends a few emails per hour.

The tables are created by the API itself on start (migrations). You do not run SQL by hand.

## Part 2. Render (API)

1. https://render.com > sign up with GitHub > **New +** > **Blueprint** > choose the HireLens
   repo > connect. If you already created `hirelens-api`, open it, then **Settings** > check
   *Start Command* is `alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   (updating the Blueprint from the repo does it for you).
2. Fill the values it asks for (or add them under **hirelens-api > Environment**):

| Key | Value |
|---|---|
| `DATABASE_URL` | the session pooler URI from 1.1 |
| `SUPABASE_URL` | Project URL from 1.2 |
| `SUPABASE_SERVICE_KEY` | secret key from 1.2 |
| `FRONTEND_ORIGIN` | your Vercel URL, exactly, no trailing slash (a placeholder for now) |
| `GEMINI_API_KEY` | from https://aistudio.google.com/apikey (Part 4) |

   The rest (`STORAGE_BACKEND=supabase`, bucket, model, limits, a generated `FILE_LINK_SECRET`)
   come from `render.yaml`.
3. Deploy. Watch **Logs**: you should see Alembic apply migrations 0001 to 0004, then
   `Application startup complete`.
4. Open `<api-url>/health`. Expect `{"status":"ok","database":"ok",...}`.
   (First call after idle takes up to a minute.)

## Part 3. Vercel (website)

1. https://vercel.com > **Add New > Project** > import the repo (or open your existing project >
   **Settings**).
2. **Root Directory**: `frontend`. Framework: Vite.
3. **Environment Variables** (all environments):

| Key | Value |
|---|---|
| `VITE_API_URL` | Render API URL, no trailing slash |
| `VITE_SUPABASE_URL` | Project URL |
| `VITE_SUPABASE_ANON_KEY` | publishable (anon) key. **Never the secret key** |
| `VITE_DEMO_EMAIL`, `VITE_DEMO_PASSWORD` | the demo user (Part 5); leave empty to hide the demo |

4. Deploy (or **Deployments > Redeploy**; these values are baked in at build time).
5. Copy the production domain (**Domains**, not a per-deployment URL).
6. Back in Render, set `FRONTEND_ORIGIN` to that URL, save (it redeploys). Back in Supabase
   (1.4) set the Site URL and Redirect URL to it.
7. Open `<vercel-url>/status`. It should say **API healthy**.

## Part 4. Gemini key
1. https://aistudio.google.com/apikey > **Create API key**. Copy it into Render as
   `GEMINI_API_KEY`. Never put it in Vercel or the repo.
2. In AI Studio, open the usage/limits page and note your free-tier requests per minute and per
   day. If they are lower than the defaults, lower `AI_REQUESTS_PER_MINUTE` and `AI_DAILY_LIMIT`
   in Render (defaults 6 and 100). Check the model name against Google's current docs and change
   `GEMINI_MODEL` if it has been renamed.

## Part 5. First admin, demo, and smoke test

### 5.1 Your admin account
Open the site > **Sign up** with your email. The first real sign-up creates your organisation and
makes you admin. Everyone after needs an invite (`ALLOW_ORG_SIGNUP=false`), so do this before you
share the link.

### 5.2 Demo account (optional but recommended)
1. Supabase > **Authentication > Users > Add user > Create new user**. Email
   `demo@<your-domain>`, a password, **Auto Confirm User** on. Copy the user's **UID**.
2. Put the email and password in Vercel as `VITE_DEMO_EMAIL` / `VITE_DEMO_PASSWORD` and redeploy.
   (These are public by design: the demo account is read-only inside a flagged demo organisation.)
3. Load demo data. From the `backend` folder on your computer, in your own terminal (the values
   stay in that terminal and are not saved to a file):

```powershell
$env:DATABASE_URL = "<session pooler URI>"
$env:DEMO_AUTH_USER_ID = "<UID from step 1>"
$env:DEMO_EMAIL = "demo@<your-domain>"
.\.venv\Scripts\python -m app.seed_demo
```

### 5.3 Smoke test (about 10 minutes)
Tick each one on the live site:
- [ ] `/status` says API healthy.
- [ ] Sign in as admin. Jobs page loads (first load may show "server is waking up").
- [ ] New job > pick the **Mechanical Technician** template > Save.
- [ ] On the job, upload 2-3 PDF/DOCX resumes. The progress bar moves; files show **Scored**.
- [ ] Candidates tab: a ranked list. Open one: breakdown beside the resume, evidence highlighted.
- [ ] Change a weight on Overview and Save. The ranking changes without a new AI call.
- [ ] Upload a scanned PDF: it lands in **Needs attention**, not an error.
- [ ] Shortlist someone, then Export Excel. It opens with two sheets.
- [ ] Turn on **Blind mode**: names disappear until shortlisted.
- [ ] Open the site in a private window: **Try demo** shows demo data and refuses edits.
- [ ] Restart test: upload ~20 files, then in Render click **Manual Deploy > Restart service**
      while the bar is moving. After it wakes, processing continues and finishes.

### 5.4 Real accuracy run (once)
On your computer, in your own terminal (the key is not saved anywhere):
```powershell
cd backend
$env:GEMINI_API_KEY = "<your key>"
.\.venv\Scripts\python evaluate.py
```
It is throttled and resumable. It writes `docs/EVALUATION.md` and the README results block.
Check `backend/evaluation/data/labels.csv` first; the numbers are only as good as those labels.

## Free-tier habits
- Keep a job page open while a big batch runs: its polling keeps the Render service awake.
  A batch continues after a sleep anyway, because unfinished rows go back in the queue on start.
- Gemini's daily limit pauses the queue and the page shows when it resumes (midnight Pacific).
- Supabase pauses an unused project after about a week. If the API reports a database error,
  open the project and click **Restore**.
- Resume files live in Supabase Storage (1 GB free). Delete old jobs to free space.

## Security checklist before you invite anyone
- [ ] Database password reset if it was ever pasted anywhere.
- [ ] `SUPABASE_SERVICE_KEY` and `GEMINI_API_KEY` exist only in Render. Search Vercel's
      variables for them: they must not be there.
- [ ] Bucket `resumes` shows **Private**.
- [ ] `ALLOW_ORG_SIGNUP=false`.
- [ ] `FRONTEND_ORIGIN` is exactly your Vercel production URL.
- [ ] `.env` files are not in Git (`git ls-files | findstr .env` shows only `.env.example`).

## Variables at a glance
Backend (Render, or `backend/.env` locally): `DATABASE_URL`, `FRONTEND_ORIGIN`, `SUPABASE_URL`,
`SUPABASE_SERVICE_KEY`, `STORAGE_BACKEND`, `STORAGE_BUCKET`, `FILE_LINK_SECRET`, `GEMINI_API_KEY`,
`GEMINI_MODEL`, `AI_PROVIDER`, `AI_REQUESTS_PER_MINUTE`, `AI_DAILY_LIMIT`, `ALLOW_ORG_SIGNUP`.
Frontend (Vercel, or `frontend/.env`): `VITE_API_URL`, `VITE_SUPABASE_URL`,
`VITE_SUPABASE_ANON_KEY`, `VITE_DEMO_EMAIL`, `VITE_DEMO_PASSWORD`. See `.env.example` files.

## Troubleshooting
- **Status page degraded, database error**: wrong `DATABASE_URL` (use the *session pooler*,
  encode special characters) or Supabase paused. Check Render **Logs**.
- **Render service fails at start**: read the log; a failed migration prints the SQL error.
- **CORS error in the browser console**: `FRONTEND_ORIGIN` does not exactly match the Vercel
  production URL. Preview URLs are blocked on purpose.
- **Login works but the app says "no organisation"**: finish onboarding (first sign-up only) or ask
  an admin to invite you.
- **Uploads say "storage is not configured"**: `SUPABASE_URL` or `SUPABASE_SERVICE_KEY` missing on
  Render, or the bucket is not named `resumes`.
- **Files stay Waiting**: the queue only runs while the API is awake; open the job page. If they
  say Paused, the daily AI limit was hit. If "AI is not configured", set `GEMINI_API_KEY`.
- **A deep link gives 404 on Vercel**: Root Directory must be `frontend`.
