# MindVault planning pack

**Date:** 5 December 2026  
**Status:** Architecture approved for implementation on 6 December 2026. A local development preview is now implemented; the full target below is not yet complete. See the repository README for current features, limitations, and startup instructions.

MindVault is a Personal AI Knowledge Operating System: a private library that helps you find, understand, and study your own information.

## Read in this order

1. [Product requirements](01-product-requirements.md) — users, scope, acceptance criteria, and initial limits.
2. [System architecture](02-system-architecture.md) — components and how information moves between them.
3. [Complete folder structure](03-folder-structure.md) — the proposed repository, responsibilities, and dependency rules.
4. [Database schema](04-database-schema.md) — tables, relationships, constraints, indexes, and retention.
5. [API specification](05-api-specification.md) — routes, request and response contracts, errors, and background work.
6. [AI and RAG architecture](06-ai-rag-architecture.md) — ingestion, retrieval, providers, citations, and evaluation.
7. [Security architecture](07-security-architecture.md) — identity, isolation, uploads, URLs, privacy, and abuse controls.
8. [Development roadmap](08-development-roadmap.md) — implementation phases and completion gates.
9. [Testing strategy](09-testing-strategy.md) — important tests and measurable release requirements.
10. [Deployment strategy](10-deployment-strategy.md) — environments, configuration, delivery, backups, and operations.

## Architecture in everyday language

Think of MindVault as a library with a research assistant:

- **Next.js is the front desk.** It displays your library, upload progress, questions, and answers.
- **FastAPI is the librarian.** It checks who you are, validates requests, and coordinates the work.
- **Object storage is the filing cabinet.** It keeps original files privately, outside the web server's temporary disk.
- **PostgreSQL is the catalogue.** It remembers document ownership, collections, text, conversations, and processing progress.
- **pgvector is the meaning index.** It helps find passages about an idea even when the question uses different words.
- **A worker is the back-office assistant.** It reads files and performs slow AI tasks while the website remains usable.
- **The AI provider writes a draft from selected passages.** MindVault attaches links to those passages and checks the references. AI can still be wrong; a citation is a way to verify an answer, not a guarantee of correctness.

For example, after you upload a biology PDF, a worker extracts its text and records its page numbers. When you ask about photosynthesis, MindVault finds relevant passages from your library and gives them to an AI model. The answer points back to the PDF pages that were actually used. If the library does not contain enough evidence, the application says so.

## Proposed decisions to approve

| Decision | Proposed baseline |
|---|---|
| Initial audience | Individual learners, researchers, and knowledge workers; private accounts |
| MVP inputs | Text PDFs, DOCX, UTF-8 TXT/Markdown, editable notes, public static HTML URLs |
| MVP output | Library organization, search, cited Q&A, summaries, multiple-choice quizzes |
| Application shape | One repository with separate frontend and backend; modular backend plus worker |
| Storage | PostgreSQL + pgvector, private S3-compatible object storage, PostgreSQL-backed job queue |
| Provider design | OpenAI and Gemini adapters; one selected embedding profile for each indexed version |
| Initial embedding candidate | OpenAI text-embedding-3-small at 1,536 dimensions, subject to a live capability and quality check |
| Auth | Email/password; short-lived JWT in an HttpOnly cookie, rotating opaque refresh tokens |
| Production topology | Next.js on Vercel; managed containers for API/workers; managed PostgreSQL and object storage |
| Deferred scope | OCR, chat streaming, teams, sharing, billing, browser extensions, knowledge graph, autonomous actions |

Limits, service targets, and estimates below are **proposals**, not measured capabilities. English is the initial evaluation language; other languages may work but are not a launch quality claim. Hosting region, budget, provider contracts, email sender, and PyMuPDF licensing need selection during the approved foundation phase. These do not block reviewing the design.

## Document conventions

“MVP” means the first complete release, not a feature that already exists. “Later” means explicitly outside that release. Database and API documents govern persistent fields and wire contracts; PRD governs scope; security requirements apply across all documents. Implementation changes must update the affected documents together.

External links cite primary documentation checked while preparing this plan. Exact dependency versions, provider model availability, and hosting limits must be verified and pinned during implementation. The original planning phase created no application code. Implementation began after approval; see the repository README for the current preview status.

**Approval gate:** satisfied by the owner's instruction to begin MVP v1 on 6 December 2026. Implementation may proceed; the remaining release gates still apply.
