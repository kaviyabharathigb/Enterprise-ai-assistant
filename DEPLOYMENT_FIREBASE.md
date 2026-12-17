# Public deployment: Firebase Hosting + Cloud Run

This deployment serves the React app from Firebase Hosting and sends `/api/**` requests to the FastAPI service on Cloud Run. Cloud SQL for PostgreSQL stores app data and pgvector embeddings. The FastMCP service remains private and is not routed from the public site.

## Before deployment

1. Create or choose a Google Cloud project, enable billing, and add Firebase to that project. Keep the project ID handy.
2. Install and sign in to the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) and [Firebase CLI](https://firebase.google.com/docs/cli). In PowerShell, run `gcloud auth login`, `gcloud config set project YOUR_PROJECT_ID`, and `firebase login`.
3. Create a Cloud SQL for PostgreSQL instance in `asia-south1`, a database named `enterprise_ai_copilot`, and a database user with a strong unique password. In Cloud SQL Studio, connect as the instance administrator to that database and run `CREATE EXTENSION IF NOT EXISTS vector;` before deploying the API. Cloud SQL supports pgvector.
4. Create Secret Manager secrets for `DATABASE_URL`, `GEMINI_API_KEY`, `JWT_SECRET_KEY`, and `BOOTSTRAP_ADMIN_PASSWORD`. The database URL must use the Cloud SQL socket path, for example:

   `postgresql+psycopg://DB_USER:URL_ENCODED_PASSWORD@/enterprise_ai_copilot?host=/cloudsql/PROJECT_ID:asia-south1:INSTANCE_NAME`

   Generate a unique JWT secret of at least 32 characters. Do not commit secrets to this repository or put them in `firebase.json`.

## Deploy the API

1. Grant the Cloud Run service identity the Cloud SQL Client role and Secret Manager Secret Accessor access for the four secrets.
2. From this project directory, run the following, substituting the project and instance connection name:

   ```powershell
   gcloud run deploy kaira-api --source . --region asia-south1 `
     --add-cloudsql-instances PROJECT_ID:asia-south1:INSTANCE_NAME `
     --allow-unauthenticated `
     --set-env-vars APP_ENV=production,AUTH_REQUIRED=true,VECTOR_BACKEND=pgvector `
     --set-secrets DATABASE_URL=DATABASE_URL:latest,GEMINI_API_KEY=GEMINI_API_KEY:latest,JWT_SECRET_KEY=JWT_SECRET_KEY:latest
   ```

3. Confirm the service can reach `/api/v1/health/ready` before publishing the frontend.

The container runs Alembic migrations at startup. PostgreSQL migrations use an advisory lock so multiple instances do not apply the same migration concurrently. The pgvector migration creates its table and cosine HNSW index after the extension is enabled.

Create the first admin account by deploying and executing a one-off Cloud Run job from the project source with command `python -m app.services.bootstrap_admin`. Give the job the same Cloud SQL attachment, `APP_ENV=production`, `AUTH_REQUIRED=true`, `DATABASE_URL` and `JWT_SECRET_KEY` secrets, plus `BOOTSTRAP_ADMIN_EMAIL` and the `BOOTSTRAP_ADMIN_PASSWORD` secret. Do this before opening the hosted UI to users.

## Deploy the frontend

The checked-in `firebase.json` builds from `frontend/dist`, routes `/api/**` to the `kaira-api` service in `asia-south1`, and serves the React single-page app for other paths.

```powershell
cd frontend
npm ci
npm run build
cd ..
firebase deploy --only hosting
```

The repository's `.firebaserc` targets `enterprise-ai-assistant-e8b4f`. Firebase Hosting's Cloud Run rewrite requires the Cloud Run service to exist first and have ingress set to **All**. App endpoints still enforce KAIRA login and roles; the public service setting allows Firebase Hosting to reach the API. Production Swagger/OpenAPI pages are disabled.

## Existing data

Cloud SQL starts as a separate database; local users, conversations, and documents are not copied automatically. Create the first administrator in the Cloud SQL database using the one-off bootstrap job above, then sign in through the hosted UI. If migrating already-ingested document records and chunks, set `VECTOR_BACKEND=pgvector` and run `python -m app.services.reindex_vectors` against the target Cloud SQL database after the data import. That command creates embeddings from saved text chunks; the original uploaded files are not stored by the app.

## Publish checklist

- Rotate any Gemini API key that was pasted into chat or source files, then save its replacement only in Secret Manager.
- Confirm the production admin can sign in and authenticated chat, document search, and protected routes work.
- Cloud Run and Cloud SQL are billable Google Cloud services. Check the current pricing and configure a budget alert before creating the database instance.
