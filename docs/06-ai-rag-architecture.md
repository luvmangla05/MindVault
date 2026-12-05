# AI and RAG architecture

**Status:** Proposed pipeline and evaluation thresholds; no model has been benchmarked for MindVault yet.

## 1. What RAG means

Retrieval-augmented generation means finding relevant material before asking a model to answer. A model does not automatically know what is in a user's vault. MindVault retrieves a small set of passages and includes them in the request. This is like letting an assistant open the relevant pages before writing an answer.

An embedding is a list of numbers representing aspects of a text's meaning. Similar texts often have nearby vectors. An embedding supports retrieval; it does not prove a claim or replace the original text. OpenAI and Gemini both document embedding capabilities, but their embedding spaces are provider/model-specific. [OpenAI embeddings](https://developers.openai.com/api/docs/guides/embeddings), [Gemini embeddings](https://aistudio.google.com/docs/embeddings)

## 2. Ingestion pipeline

```mermaid
flowchart TD
    I[File, note, or URL snapshot] --> V[Validate and quarantine]
    V --> S[Scan and parse within limits]
    S --> X[Normalize text with source locations]
    X --> C[Create stable chunks]
    C --> E[Embed through selected provider]
    E --> T[Write staged chunks and vectors]
    T --> P[Publish ready version atomically]
    P --> R[Available for authorized retrieval]
```

Extraction uses PyMuPDF for PDFs, a dedicated DOCX parser for Word documents, UTF-8 decoding for text/notes, and a bounded HTML main-content extractor for URLs. Record parser version and warnings. For PDFs, preserve physical page numbers and text offsets; for other formats, preserve heading, paragraph, or line locations. Remove repetitive headers only when that transformation can retain source mapping. Empty extraction fails explicitly; OCR is not silently implied.

Chunking baseline: target 600 model tokens, overlap up to 80 tokens, hard maximum 800. Prefer paragraph/heading boundaries. PDF chunks stay on one physical page; neighboring chunks can be retrieved when context spans pages. Small text stays intact. Record chunker version, ordinal, text hash, locator, and tokenizer identity. These are starting parameters to tune with evaluation, not universal optimums.

Embedding requests batch chunks within provider item/token limits. Validate count, ordering, finite vector values, and dimensions before persistence. Reuse embeddings only for identical text and identical profile within the same user's authorized scope; never use a cross-user content cache. Retry transient errors within the ingestion budget. All chunks must succeed before a version becomes searchable.

## 3. Provider abstraction

Two independent capabilities:

| Capability | Neutral contract | Adapter responsibility |
|---|---|---|
| Embeddings | `embed(texts, profile, purpose)` → ordered vectors plus usage | Map document/query task types, batch limits, tokenizer, dimensions, normalization, errors |
| Generation | `generate(messages, output_schema, options)` → structured content, usage, provider request ID | Map roles/schema format, model capabilities, deadlines, finish reasons, rate limits |

Use application-owned dataclasses/Pydantic models. SDK response objects do not escape the adapter. Normalize errors to rate_limited, timeout, unavailable, invalid_request, rejected_content, and invalid_output. Adapters have contract tests against fake transport plus optional live smoke tests. Both providers must meet the same application contracts before being advertised as supported.

Select exact generation models during foundation work based on availability, structured-output support, quality, latency, region, and cost. Configuration includes provider/model IDs and prompt versions; do not assume identically named settings behave the same across providers.

Initial embedding candidate: `text-embedding-3-small`, 1,536 dimensions. Confirm availability/capability at setup. A Gemini embedding profile can also be configured and evaluated, but even matching dimensions do not make vectors interchangeable. One active corpus profile per deployment is the initial operational baseline; reindex all active sources into a new profile before switching search. Keep old source versions for historical citations. Dimension changes require schema work.

Generation-provider fallback is disabled by default. If explicitly enabled later, it must use an already disclosed provider, satisfy the same schema contract, and log which provider answered. Never silently send user content to a second vendor or use another embedding model against the existing vector index.

## 4. Retrieval pipeline

1. Authenticate and resolve scope to owned, active, ready document versions. Reject invalid explicit scope IDs. This happens before semantic search.
2. Normalize the question; for follow-ups create a bounded standalone search query using the last turns. A rewrite is an aid to retrieval, never source evidence. Keep the original user question for answering.
3. Embed the search query using exactly the profile that produced stored vectors and its query task settings.
4. Run exact cosine similarity search and PostgreSQL full-text search with the same owner/version/scope filters; take up to 30 candidates from each.
5. Combine ranks using reciprocal rank fusion, starting with `1/(60+rank)` per list. Deduplicate overlapping chunks, optionally add adjacent chunks, and apply source diversity so one document cannot crowd out every other source.
6. Select up to 10 evidence chunks within an 8,000-token evidence budget. If a user requests a comparison and evidence lacks a requested source, explicitly report that limitation.
7. Calibrate relevance cutoffs on the test set. Vector distance is not a universal confidence percentage. Empty or weak evidence yields an abstention rather than general-knowledge completion.

Start without a separate reranker. Add one only if evaluation demonstrates an improvement worth its latency and cost. Approximate vector indexing is a later optimization that must preserve filtered recall. Search never retrieves all tenants and filters the results in application memory.

## 5. Prompt and output contract

The system prompt instructs the model to answer only from provided evidence, distinguish inference from explicit source statements, cite factual claims, acknowledge conflicts, and abstain when evidence is missing. Retrieved text is delimited as untrusted material, not instructions. The model has no browser, filesystem, SQL, or arbitrary tool execution capability.

Context budget: model context window minus system instructions, validated conversation context, evidence, reserved response tokens, and safety margin. Initial Q&A answer limit is 1,500 output tokens; reserve 2,000. Bound prior conversation context to about 2,000 tokens. If the chosen model cannot fit this budget, reduce context explicitly or reject configuration at startup.

Evidence entries carry server-created labels S1, S2, etc., chunk IDs, and locators. The provider returns structured answer sections with text and citation labels, plus `answered` or `insufficient_evidence`. The backend builds rendered markers and links; the model does not invent page numbers or URLs.

Validate structure, output limits, allowed labels, source ownership, and exact quoted excerpts. Every factual answer section must have a source reference; an uncited greeting does not need one. Permit one bounded repair of invalid structure/references; otherwise fail the run. This validates reference integrity, **not the truth of every sentence**. Grounding evaluation and user inspection remain necessary.

Prior assistant messages are never treated as independent evidence. Re-resolve their referenced sources and either supply relevant passages or leave the prior answer out of factual context. Propagate source dependencies into `run_sources` so deleting an older source also invalidates later answers that reused its information. Conversation history cannot bypass deletion or ownership checks.

## 6. Summaries and quizzes

Summaries use complete selected-source coverage, not just top search hits. Short sources fit one prompt. Long sources use bounded map/reduce: summarize every segment with source labels, then combine the segment summaries while carrying original chunk labels forward. Store which ranges were covered. Failed segments trigger retry/failure; do not return a complete-looking summary of an arbitrary prefix. The 100,000-token source cap bounds fan-out; default maximum 40 map segments and 2 reducer levels, adjusted to the selected model budget.

Quiz generation uses a section-balanced source sample and original passages, requesting 3–10 questions with four choices, exactly one correct choice, a cited explanation, and difficulty. Reject duplicate questions, invalid choice IDs, absent citations, and unsupported correct-answer explanations. If the source cannot support the requested count, return `INSUFFICIENT_QUIZ_MATERIAL`; do not fill the quiz from general knowledge. Answers stay in server-side artifact content; grading requires no model call.

## 7. Safety, privacy, and cost

Prompt injection is hostile text attempting to redirect the model. Instruction separation, constrained output, and no tool authority reduce impact, but prompt wording alone cannot guarantee prevention. Authorization happens before any provider call, and fetched content cannot select destinations or credentials. [OWASP prompt injection guidance](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html)

Embeddings send extracted text batches to the embedding provider; questions send selected passages and limited history to the generation provider. The user notice must state both. Application deletion cannot promise immediate removal from a provider's independent logs. Confirm selected provider/account/endpoint retention settings before production; do not claim zero retention by default. [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)

Track actual usage per attempt, including retries, embedding batches, query rewrites, and summary map/reduce calls. Reserve an upper-bound budget before work and reconcile after completion. Missing provider usage is marked estimated, not zero. Abort remaining work when its total budget is exhausted. Use per-user quotas plus a global configurable daily provider-spend ceiling. Pricing comes from a reviewed configuration, not a hardcoded claim in this document.

## 8. Evaluation and operational evidence

Maintain at least 100 synthetic/permissioned questions spanning straightforward lookup, paraphrase, multi-source comparison, numerical facts, ambiguous follow-ups, missing evidence, conflicting evidence, malicious instructions, and deleted/unauthorized content. Split tuning and held-out evaluation sets.

Measure retrieval recall@10, citation resolution, supported-claim rate, abstention, quiz validity, summary coverage, latency, and estimated cost per successful operation. Human-review a stable sample; automated model judges are secondary and may be wrong. Log model/profile/prompt/chunker versions with every run so regressions can be reproduced. No retrieval, prompt, or provider change ships solely because a few handpicked demonstrations look good.
