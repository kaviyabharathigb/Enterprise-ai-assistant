# KAIRA free demo deployment

This configuration is intended for a portfolio or LinkedIn demo. It uses Firebase Hosting for the static React site, Render's free web service for FastAPI, and Supabase's free PostgreSQL database with pgvector. No Cloud SQL or Google Cloud billing setup is required. Free plans have usage limits and can change; check the provider dashboards before deploying.

## Expected free-tier behavior

- Firebase Hosting currently includes 10 GB of stored site releases and 10 GB of monthly data transfer at no cost. Hitting the transfer limit can temporarily disable the site until the next month.
- Render's free API service sleeps after 15 minutes without traffic and may take about a minute to wake. It uses an ephemeral filesystem, so uploaded files and local indexes disappear on restarts. This app stores document text and vectors in PostgreSQL; upload documents again if the database is reset.
- Supabase Free currently includes 500 MB of database storage and pauses projects after a week of low activity. It does not include automated backups.
- Gemini API has a free tier for eligible projects and models, subject to quotas. If a request exceeds a no-billing project's quota, it can fail; don't link a billing account for this zero-spend demo.
- Avoid adding a payment method or upgrading plans for these resources. Free plan eligibility and quotas are controlled by each provider.

## 1. Prepare Supabase PostgreSQL

1. Create a Supabase project on the Free plan.
2. In the Supabase SQL editor, enable pgvector:

   ```sql
   CREATE EXTENSION IF NOT EXISTS vector;
   ```

3. Open Project Settings → Database and copy a connection string. Use the Session pooler connection for hosted services when the direct host is unavailable. Set its URL scheme to `postgresql+psycopg://`, URL-encode special characters in the password, and keep the string private.
4. Save the connection string as the Render `DATABASE_URL` secret.

## 2. Deploy the API to Render

1. In Render, create a Blueprint from `https://github.com/kaviyabharathigb/Enterprise-ai-assistant` (or your fork) and keep the service plan set to **Free**. Render reads `render.yaml` and builds the API using the root Dockerfile.
2. Add these secret environment values to `kaira-ai-assistant-api` in the Render dashboard:

   - `DATABASE_URL`: the Supabase PostgreSQL connection string
   - `JWT_SECRET_KEY`: a unique random value at least 32 characters long
   - `GEMINI_API_KEY`: a Gemini API key from an eligible free-tier AI Studio project

3. Wait for the deploy health check at `/api/v1/health/ready` to pass. Copy the public service URL, such as `https://kaira-ai-assistant-api.onrender.com`.
4. Create the first admin by running the existing command against Supabase after the service migrations complete. Set `DATABASE_URL`, `AUTH_REQUIRED=true`, and `JWT_SECRET_KEY` in a local PowerShell session, then run:

   ```powershell
   $env:APP_ENV = "production"
   $env:AUTH_REQUIRED = "true"
   $env:DATABASE_URL = "YOUR_PRIVATE_SUPABASE_CONNECTION_STRING"
   $env:JWT_SECRET_KEY = "YOUR_PRIVATE_RANDOM_SECRET"
   $env:BOOTSTRAP_ADMIN_EMAIL = "YOUR_ADMIN_EMAIL"
   $env:BOOTSTRAP_ADMIN_PASSWORD = "YOUR_PRIVATE_ADMIN_PASSWORD"
   .\.venv\Scripts\python -m app.services.bootstrap_admin
   ```

   Use a temporary terminal and do not save real values to tracked files. If dependencies aren't installed locally, run `python -m pip install -r requirements.txt` first.

## 3. Build and publish the Firebase frontend

The Firebase project is selected by `.firebaserc`. Use the Render service URL as the frontend API base URL before building:

```powershell
$env:VITE_API_BASE_URL = "https://YOUR-RENDER-SERVICE.onrender.com"
Push-Location frontend
npm ci
npm run build
Pop-Location
firebase deploy --only hosting
```

The API CORS configuration in `render.yaml` allows the standard Firebase Hosting domains for this project. If you add a custom domain, add that exact origin to `CORS_ALLOWED_ORIGINS` in Render and redeploy.

## 4. Check the public demo

1. Open the Firebase Hosting URL shown by the deploy command.
2. Sign in with the admin account created above.
3. Test chat and the knowledge base. The first API request after inactivity may take about a minute while Render wakes up.
4. Keep the site and API public only for synthetic/demo information. Never upload confidential documents or real company incident data.

## Note about the published repository

The repository must not contain `.env`, API keys, database credentials, or admin passwords. The local `.env` is ignored by Git. If a secret was shared in chat or committed previously, revoke and replace it before publishing the demo.
