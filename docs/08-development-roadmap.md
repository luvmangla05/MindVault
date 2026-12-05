# Development roadmap

**Current phase: design review.** All implementation phases below are unstarted. Approval of this documentation is the gate to application coding.

## 1. Delivery approach

Build small end-to-end increments with a working UI, real persistence, validation, and tests. Keep each feature's state explicit: planned, in progress, implemented, verified, or deferred. A mock provider can support development, but a mocked demo is never labeled production AI integration.

The following effort bands assume one experienced full-stack engineer, timely product decisions, and access to hosting accounts. They are planning estimates in engineering days, not committed calendar dates. The full MVP is roughly 51–81 engineering days before contingency; part-time availability, unknown infrastructure, or extraction issues can extend it.

| Phase | Scope | Estimate | Exit gate |
|---|---|---:|---|
| 0. Approval | Review PRD, architecture, limits, privacy/deletion rules | Owner-dependent | Written approval or requested revisions; no code before approval |
| 1. Foundation | Repository layout, pinned dependencies, local containers, typed config, migrations, CI, health checks, provider capability spike, host/region choices | 4–6 days | Local API/UI/DB/storage start reproducibly; empty/prior migration tests pass; decisions recorded |
| 2. Identity and ownership | Registration, verification, login/refresh/logout, recovery, settings/consent, session revocation, RLS, quotas | 6–9 days | Two-account isolation, CSRF, refresh replay, reset/revocation tests pass |
| 3. Library and ingestion | Collections/tags, upload sessions/storage, worker leases, PDF/text/notes, DOCX, safe URL import, retry, source previews, deletion | 10–15 days | Supported fixtures ingest; invalid inputs fail safely; interrupted worker recovers; deletion race tests pass |
| 4. Retrieval | Chunking, location maps, embeddings, profile enforcement, exact vector + full-text retrieval, scope UI | 6–10 days | Held-out retrieval target met; no cross-account candidates; source locators resolve |
| 5. Cited chat | Conversations, queued generation, provider adapters, evidence validation, abstention, follow-ups, usage accounting | 7–11 days | Both adapters satisfy contracts; live selected-provider smoke tests pass; grounded-answer gates met |
| 6. Learning tools | Complete-coverage summaries, validated quizzes, attempts/results, outdated-result UI | 5–8 days | Summary coverage and quiz validity tests pass; no answer key in pre-attempt response |
| 7. Hardening and launch | Full Playwright journeys, accessibility, load/security checks, observability, backup/restore drill, staging and production rollout | 8–14 days | Release checklist passed; rollback and purge runbooks verified |
| 8. Pilot feedback | Small opt-in pilot, quality/latency/cost review, usability fixes | 5–8 days | Owner accepts measured usefulness and cost; known limitations documented |

Estimate total excludes owner approval waiting time and includes pilot engineering effort. Provider/licensing procurement and domain setup can run alongside approved foundation work, but no external purchase is implied by this plan.

## 2. Dependencies and demonstrations

Foundation precedes authentication; tenant isolation precedes exposing library data; ingestion precedes retrieval; retrieval quality precedes cited chat; source/citation integrity precedes learning tools. Security and tests are part of each phase, not deferred wholesale to hardening.

At each phase, demonstrate one concrete outcome: secure login, a real processed PDF, a source-located search result, a cited answer, a complete summary, a graded quiz, then deletion and restore behavior. Every demonstration identifies which provider is live and which dependencies are mocked.

## 3. Definition of done

- User-facing behavior meets its PRD acceptance criteria, including loading, empty, error, and unauthorized cases.
- API validation, ownership checks, transactional behavior, and quota enforcement are complete.
- Important automated tests pass; meaningful negative and race cases are included.
- Migrations are reviewed and tested; secrets stay outside source control.
- Logs/metrics identify failures without recording private content.
- Accessible UI and supported-device behavior are reviewed.
- Documentation/OpenAPI/generated frontend types match the implementation.
- Known limitations are visible; no placeholder action implies success.

## 4. Decisions during approved implementation

| Decision | Proposed starting point | Resolve by |
|---|---|---|
| First generation provider/model | Evaluate OpenAI and Gemini; choose one primary | Phase 1 capability spike |
| Embeddings | OpenAI 1,536-dimensional candidate; evaluate retrieval | Phase 1, confirm in phase 4 |
| Hosting/region | Managed containers and pgvector database in one region; Vercel UI | Phase 1 |
| Object storage and malware scanner | S3-compatible storage with constrained uploads; managed or isolated scanner | Phase 1 |
| Email delivery | Transactional provider; local sink in development | Phase 2 |
| PyMuPDF distribution/license fit | Review selected package and intended deployment terms | Phase 1, before distribution |
| Daily AI budget | Owner-configurable ceiling informed by pilot measurements | Phase 1 initial cap; phase 8 tuning |
| Public-launch target | Pilot first, then broader access after gates | Phase 7 |

PyMuPDF's project documents licensing choices; review applicability for the planned product rather than assuming a deployment license. [PyMuPDF license information](https://pymupdf.readthedocs.io/en/latest/about.html#license-and-copyright)

## 5. Later roadmap

After MVP evidence supports further investment: improve extraction and OCR; add evaluated reranking/streaming; add better study modes and exports; introduce suggested relationships with supporting passages; consider collaboration with an explicit workspace membership and permissions migration.

Each addition gets a small product specification, acceptance criteria, cost/security review proportional to its impact, and a migration plan where necessary. The architecture leaves extension points but does not create unused services or graph tables now.
