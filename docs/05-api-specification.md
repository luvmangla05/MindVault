# API endpoint specification

**Status:** Proposed REST contract. No endpoints are implemented. FastAPI OpenAPI becomes the executable contract during implementation.

## 1. Shared conventions

- Base path `/api/v1`; JSON request/response bodies unless explicitly listed. Health routes are outside this prefix.
- Browser authentication uses Secure, HttpOnly cookies. Unsafe methods require a valid Origin and `X-CSRF-Token`, including login/refresh. `GET /auth/csrf` initializes the token. No JWTs appear in response JSON or browser storage.
- Authenticated endpoints require an active session; ingestion/generation also require verified email and accepted AI-processing notice. User ID comes from the session, never the request body.
- UUIDs identify resources. UTC timestamps use ISO 8601 with `Z`. IDs below such as `doc_1` are explanatory placeholders; production IDs must be valid UUIDs.
- Reject unknown body fields and enforce input length/enums. Common list query: `limit` 1–100 (default 20), `cursor?`. Response: `{items: [...], next_cursor: string|null}`. Cursor is opaque and binds sort/filter state; default stable order is `(created_at DESC,id DESC)`.
- Owned resource missing or owned by someone else returns `404`. Invalid credentials return generic `401`; unverified/consent-required use `403` with a safe code. Deleted resource IDs also return `404` except a deletion receipt.
- Required `Idempotency-Key` (UUID) on upload initialization/finalization, note/URL creation, message submission, generation requests, quiz submission, and purge requests. Same key plus same body replays the same resource result; different body returns `409 IDEMPOTENCY_CONFLICT`. Concurrent duplicate requests serialize. Keys last 24 hours.
- Upload initialization replay can issue fresh upload credentials for the same unexpired session; do not persist signed credentials in the idempotency response. Expired sessions return `410 UPLOAD_EXPIRED` and require a new key.
- `If-Match: "<revision>"` is required on document metadata/note updates. Missing precondition is `428`; stale revision is `412`. Document responses include ETag and revision.
- No provider names, raw exceptions, private object keys, password hashes, or token digests are exposed through generic serialization. Provider choice is server configuration, not arbitrary client input.

### Errors

```json
{
  "error": {
    "code": "DOCUMENT_NOT_READY",
    "message": "This document is still being processed.",
    "details": {"document_id": "doc_1"},
    "request_id": "req_1"
  }
}
```

Codes/statuses: `400` malformed request; `401` unauthenticated/expired; `403` CSRF, verification, consent; `404` not found; `409` conflicting workflow/idempotency; `410` expired upload; `412` stale revision; `413` too large; `415` unsupported media; `422` schema/input validation; `428` missing revision; `429` rate or quota limit; `503` dependency temporarily unavailable. Rate-limit responses include `Retry-After`. Accepted work that later fails is reported through the job's structured error, not a retroactive HTTP error.

## 2. Authentication and user settings

`Public` below still requires Origin/CSRF validation on unsafe requests. Email delivery always uses generic accepted responses to avoid account enumeration.

| Method / path | Access and request | Successful response |
|---|---|---|
| GET `/auth/csrf` | Public; allowed browser origin | 200 `{csrf_token, expires_at}`; sets matching signed bootstrap cookie, Cache-Control no-store |
| POST `/auth/register` | Public `{email,password,display_name?}`; password 12–128 chars | 202 generic `{message}`; existing email indistinguishable; queues verification email when appropriate |
| POST `/auth/verify-email` | Public `{token}` | 200 `{verified:true}`; expired/used invalid token gives generic 400 |
| POST `/auth/resend-verification` | Public `{email}` | 202 generic `{message}` |
| POST `/auth/login` | Public `{email,password}` | 200 `{user}` plus access/refresh/CSRF cookies; unverified user can access verification/settings only |
| POST `/auth/refresh` | Refresh cookie and CSRF; no live access JWT required | 204; rotates refresh secret and access JWT |
| POST `/auth/logout` | Refresh/access session if present and CSRF | 204; revokes current family and clears cookies; idempotent |
| POST `/auth/forgot-password` | Public `{email}` | 202 generic `{message}` |
| POST `/auth/reset-password` | Public `{token,new_password}` | 204; consumes token, updates hash, revokes all sessions |
| GET `/users/me` | Authenticated | 200 `User` |
| PATCH `/users/me` | `{display_name?}` | 200 `User`; email changes deferred |
| PUT `/users/me/ai-consent` | `{notice_version,accepted:true}` | 200 `{notice_version,accepted_at}`; unknown notice version rejected |
| GET `/users/me/sessions` | Authenticated | 200 list `{id,created_at,last_seen_at,expires_at,current,user_agent_summary}` |
| DELETE `/users/me/sessions/{id}` | Owned session | 204; clearing current session also clears cookies |
| GET `/users/me/usage` | Authenticated | 200 `{period,storage_bytes,reserved_bytes,document_count,requests,limits}` |
| DELETE `/users/me` | `{password}` plus idempotency key; recent reauthentication checked | 202 `{deletion_id,status:"queued"}`; all sessions revoked and cookies cleared; no authenticated polling after account deletion |

`User = {id,email,display_name,email_verified,ai_consent_version,created_at}`. Authentication rate limits apply before password hashing and email enqueueing.

## 3. Library and ingestion

| Method / path | Request | Successful response |
|---|---|---|
| POST `/uploads` | `{filename,media_type,size_bytes,sha256}`; all required; filename 1–255 chars | 201 `{upload_id,upload_url,form_fields,expires_at,max_bytes}`; quota reserved for 15 minutes |
| POST `/uploads/{id}/complete` | `{title?,collection_ids?,tag_ids?}`; verifies stored object | 202 `{document:Document,version_id,job:JobRef}`; one document per upload session |
| POST `/notes` | `{title,body,collection_ids?,tag_ids?}` | 202 `{document,version_id,job}` |
| PUT `/documents/{id}/note` | Note only; `{body}` and If-Match | 202 `{document,version_id,job}`; revision increments; reject a second pending edit with 409 |
| POST `/url-imports` | `{url,title?,collection_ids?,tag_ids?}` | 202 `{document,version_id,job}`; URL syntax checked before enqueue, network safety checked at fetch |
| GET `/documents` | `kind?`, `status?`, `collection_id?`, `tag_id?`, `q?` title/metadata search, pagination | 200 paginated `Document` |
| GET `/documents/{id}` | Owned document | 200 `Document` with latest job summary and warnings |
| PATCH `/documents/{id}` | `{title}` and If-Match; other metadata fields not writable here | 200 `Document` |
| GET `/documents/{id}/versions` | Pagination | 200 version metadata, active marker, state, dates, error/warnings; no raw object keys |
| GET `/documents/{id}/versions/{versionId}/content` | Ready owned version; `cursor?`, `limit` 1–50 text segments | 200 `{items:[{text,locator}],next_cursor}`; sanitized extracted text |
| POST `/documents/{id}/versions/{versionId}/download` | CSRF; source asset exists | 200 `{download_url,expires_at}`; signed download valid 60 seconds, attachment disposition, no-store |
| POST `/documents/{id}/retry` | `{version_id}`; idempotency key | 202 `{document,version_id,job}`; only retriable failed latest version; same stored source |
| DELETE `/documents/{id}` | Idempotency key | 202 `{deletion_id,job}`; immediate tombstone and dependent-output invalidation |
| GET `/deletions/{id}` | Owned receipt, active account | 200 `{id,target_type,status,requested_at,completed_at,error?}` |

`Document = {id,kind,title,revision,status,active_version_id,latest_version_id,collection_ids,tag_ids,created_at,updated_at,warnings}`. Public `status` is derived: `queued`, `processing`, `ready`, `failed`, `updating`, or `update_failed`. Internal deletion state is not a library entry. A ready active version can coexist with an updating/failed latest version.

Upload completion rejects mismatched size/checksum/type. Declared MIME and extension are not trusted; worker verifies detected type and parser limits. Unsupported input can fail asynchronously with `UNSUPPORTED_FILE`, `ENCRYPTED_PDF`, `NO_EXTRACTABLE_TEXT`, `MALWARE_DETECTED`, `EXTRACTION_LIMIT`, or `UNSAFE_URL`. Source file names are display metadata, never storage paths.

## 4. Collections and tags

| Method / path | Request | Response |
|---|---|---|
| GET `/collections` | Pagination | 200 collection list with counts |
| POST `/collections` | `{name,description?}` | 201 `{id,name,description,document_count}` |
| PATCH `/collections/{id}` | `{name?,description?}` | 200 updated collection |
| DELETE `/collections/{id}` | Owned collection | 204; documents preserved |
| PUT `/collections/{id}/documents/{documentId}` | Empty body; both owned | 204 idempotent membership |
| DELETE `/collections/{id}/documents/{documentId}` | Both owned | 204 idempotent removal |
| GET `/tags` | Pagination | 200 tag list |
| POST `/tags` | `{name}` | 201 `{id,name}` |
| PATCH `/tags/{id}` | `{name}` | 200 tag |
| DELETE `/tags/{id}` | Owned tag | 204; documents preserved |
| PUT `/documents/{id}/tags/{tagId}` | Both owned | 204 idempotent membership |
| DELETE `/documents/{id}/tags/{tagId}` | Both owned | 204 idempotent removal |

Collection names 1–100 chars, descriptions <=500, tag names 1–50. Trim surrounding whitespace; normalize names for case-insensitive uniqueness. Duplicate names return `409 NAME_EXISTS`.

## 5. Search and conversations

Scope is a discriminated union: `{type:"vault"}`, `{type:"collection",collection_id:UUID}`, or `{type:"documents",document_ids:[UUID,...]}`. Explicit document lists contain 1–20 unique IDs. Validate all IDs; do not silently drop forbidden IDs. Collection/vault scope naturally excludes non-ready documents and reports the excluded count. An explicitly selected non-ready document returns `409 DOCUMENT_NOT_READY`.

| Method / path | Request | Response |
|---|---|---|
| POST `/search` | `{query,scope,limit?}`; limit 1–20, default 10 | 200 `{results:[{document_id,version_id,chunk_id,title,excerpt,locator,rank}],excluded_not_ready_count}` |
| POST `/conversations` | `{title?,scope}` | 201 `Conversation` |
| GET `/conversations` | Pagination | 200 paginated conversations |
| GET `/conversations/{id}` | Owned | 200 `Conversation` |
| PATCH `/conversations/{id}` | `{title?,scope?}`; no active answer run | 200 `Conversation`; otherwise 409 |
| DELETE `/conversations/{id}` | Owned | 204; hides immediately, cancels pending work, removes messages/runs in bounded purge work |
| GET `/conversations/{id}/messages` | `after_sequence?`, `limit` <=100 | 200 `{items:[Message],next_sequence}` in ascending sequence order |
| POST `/conversations/{id}/messages` | `{content}` plus idempotency key | 202 `{user_message:Message,assistant_message:Message,run_id,job}` |

`Conversation = {id,title,scope,created_at,updated_at}`.

`Message = {id,sequence,role,status,content,run_id,citations,created_at}`. A completed answer additionally provides `answer_status: answered|insufficient_evidence` and `source_version_warning?`. `citations` contains server-generated metadata, never a model-selected external URL. Only one active answer run is allowed per conversation (`409 CONVERSATION_BUSY`). A failed answer remains visible as failed; resubmitting creates a new message/run, not a fake completed response.

Search embeds the query synchronously with a 15-second total deadline, uses quota limits, and returns `503 SEARCH_UNAVAILABLE` on provider failure. The UI distinguishes this from zero matches. Similarity/rank scores are not presented as answer confidence.

### Cited-answer shape

```json
{
  "id": "message_1",
  "role": "assistant",
  "status": "completed",
  "answer_status": "answered",
  "content": "The light-dependent reactions occur in the thylakoid membranes [S1].",
  "run_id": "run_1",
  "citations": [{
    "id": "citation_1",
    "label": "S1",
    "document_id": "doc_1",
    "version_id": "version_1",
    "title": "Biology notes",
    "locator": {"kind": "pdf", "page": 7},
    "excerpt": "..."
  }]
}
```

The snippet shows only relevant fields. The server validates citation membership; semantic support is evaluated separately. An insufficient-evidence message has an empty citation array unless it explicitly explains a limitation supported by retrieved material.

## 6. Summaries, quizzes, and citations

| Method / path | Request | Response |
|---|---|---|
| POST `/summaries` | `{document_id,version_id?,length:"short"|"detailed"}` plus idempotency key | 202 `{run_id,job}`; missing version resolves current active version and is frozen |
| POST `/quizzes` | `{document_id,version_id?,question_count:3..10,difficulty:"easy"|"medium"|"hard"}` plus key | 202 `{run_id,job}` |
| GET `/artifacts` | `kind?`, `document_id?`, pagination | 200 paginated artifact metadata |
| GET `/artifacts/{id}` | Owned, not invalidated | 200 summary content/citations or quiz questions/choices; no answer key before submission |
| DELETE `/artifacts/{id}` | Owned | 204; hides immediately, queues purge of attempts/run content; source preserved |
| POST `/quizzes/{artifactId}/attempts` | `{answers:[{question_id,choice_id}]}` plus idempotency key | 201 `{id,correct_count,question_count,results:[{question_id,correct_choice_id,is_correct,explanation,citations}]}` |
| GET `/quizzes/{artifactId}/attempts` | Pagination | 200 own attempts |
| GET `/quiz-attempts/{id}` | Owned | 200 complete graded result |
| GET `/citations/{id}` | Owned, source/run still available | 200 `{id,label,document_id,version_id,title,locator,excerpt,is_outdated}` |

Quiz submissions require exactly one valid choice for every question, with no duplicates or unknown IDs; otherwise `422`. Regeneration creates a new immutable artifact. Reattempts are allowed; answer secrecy is a user-experience choice, not an examination security guarantee. Summary `coverage` is `complete` or `partial` with `omissions`; MVP defaults to failing on incomplete processing rather than silently truncating.

## 7. Jobs and operations

| Method / path | Access / response |
|---|---|
| GET `/jobs/{id}` | Owned; 200 `Job` |
| GET `/health/live` | Public minimal 200 `{status:"ok"}` when process alive |
| GET `/health/ready` | Infrastructure probe; 200 when DB/schema/storage configuration ready, 503 otherwise; no details/secrets |

`JobRef = {id,status,poll_url}`. `Job = {id,kind,status,progress,stage,attempt_count,created_at,updated_at,result,error}`. `result` is a discriminated pointer: `{type:"document",document_id,version_id}`, `{type:"message",conversation_id,message_id}`, `{type:"artifact",artifact_id}`, or `{type:"deletion",deletion_id}`. Job result retrieval always reauthorizes its target. Background email job internals are not exposed through user job routes.

Typical generation: POST → 202 job/run → poll every 2 seconds, back off to 10 seconds → succeeded → GET result. Pause polling when the tab is hidden; resume on focus. A browser timeout does not cancel accepted work. Jobs can fail after submission and include `{code,message,retryable}`. No user-controlled arbitrary job payload or worker command endpoint exists.

OpenAPI contract tests must cover each implemented route, all schema projections, status codes, ownership failures, and idempotency. Streaming, public API keys, provider selection by end users, bulk export, and admin endpoints are not MVP API promises.
