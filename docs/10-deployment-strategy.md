# Deployment strategy

**Status:** Proposed environments and release process. No account, resource, domain, or deployment has been created.

## 1. Production topology

| Component | Target | Operational requirement |
|---|---|---|
| Frontend | Next.js on Vercel, `app.<owned-domain>` | Independent build; public API URL only; private pages not CDN cached |
| API | Managed Docker container service, `api.<owned-domain>` | HTTPS, readiness probes, rolling releases, finite request timeouts |
| Workers | Separate persistent container service using backend image | Durable job polling, graceful shutdown, resource-isolated parser, restricted fetcher |
| Database | Managed PostgreSQL with pgvector | Supported extension/version, TLS/private access, backups/PITR, connection budget |
| Source assets | Private S3-compatible object storage | Encrypted, bounded signed uploads, lifecycle rules, version/retention policy |
| Malware scanning | Managed scanner or isolated scanning service | Updated signatures, authenticated access, fail-closed ingestion |
| Email | Transactional email provider | Verified sender, delivery monitoring, secrets in secret manager |
| Observability | Host logs/metrics plus error tracking as needed | Content redaction, alerts, request/job/run correlation |

Choose backend hosting by persistent worker support, outbound network control, container resource limits, managed PostgreSQL integration, and operational cost. Do not select solely for a free tier. Co-locate API/workers/database/storage in one chosen region initially. Confirm required data residency and provider endpoint availability before launch.

File uploads go directly to object storage and generation runs in workers. Vercel has function execution/payload limits; this design avoids making its frontend functions responsible for long-running ingestion. Recheck the selected plan's limits at deployment rather than freezing a limit from today's documentation. [Vercel function limits](https://vercel.com/docs/functions/limitations)

## 2. Environments

| Environment | Infrastructure and data | AI behavior |
|---|---|---|
| Local | Docker Compose: frontend, API, worker, PostgreSQL/pgvector, storage emulator, scanner, email sink | Fake provider by default; explicit opt-in to live synthetic tests |
| CI | Ephemeral services and isolated test DBs/buckets | Deterministic fakes; secrets only in protected live-test jobs |
| Staging | Production-shaped but smaller; own domain, DB, bucket, keys, sender | Low-budget real provider configuration; synthetic/tester-consented data |
| Production | Dedicated resources and managed secrets | Approved primary provider/profile and enforced budgets |

Never attach a preview frontend to production data or credentials. Preview auth uses exact approved staging origins and sibling domain routing, or remains UI-only with mocks; do not weaken production cookie/CORS policy to make previews work. No real private production documents are copied into test environments.

## 3. Configuration contract

Names below are proposed configuration keys, not credentials. Validate all required settings at startup, and reject inconsistent provider dimensions, unsafe production cookie settings, missing origin allowlists, and missing security secrets.

| Area | Proposed variables |
|---|---|
| Application | `APP_ENV`, `PUBLIC_APP_URL`, `PUBLIC_API_URL`, `CORS_ALLOWED_ORIGINS`, `LOG_LEVEL` |
| Frontend | `NEXT_PUBLIC_API_BASE_URL` only; no provider/storage/database secrets |
| Database | `DATABASE_URL`, `AUTH_DATABASE_URL`, `WORKER_DISPATCH_DATABASE_URL`, deployment-only `MIGRATION_DATABASE_URL`, `DB_POOL_SIZE`, `DB_MAX_OVERFLOW` |
| JWT and CSRF | `JWT_PRIVATE_KEY`, `JWT_PUBLIC_KEYS`, `JWT_ACTIVE_KEY_ID`, `JWT_ISSUER`, `JWT_AUDIENCE`, `ACCESS_TOKEN_TTL_SECONDS`, `REFRESH_TOKEN_TTL_SECONDS`, `CSRF_SIGNING_SECRET` |
| Storage | `S3_ENDPOINT`, `S3_REGION`, `S3_BUCKET`, workload identity or `S3_ACCESS_KEY_ID`/`S3_SECRET_ACCESS_KEY`, `UPLOAD_TTL_SECONDS`, `DOWNLOAD_TTL_SECONDS` |
| Providers | `GENERATION_PROVIDER`, `GENERATION_MODEL`, `EMBEDDING_PROVIDER`, `EMBEDDING_MODEL`, `EMBEDDING_DIMENSIONS`, `EMBEDDING_PROFILE_ID`, `OPENAI_API_KEY`, `GEMINI_API_KEY` |
| Processing | `MAX_UPLOAD_BYTES`, `MAX_PDF_PAGES`, `MAX_SOURCE_TOKENS`, `PARSER_TIMEOUT_SECONDS`, `URL_FETCH_TIMEOUT_SECONDS`, `URL_MAX_BYTES`, `SCANNER_ENDPOINT` |
| Jobs/quotas | `WORKER_CONCURRENCY`, `JOB_LEASE_SECONDS`, `JOB_HEARTBEAT_SECONDS`, `JOB_MAX_ATTEMPTS`, `USER_DAILY_GENERATIONS`, `GLOBAL_AI_DAILY_BUDGET`, `JOB_PAYLOAD_ENCRYPTION_KEY` |
| Email | `EMAIL_PROVIDER`, `EMAIL_API_KEY`, `EMAIL_FROM`, `ACCOUNT_LINK_BASE_URL` |
| Operations | `ERROR_TRACKING_DSN` if used, `AUDIT_RETENTION_DAYS`, `BACKUP_RETENTION_DAYS`, `AI_NOTICE_VERSION` |

Store secrets in hosting secret managers and inject at runtime. CI uses narrowly scoped deployment identities, ideally short-lived federation where supported. Example files contain placeholders and descriptions only. Explicit development settings permit local HTTP; production settings never inherit them. Validate model context size, embedding dimensions, structured-output behavior, and account limits using a capability smoke test during setup/deployment.

## 4. Containers and runtime

Use locked dependencies and pinned supported runtime/base-image versions selected during implementation. Multi-stage builds exclude test data, secrets, package caches, and developer tools from runtime images. Containers run as non-root with a read-only base filesystem and bounded temporary storage. API and worker use the same backend image digest with different entrypoints; migrations run as a separate one-off job with its own role.

Use a small explicit initial footprint: one API instance, one worker with bounded ingestion/generation concurrency, managed database, and storage. These are starting deployment assumptions, not high-availability claims. Increase replicas once load and availability requirements justify them. The runtime's database connection pools plus worker pools must fit below the database limit with room for migrations and maintenance.

Parser subprocess/container has no network access. The URL fetcher has public-web egress but cannot access the database, storage control plane, or cloud metadata directly; communicate through a constrained interface. The worker coordinator has only required database, storage, email, and provider access. A host unable to provide these boundaries is unsuitable for public URL ingestion until an isolated fetch service is added.

On shutdown, stop claiming jobs, let active work finish within a grace period, or allow leases to expire safely. Heartbeats and fencing prevent an old container from publishing after replacement. Do not rely on the container's temporary disk for durable source assets or pending jobs.

## 5. CI/CD and migrations

1. PR checks validate lint/types, tests, migrations, frontend build, dependency/license review, and secret/container scans.
2. Build immutable frontend/backend artifacts and record source revision, image digest, dependency locks, migration head, and model/prompt/profile configuration.
3. Deploy to staging; run migrations once using the migration role, then compatible API/workers and frontend.
4. Run smoke tests for login, upload, queued ingestion, cited answer, quiz, deletion, and failure reporting. Rehearse restore and migration paths for relevant changes.
5. Release to production under the team's release approval process established after this planning approval. Before any destructive change, take/verify a recoverable backup and rehearse the migration.
6. Apply backward-compatible expansion migrations, roll API/workers, then frontend; run production synthetic smoke checks and observe health/queue/error/cost metrics.
7. Backfill and remove old fields only in a later release after all consumers have migrated. Deploying a model/profile change requires its own evaluation evidence.

Never run schema upgrades independently in every web replica on startup. Worker payloads include a schema version; new deployments remain compatible with in-flight jobs or drain them before an incompatible change.

Rollback application images/frontends to a known compatible release. Do not blindly run Alembic downgrade in production; data-destructive or incompatible migrations need a rehearsed forward fix or restore. Embedding changes keep the old profile/version set available until the new index passes evaluation and rollback needs expire.

## 6. Backups, recovery, and deletion

Proposed recovery objectives: **RPO <=1 hour** (maximum acceptable lost committed data) and **RTO <=4 hours** (target time to restore service). These require compatible managed-service plans and a successful drill; they are not presently guaranteed.

Enable daily backups and continuous point-in-time recovery where supported, with 30-day retention. Protect source objects with versioning/backups and lifecycle expiry aligned to the same retention policy. Database references and object keys/checksums allow reconciliation after restore. Keep migration history and deployed configuration snapshots without embedding secret values.

Restore monthly into an isolated environment: select recovery time, restore DB and assets, reapply the deletion-suppression ledger before opening reads or starting jobs, verify object references/checksums and RLS, recover/requeue safe jobs, run smoke tests, and measure actual recovery time. Rotate credentials if an incident may have exposed them.

Deletion makes content unavailable immediately for new access, purges live storage within 24 hours, and lets encrypted backup copies expire within 30 days. Already issued 60-second download URLs and already transmitted provider data have separate constraints. The minimal 35-day suppression ledger prevents deleted sources from resurfacing during restore. Track and alert on missed purge targets; do not report a purge as complete while objects remain unintentionally accessible.

## 7. Monitoring and scaling

Metrics: HTTP latency/error rates, login/replay failures, database connections/lock waits, queue depth and oldest age by type, lease expiry/retries, ingestion success and stages, extraction warnings, provider timeouts/rate limits, token usage/cost, citation validation failures, insufficient-evidence rate, storage utilization, and purge backlog.

Initial alerts: API 5xx >5% for 5 minutes; readiness failure >2 minutes; oldest generation job >2 minutes; ingestion job >10 minutes; repeated lease expiry; provider spend reaches 80%/100% of daily cap; purge exceeds 24 hours; backup/restore verification failure. Tune thresholds after baseline traffic; never place source content in alert payloads.

Scale workers when queue wait dominates; scale API when request CPU/latency warrants it; tune DB indexes/pools when query plans show need. Add approximate indexes only with authorized filtered-retrieval recall tests. Consider a dedicated broker only when PostgreSQL queue contention or throughput becomes a measured problem. Cache public/static content freely; private retrieval/answer caches require owner, source-version, profile, and deletion-aware keys and are deferred initially.

## 8. Cost and launch checklist

Monthly cost model: frontend hosting + API/worker runtime + database storage/compute/backups + object storage/egress + scanning/email + embedding tokens + generation input/output tokens + observability. No fixed estimate is credible until region, plans, document volume, and model choices are known. Record measured cost per ingestion, answer, summary, and quiz during pilot and adjust quotas accordingly.

Before launch, verify DNS/TLS, exact CORS origins, secure cookies/CSRF, least-privilege roles, provider notice/configuration, secret rotation, scanner/fetch isolation, quotas and spend cap, alert delivery, backup restore, deletion, known limitation text, and owner acceptance of pilot results. Production deployment is future work; this task ends with the design pack and awaits implementation approval.
