# System architecture

**Status:** Proposed design, not running infrastructure.

## 1. Overall design

Use a **modular monolith**: one backend codebase divided into clear business modules. Run that code in an API process and a separate worker process. The frontend is an independent Next.js application. This provides clear boundaries without introducing microservice networking and deployment overhead before the product needs them.

```mermaid
flowchart LR
    U[User browser] --> F[Next.js frontend on Vercel]
    U -->|HTTPS API calls and cookies| A[FastAPI API]
    U -->|Limited signed upload| O[Private object storage]
    A --> D[(PostgreSQL and pgvector)]
    A --> O
    W[Worker process] -->|Claim durable jobs| D
    W --> O
    W --> P[Sandboxed document parser]
    W --> M[Malware scanner]
    W -->|Restricted public fetch| H[Public HTML page]
    W -->|Selected text only| AI[OpenAI or Gemini adapter]
    W --> E[Transactional email adapter]
```

Arrows represent permitted interactions, not unrestricted network access. The URL fetcher and parser have tighter network and resource boundaries than the worker coordinator.

## 2. Responsibilities and ownership

| Component | Owns | Does not own |
|---|---|---|
| Next.js / React | Screens, accessible controls, API client, transient UI state | Database access, provider keys, authorization decisions |
| FastAPI routes | HTTP validation, session checks, response schemas | Extraction loops or prompt logic |
| Domain services | Ownership rules, workflows, quotas, transactions | Browser rendering |
| Repositories | SQLAlchemy queries with owner and version filters | Product decisions or provider calls |
| Worker | Durable ingestion, generation, purge, email delivery | Public HTTP request lifecycle |
| PostgreSQL + pgvector | Metadata, text, jobs, vectors, citations, durable state | Original binary file storage |
| Object storage | Quarantined and accepted source assets | Public library access |
| AI adapters | Provider-specific embedding and generation requests | User authorization or direct database writes |

The browser calls `api.<owned-domain>` directly; the UI lives at `app.<owned-domain>`. Both are HTTPS and same-site, although cross-origin. Cookies, CORS, and CSRF rules are specified in the security document. Local development uses localhost ports with explicit development settings. Preview deployments use an isolated staging domain configuration, never broad production origin wildcards.

## 3. Upload flow

1. API authenticates the user and reserves quota, creates an upload session, and returns a short-lived, size-limited signed object-storage upload form.
2. Browser uploads directly to a quarantine key. Originals do not pass through a Next.js server function.
3. Browser completes the upload through the API. API checks object identity, length, and checksum, then atomically creates a document version and durable ingestion job.
4. Worker claims the job, scans the file, extracts bounded text, makes chunks with source locations, and requests embeddings.
5. Worker writes staging chunks/vectors, then publishes the version in one transaction after checking the document is still active and its job lease is valid.
6. Browser polls the job and displays ready or a specific failure. Uncompleted uploads and abandoned objects are reclaimed by a scheduled sweeper.

Object storage and PostgreSQL cannot share one transaction. Upload-session records, deterministic object keys, idempotent finalization, and reconciliation jobs handle partial failures. For notes, text is saved directly as a source version; URL imports enqueue a restricted fetch first.

## 4. Question flow

1. User selects a scope and submits a question.
2. API validates every scope ID, stores a user message and pending assistant message, and creates a generation run/job in one transaction.
3. Worker resolves the ready source versions, retrieves relevant chunks within that scope, and sends a bounded evidence pack to the configured AI provider.
4. Output validation checks citation identifiers and structure. Insufficient evidence produces a clear abstention. Invalid output gets at most one repair attempt before failure.
5. Worker rechecks source authorization/deletion and saves the final message, citations, usage, and job success atomically.
6. Frontend polls the job and retrieves the finished answer. Streaming is deferred so provisional, unvalidated citations are never presented as final output.

## 5. Durable jobs without an extra broker

Use PostgreSQL jobs initially. Short transactions claim available rows using `FOR UPDATE SKIP LOCKED`; processing occurs outside the transaction. PostgreSQL documents this locking option as useful for queue-like consumers. [PostgreSQL SELECT](https://www.postgresql.org/docs/current/sql-select.html)

The worker records a lease owner, expiry, attempt counter, and fencing token. Heartbeats extend leases. A worker can finalize only if its fencing token is current. Expired jobs are reclaimed; duplicate execution must not duplicate published versions or messages. Provider requests may still be repeated after a crash, so exactly-once provider billing is not promised.

Jobs use bounded retries with exponential backoff and jitter: up to 3 attempts for timeouts, 429s, and transient server/storage failures; deterministic validation failures stop immediately. Respect provider retry headers and a total per-job budget. All provider calls have finite deadlines. Fair scheduling limits each account to 2 active ingestion and 2 active generation jobs. Separate worker concurrency pools keep a large import from blocking every answer.

API responses use `202 Accepted` for slow work. FastAPI's in-process background facility does not provide this application's required durable job lifecycle; the separate worker is an architectural choice. [FastAPI background tasks](https://fastapi.tiangolo.com/tutorial/background-tasks/)

## 6. Consistency and failure handling

- Source versions and their chunks are immutable after publication. Renaming a document changes its display title, not evidence text.
- Retrieval uses only the active ready version. A failed replacement leaves the previous version available with an update-failed notice.
- A generation run freezes its scope to explicit version IDs when processing begins. Collection edits afterward do not rewrite that run's evidence.
- Editing a source creates a new version; existing results can reference the retained old version and are marked outdated.
- Deletion acquires the same document locks used for publication, sets a tombstone, and prevents new retrieval, job publication, or signed downloads. Dependent runs/results are hidden immediately and purged asynchronously.
- A terminal job has a stable result pointer or a structured failure, never both. Retry creates a new attempt/job association without pretending a result exists.
- Logs use request, job, run, and provider-request IDs. Content and credentials stay out of ordinary logs.

## 7. Why these choices

PostgreSQL holds both ordinary data and semantic search vectors, reducing the number of systems to operate. Start with exact vector search on authorized rows; introduce approximate indexes only when a realistic benchmark justifies them. pgvector supports both exact and approximate search; filtered approximate search needs explicit recall testing. [pgvector](https://github.com/pgvector/pgvector)

Private object storage provides persistence independent of container restarts. Separating workers lets us increase ingestion capacity without increasing web-server instances. Provider interfaces keep product rules independent from an AI vendor.

Additional dependencies have specific jobs: a DOCX parser, an HTML extraction parser, an S3 client, a password-hashing library, a JWT library, and the providers' official SDKs. No orchestration framework, graph database, Redis, or Celery is required for the initial design. Add a dedicated queue only if PostgreSQL queue contention, throughput, or scheduling requirements justify migration.

## 8. Future extension points

Parser registry enables OCR and other formats later. Generation services can add flashcards without changing ingestion. An evidence-backed relationship module can propose document links using existing chunks. Team ownership requires a new workspace/membership design and migration; it must not be simulated by dropping current owner filters.
