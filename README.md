# MindVault — v1 development preview

A runnable local knowledge-library application built with Next.js/React/TypeScript/Tailwind/Shadcn, FastAPI, SQLAlchemy, Alembic, and optional PostgreSQL/pgvector. This is an **early working preview**, not completion of every requirement in the approved design and not a public-production release.

## Run locally on Windows

Requirements: Python 3.12+, uv, Node.js 20.9+. From this repository run `./scripts/setup.ps1`. It installs locked dependencies, creates a random local JWT signing secret if needed, and migrates the local database. Never commit the generated `backend/.env`.

In a terminal:

```powershell
cd backend
uv run uvicorn app.main:app --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
cd frontend
npm run dev
```

Open [MindVault](http://localhost:3000). Register your own account. API documentation: [Swagger UI](http://localhost:8000/docs). Use `localhost` consistently, rather than mixing it with `127.0.0.1`, because origins and cookies differ.

SQLite is the local development default so the preview works without Docker. PostgreSQL is configured below. Authentication uses an HttpOnly JWT cookie, CSRF header/origin checks, Argon2 password hashing, and database-backed session revocation. Sessions currently require signing in again after 30 minutes.

## Enable AI

Edit `backend/.env` with your own provider credentials, then restart the API. Keys stay on the backend.

```dotenv
AI_PROVIDER=openai
AI_MODEL=gpt-4.1-mini
OPENAI_API_KEY=your-key
```

Alternatively set `AI_PROVIDER=gemini`, `AI_MODEL` to an available Gemini text model for your account, and `GEMINI_API_KEY`. Confirm model availability before use. Generation uses the selected provider; automatic cross-provider fallback is disabled. Without keys, source capture and organization work; AI requests return a configuration failure, not fabricated answers.

Semantic indexing currently uses OpenAI `text-embedding-3-small`, 1,536 dimensions, independently of the generation provider. With `OPENAI_API_KEY` configured, start a third terminal:

```powershell
cd backend
uv run python -m app.worker
```

Open a source and click **Index for semantic search**. Progress changes through queued/running/ready or failed; failed work can be retried. Retrieval uses semantic search only when all scoped documents have compatible embeddings; otherwise it explicitly returns `retrieval_mode: keyword`. PostgreSQL uses pgvector distance queries; SQLite uses a small-corpus Python distance fallback. Indexing and AI calls incur provider charges.

## Implemented preview features

- Registration, login/logout, private account-owned library, session revocation, CSRF checks.
- PDF/DOCX/TXT/Markdown extraction, editable notes, static public HTML URL imports.
- Collections on notes, library filtering/title search, safe text source previews, deletion.
- Source-grounded single-turn Q&A with validated citation IDs and saved answer history.
- Short-document summaries and five-question quizzes, hidden answer keys, server-side grading and persisted attempts.
- Durable leased embedding jobs, provider abstraction for text generation, semantic retrieval.
- Structured error handling, login/generation throttling, bounded uploads/extraction, URL address pinning/private-address blocking.
- Locked Python/npm dependencies, Alembic migrations, Docker backend/worker configuration, Pytest and Playwright tests.

The UI displays generated content as text, not unsanitized HTML. Citations link to supplied excerpts; valid citation identifiers do not establish factual correctness.

## PostgreSQL / Docker

Docker is not installed in the development environment used to build this preview; these container/PostgreSQL paths require runtime validation on a Docker-capable host.

Set `POSTGRES_PASSWORD` in a root `.env` using a random URL-safe password. Configure `backend/.env` as above. Then:

```powershell
docker compose up -d db
docker compose run --rm api uv run alembic upgrade head
docker compose up -d api worker
```

Frontend runs separately with `npm run dev`, or is deployed to Vercel using `frontend/` as the project root and `NEXT_PUBLIC_API_BASE_URL` set to the deployed backend. Do not expose this preview publicly before the remaining security work is completed.

## Test and build

```powershell
cd backend
uv run pytest -q
cd ../frontend
npm run lint
npm run build
npx playwright test
```

Browser tests require the API/UI running at the addresses above and Microsoft Edge installed. Change the Playwright channel or install Chromium for another environment. Tests create synthetic accounts; no live provider is needed. Worker tests use deterministic fake vectors. A successful unit test does not verify external-provider quality or PostgreSQL query performance.

## Known gaps against the approved v1 design

The planning documents remain the target architecture. This preview deliberately reports incomplete work:

- No email verification/reset flow, rotating refresh tokens, account deletion UI, or full RLS/compound ownership constraints.
- Original binaries are not retained/downloadable; extracted source text is stored. No object storage, malware scanner, or isolated parser runtime yet.
- File ingestion and AI generation are synchronous; only embedding indexing uses a durable worker. Long sources are rejected by learning tools above 24,000 characters instead of silently summarized partially.
- Notes replace current text and invalidate dependent results; immutable source-version history is not implemented.
- Collections are simple document labels; full collection/tag management, optimistic edit locking, and idempotency keys are not implemented.
- Saved answers are single-turn Q&A history, not contextual multi-turn conversations. Summary/quiz list API exists; reopening study items in the UI is limited.
- Gemini embeddings, full hybrid ranking, daily spend/storage quotas, per-claim semantic grounding evaluation, production backup/restore, and deployment automation remain outstanding.
- The parser and fetcher have bounds and address restrictions but do not yet run in isolated network/resource sandboxes. Public multi-user deployment is not ready.

See `docs/` for the full requirements. Do not equate this preview or its passing tests with the complete planned MVP release.
