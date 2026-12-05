# Product Requirements Document

**Status:** Proposed; implementation requires approval.  
**Owner:** MindVault product owner. **Technical responsibility:** application engineering.

## 1. Problem and outcome

Useful information is scattered across files, bookmarks, and notes. Searching filenames does not reliably answer questions, and reading every source repeatedly is slow. MindVault gives each user one private knowledge library with answers that can be checked against their original sources.

The first release should prove this loop: **capture → organize → retrieve → understand → study**. Relationship discovery comes after retrieval and citations are dependable.

## 2. Users and primary journeys

| User | Need | Successful journey |
|---|---|---|
| Student | Understand and revise course material | Upload lecture PDFs, organize a collection, ask questions, take a cited quiz |
| Researcher | Compare evidence across sources | Import papers and URLs, search a topic, ask a scoped question, inspect source passages |
| Knowledge worker | Reuse information from notes and documents | Save notes, tag sources, find a procedure, generate a summary |

Users own independent vaults. The system serves multiple accounts, but each account's data is private. A team workspace and shared documents require a later permission model.

## 3. MVP requirements and acceptance criteria

| ID | Requirement | Acceptance criterion |
|---|---|---|
| FR-01 | Register, verify email, log in, refresh session, log out, reset password | Protected operations reject anonymous or revoked sessions; reset revokes existing sessions |
| FR-02 | Upload PDF, DOCX, TXT, Markdown | Valid upload becomes searchable or receives a specific processing error; original remains private |
| FR-03 | Create and edit plain-text/Markdown notes | Saved edits create a new immutable source version; stale edits return a conflict |
| FR-04 | Import a public static HTML URL | A bounded fetch creates a dated snapshot; unsafe addresses and unsupported pages are rejected |
| FR-05 | Organize documents | Users can rename, collect, tag, filter, and remove documents; collection removal preserves documents |
| FR-06 | Inspect ingestion progress | Queued, scanning, parsing, embedding, ready, failed, and updating states are visible; retriable failures can be retried |
| FR-07 | Search | Title/metadata search and passage search return only owned, ready sources with locations |
| FR-08 | Ask questions | Questions can use the entire vault, a collection, or explicit documents; factual answers include inspectable citations |
| FR-09 | Abstain when evidence is absent | Empty/irrelevant retrieval produces an insufficient-evidence answer without invented citations |
| FR-10 | Keep conversations | Conversation history persists; follow-up questions use bounded prior context and freshly authorized evidence |
| FR-11 | Generate a document summary | Summary covers a selected version using all its text within defined bounds, with citations and coverage status |
| FR-12 | Generate and take a quiz | Generate 3–10 multiple-choice questions from one document; submit answers; receive score, explanations, and citations |
| FR-13 | Delete information | Deletion immediately prevents new retrieval and downloads; purge removes originals and derived content within the retention target |
| FR-14 | Control account and AI processing | Show provider/data-use notice before first ingestion; record consent version; offer account deletion and usage view |

All factual generated output is labeled AI-generated. Non-answer status messages need no citation. The UI must distinguish “processing failed,” “provider unavailable,” and “not enough source evidence.” A failed job is never displayed as a finished summary or answer.

### Input boundaries

- PDFs: selectable text; physical PDF page number is the reliable location. Password-protected and image-only PDFs receive actionable errors. OCR is later.
- DOCX: paragraphs and ordinary tables via a dedicated parser. No macros, legacy `.doc`, embedded-object execution, tracked-change fidelity, or page-accurate Word rendering. Cite headings and paragraph positions.
- TXT/Markdown: UTF-8 text; Markdown is sanitized for display. Raw HTML and embedded remote images are not rendered.
- Notes: editable text/Markdown with version history retained internally for existing citations.
- URLs: one public HTTP(S) HTML page, saved as a snapshot. No login, paywall circumvention, JavaScript browser execution, recursive crawl, or automatic refresh. Redirected PDFs are rejected with an upload instruction in MVP.
- Complex PDF layouts and tables can lose structure. Show extraction warnings; do not claim image/diagram understanding.

### Proposed limits

| Limit | MVP default |
|---|---|
| File size / pages | 20 MiB per file; 500 PDF pages |
| Extracted text | 100,000 model tokens per source; reject excess before embedding |
| Note length | 100,000 Unicode characters |
| Public URL response | 5 MiB decompressed; 3 redirects; 20-second total fetch deadline |
| Account storage | 100 live documents; 500 MiB of stored source assets including retained versions |
| Question | 4,000 characters; scope of at most 20 explicit document IDs |
| Generation | 2 active jobs per user; 100 generation requests/day |
| Ingestion | 2 active jobs per user; 30 accepted sources/day |
| Summary / quiz | One ready document version per request; quiz 3–10 questions |

These limits are enforced server-side, including concurrent requests and storage reservations. They remain environment-configurable within tested bounds. Failed requests do not silently bypass provider-spend limits.

## 4. User experience

Screens: registration/login/recovery; library with collections and tags; upload/import dialog; document details with extraction preview and source locations; chat with scope selector and citations panel; summaries; quiz and results; settings with sessions, usage, AI notice, and account deletion.

The empty library offers upload, note, and URL actions. Processing documents show progress and cannot be selected as ready evidence until a version is published. During a note update, the last ready version remains available and is explicitly labeled as older than the pending edit. First-version failures leave a retry/delete view.

Citations open an owned source excerpt with its title, version date, and PDF page or section/paragraph. A source preview is safe text; original-file download is a separate action. Deleted sources show “source unavailable.” Existing AI text can contain information from those sources; document deletion therefore removes dependent generated results as described in the schema.

Accessibility target: WCAG 2.2 AA design and manual keyboard checks, clear focus, semantic form labels, status announcements, readable contrast, and mobile layouts. Automated accessibility checks supplement manual review.

## 5. Quality and success measures

Targets are provisional acceptance goals measured in staging, not service guarantees:

| Measure | Initial target / method |
|---|---|
| Data isolation | Zero unauthorized rows or assets in adversarial multi-account tests |
| Citation integrity | 100% of published references resolve to authorized supplied evidence |
| Grounded quality | At least 90% supported factual claims on the reviewed evaluation set |
| Retrieval | Evidence recall@10 at least 85% on the curated answerable set |
| Abstention | At least 90% correct abstention on unanswerable questions |
| Metadata API | p95 under 500 ms server time at 20 concurrent active users |
| Search | p95 under 2 seconds excluding cold starts; corpus benchmark documented |
| Q&A | p95 completion under 45 seconds, including ordinary queue wait, at 5 concurrent generation requests |
| Ingestion | p95 under 3 minutes for 20-page text PDFs under 5 MiB at 2 concurrent ingestions |
| Availability | Initial operational objective 99.5% monthly; provider failures reported separately and in end-to-end success |
| Product usefulness | Track time to first ready document, first cited answer, citation opens, quiz completions, and weekly return usage |

Product analytics use counts and IDs, not document contents. Set adoption targets after a pilot establishes a baseline. Persist actual token usage, latency, and provider cost estimates so quality can be evaluated against expense.

## 6. Outside MVP

OCR, image/audio/video understanding, spreadsheet ingestion, advanced table reconstruction, nested folders, collaborative vaults, public sharing, SSO/MFA, billing, offline/mobile apps, browser extensions, connectors, spaced repetition, graph visualization, autonomous agents, fine-tuning, and answer streaming.

Graph discovery later must show evidence for suggested relationships and allow users to reject them. A similarity score alone is not a proven relationship.

## 7. Dependencies and risks

External services: AI provider, object storage, managed database, container hosting, Vercel, transactional email, and a file-malware scanning capability. Slow providers, poor extraction, misleading citations, unsafe URLs, and accidental cross-user queries are the primary engineering risks; the architecture and tests address them directly.

The owner must approve product scope before coding. Region, costs, launch audience, and provider configuration are implementation-phase decisions; no paid services are provisioned by this plan.
