# Setup: Supabase and Render (free tiers)

Do these in order. Total time about 20 minutes.

## 1. Supabase (database)

1. Go to https://supabase.com and click **Start your project**. Sign in with GitHub.
2. Click **New project**. Choose your organisation (create one if asked).
3. Fill in:
   - **Name:** `hirelens`
   - **Database password:** click **Generate a password**, then **copy it into a password
     manager now**. You cannot view it again (you can reset it).
   - **Region:** pick the one closest to you and to Render's region (the Blueprint uses
     Singapore, so choose **Southeast Asia (Singapore)** if that suits you).
   - **Plan:** Free.
4. Click **Create new project** and wait about 2 minutes.
5. Click **Connect** (top bar of the project). Under **Connection string**, open the
   **Session pooler** option (not "Direct connection" and not "Transaction pooler").
   Copy the URI. It looks like
   `postgresql://postgres.<ref>:[YOUR-PASSWORD]@aws-0-<region>.pooler.supabase.com:5432/postgres`.
6. Replace `[YOUR-PASSWORD]` with your database password. If the password has special
   characters (`@ : / ? # %`), URL-encode them.
7. Keep this string. It becomes `DATABASE_URL`. The app accepts the `postgresql://` prefix and
   converts it for the driver.

Supabase's menu labels move around from time to time. If **Connect** isn't where described,
look under **Project Settings > Database > Connection string**.

## 2. Push the code to GitHub

The repo's `origin` is already set. From the project folder:

```bash
git add .
git commit -m "Step 1: monorepo skeleton"
git push -u origin main
```

Check on GitHub that `.env` is not in the repo. `.env.example` should be.

## 3. Render (API only)

1. Go to https://render.com and sign up with GitHub.
2. Click **New +** then **Blueprint**, choose the **HireLens** repository, click **Connect**.
3. Render reads `render.yaml` and shows one service, `hirelens-api`. Name the Blueprint `hirelens`.
4. Enter the values marked `sync: false`:
   - `DATABASE_URL`: the Supabase session pooler string from step 1.
   - `FRONTEND_ORIGIN`: `https://placeholder.invalid` for now.
5. Click **Deploy Blueprint**. The first build takes about 3-5 minutes.
6. Copy the API URL shown on the service page (ends in `.onrender.com`, no trailing slash).
7. Check `<api-url>/health`. Expect `{"status":"ok","database":"ok","version":"0.1.0"}`. The first
   call after idle takes 30-60 seconds.

## 4. Vercel (frontend)

1. Go to https://vercel.com and sign up with GitHub (Hobby plan, free).
2. Click **Add New... -> Project**, find the **HireLens** repo and click **Import**.
3. On the configure screen:
   - **Framework Preset:** Vite (auto-detected).
   - **Root Directory:** click **Edit** and choose `frontend`. This is important.
   - **Build and Output Settings:** leave the defaults (`npm run build`, output `dist`).
   - **Environment Variables:** add `VITE_API_URL` = the Render API URL from step 3.6
     (no trailing slash).
4. Click **Deploy**. It takes about a minute.
5. Copy your production URL (for example `https://hirelens.vercel.app`, no trailing slash).
   Use the project's main domain shown under **Domains**, not the per-deployment URL.

## 5. Connect the two

1. In Render open **hirelens-api -> Environment**, set `FRONTEND_ORIGIN` to the Vercel URL
   from step 4.5, and click **Save changes**. Render redeploys.
2. Open `https://<your-project>.vercel.app/status`. It should show **API healthy**.

If you change `VITE_API_URL` later, redeploy on Vercel (**Deployments -> ... -> Redeploy**),
because it is baked in at build time.

## Which variable goes where

| Variable | Where | Value |
|---|---|---|
| `DATABASE_URL` | Render `hirelens-api` (and local `.env`) | Supabase **session pooler** URI with your password |
| `FRONTEND_ORIGIN` | Render `hirelens-api` (and local `.env`) | Exact Vercel production origin, no trailing slash. Local: `http://localhost:5173` |
| `ENVIRONMENT` | Render `hirelens-api` | `production` (set by the Blueprint) |
| `VITE_API_URL` | Vercel project settings (and `frontend/.env`) | Exact Render API origin, no trailing slash. Local: `http://localhost:8000` |

Nothing else is needed for Step 1. Supabase API keys are not used yet.

## Troubleshooting

- **Status page says degraded, database error:** wrong `DATABASE_URL`. Check the password,
  that you used the *session pooler* string, and that special characters are URL-encoded.
  Look at **hirelens-api -> Logs**.
- **Status page says unreachable and the browser console shows a CORS error:** `FRONTEND_ORIGIN`
  doesn't exactly match the Vercel URL (check `https`, no trailing slash), or Vercel was not
  redeployed after you changed `VITE_API_URL`. Vercel preview URLs (one per branch or commit)
  are different origins and will be blocked by design; test on the production URL.
- **Deep link like `/status` gives 404 on Vercel:** confirm Root Directory is `frontend`, so
  `frontend/vercel.json` is used.
