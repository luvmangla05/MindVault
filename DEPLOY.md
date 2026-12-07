# Deploying MindVault on Free Tiers (Neon + Render + Vercel)

MindVault can be deployed at zero cost using:

- **Database**: [Neon](https://neon.tech) free PostgreSQL (includes `pgvector`)
- **Backend**: [Render](https://render.com) free Docker Web Service (runs FastAPI + Alembic migrations + the in-process semantic indexing worker)
- **Frontend**: [Vercel](https://vercel.com) free Hobby plan (Next.js proxies `/api/v1/*` to Render so auth cookies stay first-party)

---

## 1. Database (Neon)

1. Create a free Neon project and database.
2. Copy the pooled or direct PostgreSQL connection string (`postgresql://...` or `postgres://...` with `?sslmode=require`).
3. You do **not** need to enable `pgvector` manually — migration `0001_initial.py` runs `CREATE EXTENSION IF NOT EXISTS vector` on startup.

---

## 2. Backend (Render Docker Web Service)

1. Create a **New Web Service** on Render connected to your repository.
2. Set **Root Directory** to `backend`.
3. Choose **Docker** runtime (Render uses `backend/Dockerfile`).
   - On container start, `backend/Dockerfile` runs `uv run alembic upgrade head` and then starts `uvicorn` on `${PORT:-8000}`.
4. Choose the **Free** instance type.
5. Set the following **Environment Variables** on Render (never commit real secrets to Git):

| Variable | Example Value | Notes |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://user:password@ep-example.us-east-2.aws.neon.tech/neondb?sslmode=require` | Both `postgresql://` and `postgres://` are rewritten automatically to `postgresql+psycopg://`. |
| `JWT_SECRET` | `replace-with-output-of-secrets-token-urlsafe-32` | Must be at least 32 random characters. Generate with `python -c "import secrets; print(secrets.token_urlsafe(32))"`. |
| `FRONTEND_ORIGIN` | `https://your-app.vercel.app` | Exact Vercel URL with no trailing slash. Used for CORS and `Origin` checks. |
| `SECURE_COOKIES` | `true` | Required in HTTPS production (`false` for local HTTP). |
| `SESSION_DAYS` | `7` | Optional; login session lifetime in days. |
| `AI_PROVIDER` | `gemini` | Free-tier AI provider. |
| `AI_MODEL` | `gemini-2.5-flash` | Gemini model used for Q&A, summaries, and quizzes. |
| `EMBEDDING_PROVIDER` | `gemini` | Embedding provider for semantic search. |
| `EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model (1,536 dimensions). |
| `GEMINI_API_KEY` | `your-google-ai-studio-api-key` | Free key from Google AI Studio. |
| `OPENAI_API_KEY` | *(leave empty)* | Only needed if switching `AI_PROVIDER` / `EMBEDDING_PROVIDER` to `openai`. |
| `RUN_WORKER_IN_API` | `true` | Runs the semantic indexing loop inside the API process because Render's free tier has no separate background worker service. |

6. Deploy and verify `GET https://your-render-service.onrender.com/health/live` returns `{"status":"ok"}`.

---

## 3. Frontend (Vercel)

1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. Add the following **Environment Variables** in Vercel:

| Variable | Example Value | Notes |
| --- | --- | --- |
| `BACKEND_URL` | `https://your-render-service.onrender.com` | Render service URL with no trailing slash. Used by `frontend/next.config.ts` to proxy `/api/v1/:path*` same-origin. |
| `NEXT_PUBLIC_API_BASE_URL` | *(leave unset)* | Optional override. Leaving it unset uses `/api/v1` so cookies remain first-party (`SameSite=Lax`). |

3. Deploy on Vercel.
4. Once Vercel assigns your production URL (for example `https://your-app.vercel.app`), confirm `FRONTEND_ORIGIN` on Render matches that exact URL (and redeploy Render if you updated it).

> **Note on Render free tier:** Render's free web service spins down after inactivity, so the first request after idle may take ~30–60 seconds while the container wakes up.

---

## 4. Local Development with Same-Origin Proxy

In `backend/.env`:

```dotenv
DATABASE_URL=sqlite:///./mindvault.db
JWT_SECRET=replace-with-at-least-32-random-characters
FRONTEND_ORIGIN=http://localhost:3000
SECURE_COOKIES=false
SESSION_DAYS=7
AI_PROVIDER=gemini
AI_MODEL=gemini-2.5-flash
EMBEDDING_PROVIDER=gemini
EMBEDDING_MODEL=gemini-embedding-001
GEMINI_API_KEY=your-google-ai-studio-api-key
OPENAI_API_KEY=
RUN_WORKER_IN_API=true
```

In `frontend/.env.local` (optional, since `http://localhost:8000` is the default fallback):

```dotenv
BACKEND_URL=http://localhost:8000
```

Run backend and frontend in two PowerShell terminals:

```powershell
cd backend; uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

```powershell
cd frontend; npm run dev
```
