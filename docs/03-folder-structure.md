# Complete proposed folder structure

**Status:** Blueprint only. Only this documentation pack is being created now. Names below describe the complete MVP layout; implementation creates files when their functionality is built, not empty placeholders for unimplemented features.

```text
mindvault/
├── README.md                          # Setup, architecture links, feature status
├── .gitignore
├── .editorconfig
├── .env.example                       # Local infrastructure placeholders only
├── compose.yaml                       # Local frontend, API, worker, DB, storage, scanner, email sink
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                     # Type checks, lint, tests, security checks
│   │   └── deploy.yml                 # Staging and controlled production release
│   └── pull_request_template.md
├── docs/
│   ├── README.md
│   ├── 01-product-requirements.md
│   ├── 02-system-architecture.md
│   ├── 03-folder-structure.md
│   ├── 04-database-schema.md
│   ├── 05-api-specification.md
│   ├── 06-ai-rag-architecture.md
│   ├── 07-security-architecture.md
│   ├── 08-development-roadmap.md
│   ├── 09-testing-strategy.md
│   ├── 10-deployment-strategy.md
│   ├── decisions/                     # Architecture decision records as decisions are made
│   └── runbooks/                      # Restore, deletion, key rotation, failed jobs, incidents
├── frontend/
│   ├── package.json
│   ├── package-lock.json              # One package manager and committed lockfile
│   ├── .env.example                   # Public API base URL only
│   ├── next.config.ts
│   ├── tsconfig.json
│   ├── eslint.config.mjs
│   ├── postcss.config.mjs
│   ├── components.json                # Shadcn/UI configuration
│   ├── playwright.config.ts
│   ├── Dockerfile                     # Local/container alternative to Vercel
│   ├── public/
│   │   └── icons/
│   ├── src/
│   │   ├── app/
│   │   │   ├── layout.tsx
│   │   │   ├── page.tsx
│   │   │   ├── globals.css
│   │   │   ├── error.tsx
│   │   │   ├── not-found.tsx
│   │   │   ├── (auth)/
│   │   │   │   ├── login/page.tsx
│   │   │   │   ├── register/page.tsx
│   │   │   │   ├── verify-email/page.tsx
│   │   │   │   ├── forgot-password/page.tsx
│   │   │   │   └── reset-password/page.tsx
│   │   │   └── (vault)/
│   │   │       ├── layout.tsx
│   │   │       ├── library/page.tsx
│   │   │       ├── collections/[collectionId]/page.tsx
│   │   │       ├── documents/[documentId]/page.tsx
│   │   │       ├── chat/page.tsx
│   │   │       ├── chat/[conversationId]/page.tsx
│   │   │       ├── artifacts/[artifactId]/page.tsx
│   │   │       └── settings/page.tsx
│   │   ├── components/
│   │   │   ├── ui/                    # Selected Shadcn components, not entire catalogue
│   │   │   ├── layout/                # Navigation and shared page chrome
│   │   │   └── feedback/              # Error, empty, loading, job status
│   │   ├── features/
│   │   │   ├── auth/                  # Forms, session hooks, CSRF bootstrap
│   │   │   ├── library/               # Upload, documents, collections, tags
│   │   │   ├── sources/               # Safe preview, version banner, citation panel
│   │   │   ├── search/
│   │   │   ├── chat/
│   │   │   ├── summaries/
│   │   │   ├── quizzes/
│   │   │   └── settings/
│   │   ├── lib/
│   │   │   ├── api-client.ts          # Cookies, errors, CSRF header, cancellation
│   │   │   ├── polling.ts             # Backoff, pause on hidden tab, terminal handling
│   │   │   ├── validation.ts
│   │   │   ├── safe-markdown.tsx
│   │   │   └── utils.ts
│   │   └── types/
│   │       ├── api.generated.ts       # Generated from backend OpenAPI after implementation
│   │       └── ui.ts
│   └── tests/
│       ├── e2e/                       # Auth, upload, chat/citations, quizzes, delete
│       ├── accessibility/
│       └── fixtures/                  # Synthetic data only
├── backend/
│   ├── pyproject.toml
│   ├── uv.lock                        # Reproducible Python dependencies
│   ├── .env.example
│   ├── Dockerfile                     # Same image, separate API/worker commands
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   ├── script.py.mako
│   │   └── versions/                  # Reviewed schema migrations
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                    # FastAPI assembly, lifespan, route wiring
│   │   ├── api/
│   │   │   ├── dependencies.py        # Current session, DB transaction, request ID
│   │   │   ├── errors.py              # Shared error envelope
│   │   │   ├── middleware.py
│   │   │   └── v1/router.py
│   │   ├── core/
│   │   │   ├── config.py              # Validated environment settings
│   │   │   ├── security.py            # Hashing, JWT verification, token digests
│   │   │   ├── logging.py
│   │   │   ├── limits.py
│   │   │   └── clock.py               # Injectable time source for expiry tests
│   │   ├── db/
│   │   │   ├── base.py
│   │   │   ├── session.py
│   │   │   └── tenant.py              # Transaction-local owner context for RLS
│   │   ├── modules/
│   │   │   ├── auth/                  # Registration, tokens, sessions, recovery
│   │   │   ├── users/                 # Settings, consent, account deletion
│   │   │   ├── library/               # Documents, versions, collections, tags, uploads
│   │   │   ├── ingestion/             # Ingestion state and pipeline orchestration
│   │   │   ├── search/                # Authorized hybrid retrieval
│   │   │   ├── chat/                  # Conversations and messages
│   │   │   ├── generation/            # Runs, evidence snapshots, artifacts, citations
│   │   │   ├── quizzes/               # Attempts and deterministic grading
│   │   │   ├── jobs/                  # Claims, leases, retries, purge orchestration
│   │   │   └── usage/                 # Quotas, reservations, provider usage
│   │   ├── ai/
│   │   │   ├── contracts.py           # Provider-neutral input/output/error types
│   │   │   ├── registry.py
│   │   │   ├── providers/
│   │   │   │   ├── openai.py
│   │   │   │   └── gemini.py
│   │   │   ├── prompts/               # Versioned Q&A, summary, quiz prompt templates
│   │   │   ├── context.py             # Token budgets and evidence labels
│   │   │   └── validation.py          # Structured output and citation checks
│   │   ├── processing/
│   │   │   ├── contracts.py
│   │   │   ├── pdf.py                 # PyMuPDF
│   │   │   ├── docx.py                # DOCX-specific parser
│   │   │   ├── text.py
│   │   │   ├── html.py
│   │   │   ├── chunking.py
│   │   │   └── sandbox.py
│   │   ├── integrations/
│   │   │   ├── storage.py             # Object-store adapter and signed operations
│   │   │   ├── url_fetcher.py          # SSRF-resistant, bounded network client
│   │   │   ├── malware.py
│   │   │   └── email.py
│   │   └── workers/
│   │       ├── main.py
│   │       ├── dispatcher.py
│   │       ├── handlers.py
│   │       └── maintenance.py         # Lease recovery, abandoned uploads, retention
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       ├── integration/               # Real PostgreSQL/pgvector and object-store emulator
│       ├── contracts/                 # API and provider adapter contracts
│       ├── security/                  # Tenant, SSRF, parser, JWT, CSRF, concurrency
│       ├── evaluations/               # Versioned RAG datasets and evaluation harness
│       ├── migration/
│       └── fixtures/                  # Small synthetic files, malicious-input cases
├── infra/
│   ├── postgres/                     # Local extension bootstrap only
│   ├── storage/                      # Local bucket lifecycle/CORS setup
│   └── deployment/                   # Selected host manifests after host selection
└── scripts/
    ├── export-openapi.py
    ├── verify-config.py
    └── check-migration.py
```

Each backend business module contains `__init__.py`, `models.py`, `schemas.py`, `repository.py`, `service.py`, and `router.py` where applicable. Internal-only modules such as ingestion may omit a router. A service can be split into focused files when it becomes large; never invent a generic abstraction solely to preserve this template.

## Dependency rules

Routes call services, services call repositories and integration interfaces, repositories use SQLAlchemy. Provider adapters never import routes. Workers invoke the same services as HTTP workflows. Frontend features consume generated API types; they never import Python models or duplicate permission decisions.

Frontend uses native fetch and local React state initially. Add a query/state library only when cache coordination requirements justify it. Shadcn components remain editable project code. Backend DTOs use Pydantic validation; SQLAlchemy models stay separate from public response schemas to prevent accidental exposure of internal fields.

`docs/` is the design source of truth. Generated OpenAPI and TypeScript types become build artifacts after implementation; this planning phase does not claim an executable API contract. Test artifacts, local uploads, databases, secrets, and generated build directories are gitignored. The current chat's `work/` and `outputs/` directories are delivery conveniences, not part of this proposed application tree.
