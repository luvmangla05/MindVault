# MindVault — v1 development preview

A runnable local knowledge-library application built with Next.js/React/TypeScript/Tailwind/Shadcn, FastAPI, SQLAlchemy, Alembic, and optional PostgreSQL/pgvector. This is an **early working preview**, not completion of every requirement in the approved design and not a public-production release.

## Current project structure

This tree shows the files currently tracked in the repository. The frontend displays the application, the backend handles requests and data, and the worker performs semantic indexing. The larger structure in [the architecture plan](docs/03-folder-structure.md) describes the target design, not additional implemented modules.

```text
MindVault/
|-- .gitignore                         # Excludes secrets, dependencies, and generated files
|-- README.md                          # Project overview and setup instructions
|-- compose.yaml                       # PostgreSQL, API, and worker container configuration
|-- backend/
|   |-- .env.example                   # Backend configuration placeholders
|   |-- Dockerfile                     # Backend container image
|   |-- pyproject.toml                 # Python dependencies and test settings
|   |-- uv.lock                        # Locked Python dependency versions
|   |-- alembic.ini                    # Database migration configuration
|   |-- alembic/
|   |   |-- env.py                     # Connects migrations to the database
|   |   `-- versions/
|   |       |-- 0001_initial.py        # Accounts, sessions, documents, and artifacts
|   |       |-- 0002_vectors.py        # Embeddings and indexing jobs
|   |       `-- 0003_history.py        # Saved answers, quiz attempts, and rate limits
|   |-- app/
|   |   |-- __init__.py
|   |   |-- main.py                    # FastAPI routes, authentication, and library workflows
|   |   |-- config.py                  # Loads environment settings
|   |   |-- db.py                      # Database connection and SQLAlchemy models
|   |   |-- processing.py              # Extracts and splits document text
|   |   |-- url_import.py              # Fetches public HTML with URL safety checks
|   |   |-- ai.py                      # OpenAI/Gemini generation and output validation
|   |   |-- retrieval.py               # Embedding requests and semantic search
|   |   |-- worker.py                  # Processes durable indexing jobs
|   |   |-- learning.py                # Saved learning materials and quiz grading
|   |   `-- limits.py                  # Database-backed request counters
|   `-- tests/
|       |-- __init__.py
|       |-- test_api.py                # Accounts, access isolation, and extraction tests
|       |-- test_learning.py           # Learning, citations, indexing, and source tests
|       `-- test_migrations.py         # Clean database migration test
|-- frontend/
|   |-- .env.example                   # Public API URL configuration
|   |-- .gitignore
|   |-- AGENTS.md                      # Framework guidance for coding tools
|   |-- README.md
|   |-- package.json                   # JavaScript dependencies and scripts
|   |-- package-lock.json              # Locked JavaScript dependency versions
|   |-- next.config.ts                 # Next.js configuration
|   |-- tsconfig.json                  # TypeScript configuration
|   |-- eslint.config.mjs              # Code linting configuration
|   |-- components.json                # Shadcn/UI configuration
|   |-- playwright.config.ts           # Browser test configuration
|   |-- public/                        # Static image assets
|   |   |-- file.svg
|   |   |-- globe.svg
|   |   |-- next.svg
|   |   |-- vercel.svg
|   |   `-- window.svg
|   |-- src/
|   |   |-- app/
|   |   |   |-- layout.tsx             # Shared page layout and metadata
|   |   |   |-- page.tsx               # Accounts, library, source dialogs, Q&A, and quizzes
|   |   |   |-- globals.css            # Application styling
|   |   |   |-- favicon.ico
|   |   |   `-- icon.svg
|   |   |-- components/
|   |   |   `-- ui/
|   |   |       `-- button.tsx         # Shared Shadcn/UI button
|   |   `-- lib/
|   |       |-- api.ts                 # Sends API requests, cookies, and CSRF headers
|   |       |-- types.ts               # Shared frontend data types
|   |       `-- utils.ts               # CSS class utility
|   `-- tests/
|       `-- vault.spec.ts              # Browser journey: register, save, view, delete, log out
|-- docs/
|   |-- README.md                      # Planning document index
|   |-- 01-product-requirements.md
|   |-- 02-system-architecture.md
|   |-- 03-folder-structure.md
|   |-- 04-database-schema.md
|   |-- 05-api-specification.md
|   |-- 06-ai-rag-architecture.md
|   |-- 07-security-architecture.md
|   |-- 08-development-roadmap.md
|   |-- 09-testing-strategy.md
|   `-- 10-deployment-strategy.md
`-- scripts/
    `-- setup.ps1                      # Installs dependencies and initializes the local database
```

Local files such as `backend/.env`, `backend/mindvault.db`, `backend/.venv/`, `frontend/node_modules/`, and `frontend/.next/` are created during setup or execution and are not committed. The `work/` and `outputs/` directories hold local scratch files and deliverables and are also excluded from Git.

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

SQLite is the local development default so the preview works without Docker. PostgreSQL is configured below. Authentication uses an HttpOnly JWT cookie, CSRF header/origin checks, Argon2 password hashing, and database-backed session revocation. Sessions last 7 days by default (`SESSION_DAYS`).

## Enable AI

Edit `backend/.env` with your own Google Gemini API key (free tier supported), then restart the API. Keys stay on the backend.

```dotenv
AI_PROVIDER=gemini
AI_MODEL=gemini-2.5-flash
EMBEDDING_PROVIDER=gemini
EMBEDDING_MODEL=gemini-embedding-001
GEMINI_API_KEY=your-key
```

Alternatively, you can use OpenAI by setting `AI_PROVIDER=openai`, `AI_MODEL=gpt-4.1-mini`, `EMBEDDING_PROVIDER=openai`, `EMBEDDING_MODEL=text-embedding-3-small`, and `OPENAI_API_KEY`. Generation and embeddings use the configured providers; automatic cross-provider fallback is disabled. Without keys, source capture and organization work; AI requests return a configuration failure, not fabricated answers.

Semantic indexing uses `EMBEDDING_MODEL` (`gemini-embedding-001` by default, truncated to 1,536 dimensions via `output_dimensionality=1536`, or OpenAI `text-embedding-3-small` when `EMBEDDING_PROVIDER=openai`). With your embedding provider key configured, start a third terminal:

```powershell
cd backend
uv run python -m app.worker
```

Open a source and click **Index for semantic search**. Progress changes through queued/running/ready or failed; failed work can be retried. Retrieval uses semantic search only when all scoped documents have compatible embeddings; otherwise it explicitly returns `retrieval_mode: keyword`. PostgreSQL uses pgvector distance queries; SQLite uses a small-corpus Python distance fallback.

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
- Full hybrid ranking, daily spend/storage quotas, per-claim semantic grounding evaluation, production backup/restore, and deployment automation remain outstanding.
- The parser and fetcher have bounds and address restrictions but do not yet run in isolated network/resource sandboxes. Public multi-user deployment is not ready.

See `docs/` for the full requirements. Do not equate this preview or its passing tests with the complete planned MVP release.
