# Deploying MindVault (Free Stack)

MindVault can be deployed on free tiers using:

- **Database**: [Neon](https://neon.tech) free PostgreSQL (with `pgvector` support)
- **Backend**: [Render](https://render.com) free Docker Web Service (`backend/`)
- **Frontend**: [Vercel](https://vercel.com) free Next.js deployment (`frontend/`)

The frontend proxies `/api/v1/*` to `BACKEND_URL` via Next.js `rewrites()` so authentication cookies (`mv_access`, `mv_csrf`) stay first-party on the Vercel domain with `SameSite=Lax`. Because Render's free plan does not include separate background workers, `RUN_WORKER_IN_API=true` runs the semantic indexing worker inside the API process.

---

## 1. Database (Neon)

1. Create a free Neon project.
2. Copy the connection string (for example `postgresql://USER:PASSWORD@ep-example.region.aws.neon.tech/neondb?sslmode=require`).
3. Both `postgresql://` and `postgres://` URLs are accepted and automatically rewritten to `postgresql+psycopg://` at startup.
4. Migrations (`alembic upgrade head`, including `CREATE EXTENSION IF NOT EXISTS vector`) run automatically when the Render container starts.

---

## 2. Backend (Render Docker Web Service)

Create a new **Web Service** on Render connected to your repository:

- **Language / Runtime**: Docker
- **Root Directory**: `backend`
- **Dockerfile Path**: `Dockerfile` (uses `backend/Dockerfile`)
- **Health Check Path**: `/health/live`
- **Instance Type**: Free

### Render Environment Variables

| Variable | Required | Example Value | Notes |
| --- | --- | --- | --- |
| `DATABASE_URL` | Yes | `postgresql://USER:PASSWORD@ep-example.region.aws.neon.tech/neondb?sslmode=require` | Neon Postgres connection string (`postgresql://` or `postgres://`) |
| `JWT_SECRET` | Yes | `<generate-at-least-32-random-characters>` | Generate locally with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `FRONTEND_ORIGIN` | Yes | `https://your-mindvault-app.vercel.app` | Exact Vercel URL, no trailing slash |
| `SECURE_COOKIES` | Yes | `true` | Must be `true` over HTTPS in production |
| `SESSION_DAYS` | No | `7` | JWT cookie lifetime in days (default `7`) |
| `AI_PROVIDER` | Yes | `gemini` | Free-tier AI provider |
| `AI_MODEL` | Yes | `gemini-2.5-flash` | Gemini generation model |
| `EMBEDDING_PROVIDER` | Yes | `gemini` | Free-tier embedding provider |
| `EMBEDDING_MODEL` | Yes | `gemini-embedding-001` | Gemini embedding model (1,536 dims) |
| `GEMINI_API_KEY` | Yes (for AI) | `<your-gemini-api-key>` | From Google AI Studio |
| `OPENAI_API_KEY` | No | *(leave empty)* | Only needed if switching providers to `openai` |
| `RUN_WORKER_IN_API` | No | `true` | Runs the indexing worker in-process (default `true`) |
| `PORT` | Auto | `10000` | Set automatically by Render; `Dockerfile` defaults to `8000` |

> Never commit real secrets or `backend/.env` to Git.

---

## 3. Frontend (Vercel)

Import the repository into Vercel:

- **Framework Preset**: Next.js
- **Root Directory**: `frontend`

### Vercel Environment Variables

| Variable | Required | Example Value | Notes |
| --- | --- | --- | --- |
| `BACKEND_URL` | Yes | `https://your-mindvault-api.onrender.com` | Render service URL (no trailing slash); used by `next.config.ts` rewrite |
| `NEXT_PUBLIC_API_BASE_URL` | No | *(leave unset)* | Optional direct API override; leave unset so `/api/v1/*` stays same-origin |

Deploy Vercel first (or once you know its `.vercel.app` URL), then make sure `FRONTEND_ORIGIN` on Render matches that exact `https://...vercel.app` URL.

---

## 4. Local Development with Same-Origin Proxy

In `frontend/.env.local` (or environment):

```dotenv
BACKEND_URL=http://localhost:8000
```

Leave `NEXT_PUBLIC_API_BASE_URL` unset so `http://localhost:3000/api/v1/*` proxies to `http://localhost:8000/api/v1/*`.

In `backend/.env`:

```dotenv
FRONTEND_ORIGIN=http://localhost:3000
SECURE_COOKIES=false
RUN_WORKER_IN_API=true
```

---

## 5. Free-Tier Notes

- **Cold starts**: Render's free web service spins down after inactivity; the first request after idle may take 30–60 seconds while the container boots and runs `alembic upgrade head`.
- **Upload size on Vercel**: Next.js/Vercel proxied request bodies have a 4.5 MB limit on the Hobby plan. Larger file uploads require either smaller files or deploying without the Vercel body limit.
