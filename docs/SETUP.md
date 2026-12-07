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

## 3. Render (API and frontend via the Blueprint)

1. Go to https://render.com and sign up with GitHub.
2. Click **New +** then **Blueprint**.
3. Connect your GitHub account if asked, and choose the **HireLens** repository. Click
   **Connect**.
4. Render reads `render.yaml` and shows two services, `hirelens-api` and `hirelens-web`.
   Give the Blueprint a name (e.g. `hirelens`).
5. Render asks for the values marked `sync: false`. Enter:
   - `hirelens-api` -> `DATABASE_URL`: the Supabase session pooler string from step 1.
   - `hirelens-api` -> `FRONTEND_ORIGIN`: put a placeholder `https://placeholder.invalid`
     for now.
   - `hirelens-web` -> `VITE_API_URL`: put a placeholder `https://placeholder.invalid` for now.
6. Click **Deploy Blueprint**. Both services start building. The API takes about 3-5 minutes.
7. When it finishes, open each service from the Render dashboard and copy its URL
   (shown under the service name, ending in `.onrender.com`). Names may get a suffix if
   `hirelens-api` or `hirelens-web` is already taken.
8. Fix the placeholders:
   - Open **hirelens-api** -> **Environment** -> set `FRONTEND_ORIGIN` to the **frontend URL**
     (for example `https://hirelens-web.onrender.com`, no trailing slash) -> **Save changes**.
     Render redeploys.
   - Open **hirelens-web** -> **Environment** -> set `VITE_API_URL` to the **API URL**
     (no trailing slash) -> **Save changes**, then **Manual Deploy** -> **Deploy latest commit**.
     The value is baked in at build time, so a rebuild is required.
9. Visit `https://<your-api>.onrender.com/health`. Expect
   `{"status":"ok","database":"ok","version":"0.1.0"}`. The first call after idle takes
   30-60 seconds.
10. Visit `https://<your-frontend>.onrender.com/status`. It should show **API healthy**.

## Which variable goes where

| Variable | Where | Value |
|---|---|---|
| `DATABASE_URL` | Render `hirelens-api` (and local `.env`) | Supabase **session pooler** URI with your password |
| `FRONTEND_ORIGIN` | Render `hirelens-api` (and local `.env`) | Exact frontend origin, no trailing slash. Local: `http://localhost:5173` |
| `ENVIRONMENT` | Render `hirelens-api` | `production` (set by the Blueprint) |
| `VITE_API_URL` | Render `hirelens-web` (and `frontend/.env`) | Exact API origin, no trailing slash. Local: `http://localhost:8000` |
| `NODE_VERSION` | Render `hirelens-web` | `22` (set by the Blueprint) |

Nothing else is needed for Step 1. Supabase API keys are not used yet.

## Troubleshooting

- **Status page says degraded, database error:** wrong `DATABASE_URL`. Check the password,
  that you used the *session pooler* string, and that special characters are URL-encoded.
  Look at **hirelens-api -> Logs**.
- **Status page says unreachable and the browser console shows a CORS error:** `FRONTEND_ORIGIN`
  doesn't exactly match the frontend URL (check `https`, no trailing slash), or the frontend
  was not rebuilt after you changed `VITE_API_URL`.
- **Deep link like `/status` gives 404 on the static site:** the rewrite route is in
  `render.yaml`; confirm the Blueprint was created from the current file.
