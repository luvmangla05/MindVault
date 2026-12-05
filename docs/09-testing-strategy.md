# Testing strategy

**Status:** Test plan only. No application tests have been run because implementation has not begun.

## 1. Principles and tools

Use Pytest for backend unit, integration, API contract, migration, security, and RAG evaluation tests. Use Playwright for browser journeys and accessibility checks. Exercise real PostgreSQL with pgvector for database behavior; SQLite cannot validate vector operators, RLS, job locking, or PostgreSQL constraints. Use an S3-compatible local service and email sink for integration tests.

Tests protect important behavior and failure modes, not internal function names. Small pure functions can use unit tests; transaction, ownership, lease, and deletion guarantees need integration tests. Default CI uses deterministic fake provider responses and no paid external calls. A separate restricted live-provider suite verifies real credentials, embedding dimensions, output formats, and API compatibility against synthetic data.

## 2. Test layers

| Layer | Examples | Run when |
|---|---|---|
| Unit | Input validation, chunk boundaries/location mapping, token budgets, citation labels, quiz grading, error translation | Every relevant PR |
| Database integration | Constraints, compound FKs, RLS, leases, reservations, idempotency, publish/delete races | Every backend PR |
| HTTP contract | Request validation, safe response projections, status/error envelope, cookies, ETags, cursors | Every API PR |
| Provider contract | Ordered vectors, dimension mismatch, schema errors, timeout/429 translation, malformed output | Every AI adapter change |
| End-to-end | Account → upload → ready → question → citation → summary → quiz → delete | Every merge candidate; focused subset per PR |
| Security | Cross-user requests, injection, SSRF, upload bombs, CSRF, JWT/session replay | Every release; relevant cases per PR |
| RAG evaluation | Retrieval, grounded claims, abstention, summary coverage, quiz validity | Retrieval/model/prompt/chunker changes and releases |
| Operational | Migration, backup restore, rolling API/worker compatibility, lease recovery, purge | Staging release rehearsal |
| Performance | Concurrent uploads/search/questions; realistic vector corpus and queue waits | Before launch and material capacity changes |

## 3. Required backend cases

### Identity and authorization

Password hashes verify without storing plaintext. JWT rejects wrong signature, issuer, audience, algorithm, key ID, and expired/not-yet-valid values. Current session revocation defeats an otherwise valid JWT. Refresh rotates atomically; reuse revokes family; simultaneous refresh follows the documented client coordination/failure behavior. Reset tokens are expiring and single-use; reset revokes all sessions. Registration/recovery do not disclose whether an email exists through response content.

For every owned endpoint, create accounts A and B and attempt reads, writes, membership changes, source downloads, citation access, job polling, and related-object submission across owners. Test RLS with actual restricted roles and with missing/stale transaction context. Assert provider transports never receive unauthorized text. Compound FK tests reject mixed-owner relationships even when application service validation is bypassed in a fixture.

### Ingestion and source fidelity

Fixtures include a normal text PDF; multi-page PDF with repeated headers; image-only/encrypted/malformed PDFs; DOCX paragraphs/tables; expansion-bomb DOCX; invalid UTF-8; Markdown XSS; empty note; oversized source; clean static HTML; huge decompressed HTML; blocked URL redirects; and simulated malware/scanner outage. Use harmless synthetic malware-test fixtures with the scanner's documented test mode, not real malicious payloads.

Assert text-to-locator mapping, physical page numbering, chunk overlap and maximum size, immutable source versions, vector count/dimensions, failed-version invisibility, and active-version atomic switch. Check duplicate upload completion, wrong checksum, expired signature/session, abandoned object cleanup, and quota reservation release. A changed title must not break old citations.

### Durable state and concurrency

- Kill a worker before claim, after claim, after provider response, and before commit; recover the lease without duplicate published output.
- Let an expired worker finish after a replacement worker; stale fencing token must prevent publication.
- Delete a document while embedding or generating; no new searchable chunk/result may publish, and objects must be purged.
- Submit the same idempotency key concurrently; get one logical resource. Reuse with a changed body must fail.
- Race uploads and generation requests at quota boundaries; counters and reservations never exceed configured limits.
- Edit a note with stale If-Match; existing data remains unchanged and response is 412.
- Change a collection during a run; frozen run_sources remain stable.
- Delete a source referenced in a prior conversation turn; dependent later results are invalidated and no old text is reused as evidence.

## 4. Browser journeys

Use isolated test accounts and synthetic fixtures. Prefer visible labels and stable test IDs over brittle CSS selectors. Cover desktop Chromium on each PR and Chromium/Firefox/WebKit plus narrow mobile viewport in the release suite.

1. Register, verify via local email sink, log in, refresh session, log out, and reset password.
2. Accept AI notice, upload a PDF, see progress, open extracted preview, retry a simulated retriable failure.
3. Create/edit a note; see updating/older-version behavior; handle stale edit conflict.
4. Import a safe URL and see an unsafe/unsupported import fail clearly.
5. Create collection/tag, organize/filter sources, remove collection without losing documents.
6. Ask a scoped question, inspect citations, ask a follow-up, and receive an insufficient-evidence answer.
7. Generate complete summary, take quiz, validate score and citations; no answer key in pre-attempt network response.
8. Delete source during processing, confirm disappearance from search and dependent results, inspect purge receipt.
9. Verify keyboard navigation, focus after dialogs/errors, screen-reader names/status messages, contrast, and responsive layouts.

E2E tests use a controlled AI adapter for stable assertions. A small staging smoke journey uses the selected real provider and checks behavior without asserting exact prose.

## 5. RAG benchmark and quality gates

At least 100 permissioned/synthetic questions, with labeled source passages and answerability. Reserve a held-out subset never used for prompt tuning. Include lexical and semantic matches, numerical claims, conflicting sources, multi-document questions, follow-ups, unsupported topics, and hostile source instructions. Report sample counts and category scores, not just a single average.

| Metric | Definition | Release target |
|---|---|---|
| Evidence recall@10 | Answerable questions whose required labeled evidence appears among top 10 retrieved chunks; report all-required-evidence separately for multi-source questions | >=85% |
| Citation resolution | Published citation IDs/locations resolve to evidence supplied to that run and still authorized at publication | 100% |
| Supported-claim rate | Human-reviewed factual claims supported by the cited passages | >=90% |
| Correct abstention | Unanswerable questions receiving an explicit insufficient-evidence answer without invented facts | >=90% |
| Quiz structural validity | Correct number of questions, four distinct choices, one answer key, valid citations | 100% published quizzes |
| Quiz grounding | Reviewed correct answers and explanations supported by source | >=90% |
| Summary processing coverage | All eligible source segments processed, or output clearly partial/failed | 100% accounting |
| Isolation | Cross-user evidence or asset leakage | Zero observed in all adversarial cases |

A citation pointing to a real page is insufficient if that page does not support the claim. Human review distinguishes these conditions. Summaries also need manual coverage review of labeled key points; processing every segment alone does not prove a good summary. Automated LLM judges assist triage but do not replace deterministic checks or human review.

## 6. Performance and reliability

Benchmark with a documented staging configuration and a seeded corpus of 100 users with 100 documents each, initially 20,000 chunks per active test account; record actual row/vector totals and source distributions. Exercise 20 concurrent active users, including 5 simultaneous Q&A requests and 2 ingestions. Measure server latency separately from browser transfer, provider time, and queue wait. Do not extrapolate capacity claims beyond the tested corpus and hardware.

Proposed targets from PRD: metadata p95 <500 ms; search <2 s; Q&A completion <45 s; 20-page text-PDF ingestion <3 min. A separate saturation test checks graceful 429/backpressure behavior and recovery; no requirement to maintain low latency under unlimited load. Test provider timeouts/429s, storage outage, DB restart, worker restart, scanner failure, and full quota. Recovery must not violate ownership, correctness, or retention.

Migration tests cover clean install, previous-release upgrade, data backfill, constraints, and RLS. Restore drill recovers DB and assets into an isolated environment, reapplies the deletion ledger, and verifies withheld deleted documents cannot be read or reindexed.

## 7. CI and release gates

CI: formatting/lint and TypeScript checks → unit/contract tests → real DB integration/migrations → frontend build → core Playwright suite → dependency/secret/container checks. Run independent jobs in parallel where practical. Use sanitized synthetic data only; fork PRs do not receive production secrets. Store failed-test artifacts with short retention and avoid sensitive cookie/body capture.

Required gates: all important automated tests green, no unresolved critical/high security findings affecting exposed behavior, all isolation/citation-integrity gates met, held-out RAG metrics reviewed, performance budget met or explicitly revised with owner approval, restore/deletion drill passed, and release notes describe remaining limitations. Coverage reports are diagnostic; start with an 80% backend branch target and full coverage of critical ownership/token/lease branches, without writing meaningless tests to inflate percentages.

Flaky tests are investigated and assigned an owner. Do not silently retry a security failure until it passes. Record exact dependency/model/prompt versions and test environment in release evidence.
