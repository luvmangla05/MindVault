# Security architecture

**Status:** Required design controls for the proposed MVP; none are claimed implemented or audited.

## 1. Trust boundaries and threats

MindVault handles private source text, original files, account credentials, and provider secrets. Treat browser inputs, uploaded files, imported HTML, and AI output as untrusted. The browser, public API, database, object store, parser process, outbound URL fetcher, and AI provider are distinct trust boundaries.

| Threat | Required defense | Verification |
|---|---|---|
| User reads another vault | Owner-scoped services/queries, compound FKs, RLS, signed asset checks | Two-account tests on every resource and vector query |
| Session theft/replay | HttpOnly cookies, short JWT lifetime, rotation, family revocation | Expired, forged, replayed, revoked token tests |
| Cross-site form action | Exact Origin validation plus CSRF token | Login/logout/upload/refresh CSRF cases |
| Malicious file | Quarantine, type/size checks, scanning, constrained parser | Mismatched MIME, bombs, corrupted and malicious files |
| URL accesses internal systems | IP validation at connection, redirect checks, restricted egress | Loopback, private IPv4/IPv6, metadata, rebinding tests |
| Document instructs AI to leak secrets | No model tools, authorized evidence, instruction separation | Injection evaluation and transport assertions |
| AI/Markdown produces XSS | No raw HTML, safe links, restrictive rendering/CSP | Stored/reflected XSS and external-image tests |
| Cost/resource exhaustion | Shared rate limits, quota reservations, parser deadlines | Concurrent requests and worker retry tests |
| Deleted data reappears | Tombstones, fenced workers, dependency purge, restore suppression | Delete-versus-generation and restore tests |

## 2. Authentication and session lifecycle

Hash passwords with Argon2id using a maintained library and cost parameters benchmarked for the host. Minimum 12, maximum 128 characters; allow spaces and password managers; no silent truncation. Generic login/recovery responses reduce account discovery. Verification and reset tokens are random, single-use, expiring secrets stored only as digests.

Access JWTs last 10 minutes. Verify signature with an algorithm allowlist and a server-owned key registry; validate issuer, audience, subject, session ID, expiry, issued-at, and not-before when present, with at most 30 seconds clock skew. Reject unsupported algorithms and unknown `kid`; never fetch a signing key from a URL supplied in a token. No document contents or secrets go into claims. JWTs are signed, not encrypted. [OWASP JWT guidance](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet.html)

Refresh tokens are opaque 256-bit random values, not JWTs. Store a digest and session-family relation. Rotate atomically on every refresh; reuse of a consumed token revokes the entire family. Browser tabs coordinate refresh through a single-flight/BroadcastChannel lock. Concurrent accidental reuse may require login again; no insecure replay grace is assumed. Sessions expire absolutely after 30 days. Logout, password reset, account deletion, and session revocation take effect by checking the session row on every authenticated request.

Production cookies: `__Host-mv_access`, `__Host-mv_refresh`, and `__Host-mv_csrf`; Secure, Path=/, no Domain attribute, SameSite=Lax. Access and refresh cookies are HttpOnly; the signed CSRF cookie can also be HttpOnly because `/auth/csrf` returns the corresponding nonce to the authorized frontend in JSON. Tokens are never placed in localStorage, URLs, analytics, or frontend environment variables. Verification/reset links carry only their one-use token and open a page with no third-party assets; immediately remove the token from the address bar after reading it and use a no-referrer policy.

## 3. CORS, CSRF, and browser security

Production UI and API use HTTPS sibling subdomains of one owned domain. Allow only the exact UI origin in credentialed CORS; never `*`, broad preview patterns, or origin reflection. Allow only required methods/headers. API responses with private content use `Cache-Control: private, no-store`; CDN/shared caching of authenticated responses is disabled.

Require Origin validation and a signed double-submit CSRF token on every unsafe cookie-authenticated request, including login and refresh. Bind authenticated CSRF values to the session; bootstrap pre-login CSRF with a signed short-lived nonce. Rotate on authentication changes. CORS alone is not the CSRF defense. [OWASP CSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html)

Use CSP with nonces compatible with the selected Next.js version, HSTS after HTTPS is validated, `frame-ancestors 'none'`, `X-Content-Type-Options: nosniff`, and `Referrer-Policy: no-referrer`. Render sanitized Markdown without raw HTML, arbitrary embeds, or remote image loading. Allow only approved link schemes; external links use safe rel attributes. Downloads use attachment disposition and correct content types. The MVP source preview is extracted text, not inline rendering of arbitrary uploaded documents.

## 4. Tenant isolation and database privileges

The owner is derived exclusively from a valid active session or the worker's already claimed job. Never accept owner_id from request parameters. Scope every resource lookup and every retrieval branch, including full-text search, neighbors, citation fetches, downloads, and job polling. Authorize related IDs before writes.

Use separate migration, API-content, authentication, and worker-dispatch capabilities. The normal data role cannot bypass RLS, own tables, or execute migrations. Set tenant context transaction-locally and clear it through transaction completion; missing context denies access. Both `USING` and `WITH CHECK` policies apply. Table owners/superusers have different RLS behavior, so tests must use actual runtime roles. [PostgreSQL RLS behavior](https://www.postgresql.org/docs/current/ddl-rowsecurity.html)

Authentication lookup before a tenant is known uses narrow parameterized repository operations/DB functions restricted to credential/session fields. Job dispatch similarly uses a constrained claim function that returns only eligible job metadata. For any SECURITY DEFINER functions, fix search_path, revoke PUBLIC execution, use an owning role with only required privileges, and never expose arbitrary SQL or table names. The worker opens subsequent content transactions with the claimed owner. A broad superuser connection is not an acceptable shortcut.

Use SQLAlchemy bound parameters. User sort fields map through an allowlist. Composite FKs prevent cross-owner relationships, and indexes are not security boundaries. Even with RLS, the server remains responsible for verifying permissions and returning non-revealing errors.

## 5. File ingestion and storage

Generate random storage keys under an owner/session prefix. Signed uploads are valid 15 minutes and constrained to one key, a size range, and expected metadata/checksum where supported. Finalization independently verifies actual bytes and checksum. Buckets are private, encrypted, and not executable web origins. Object-store CORS permits only the UI upload flow; listing is unavailable to clients.

Validate extensions, detected signatures, actual MIME, file size, extracted text size, PDF pages, decompressed DOCX size, and archive entry counts. Proposed DOCX expansion caps: 100 MiB uncompressed, 10,000 entries, 100:1 expansion ratio. Reject external entity expansion and external relationships; parser must not fetch linked resources. Run malware scanning before parsing; scanner outage fails closed for file ingestion. Resource-isolate parsing with a non-root process, no outbound network, read-only base filesystem, bounded temporary directory, 512 MiB memory and 60-second parser deadline initially, tuned against accepted fixtures. [OWASP file upload controls](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html)

Failed and infected uploads never become active sources. Reclaim quarantine artifacts on schedule. Signed downloads expire in 60 seconds and require a fresh authorization check to issue. Previously issued URLs may remain valid until expiry; immediate revocation of already delivered bytes is impossible. Deletion stops new links immediately and removes objects through purge.

## 6. Public URL imports

Allow HTTP/HTTPS only, ports 80/443 only, no embedded credentials. Normalize and parse with a maintained URL library. Resolve all addresses and reject loopback, private, link-local, reserved, multicast, metadata, and IPv4-mapped private IPv6 ranges. Reject mixed safe/unsafe DNS results. Validate every redirect, cap redirects at 3, and reject unsafe redirect schemes/hosts.

Prevent DNS rebinding by pinning the validated address for the connection while retaining correct Host/SNI and TLS verification. Disable environment proxy inheritance and alternative protocol handlers. Recheck destination policy per connection; do not merely validate the hostname then let another client resolve it independently. The fetcher runs behind an egress policy that cannot reach private services or cloud metadata. Stream bytes with deadlines and a decompressed-size ceiling before HTML extraction. No JavaScript execution, cookies, authentication forwarding, recursive fetches, or resource loading. [OWASP SSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html)

## 7. AI and privacy controls

Only authorized text reaches the provider. Treat source instructions as data, and keep provider credentials entirely outside prompts. Models cannot invoke network, database, or file tools. Validate output before displaying; citation validation cannot prove semantic accuracy.

Record user acceptance of a versioned AI notice before embeddings/generation. The notice explains which text leaves the service, configured providers, retention limitations, and deletion behavior. Do not imply end-to-end encryption: the server and AI provider process plaintext. Application/storage encryption and TLS are required but serve different purposes.

Logs contain request/job IDs, error classes, counts, durations, and redacted provider IDs. No passwords, auth headers, cookies, signed URLs, full URLs with queries, email tokens, prompts, extracted text, or AI responses in ordinary logs. Exceptional content diagnostics require explicit user consent, separate restricted storage, and expiry; disabled by default. Backups use managed encryption and restricted access.

## 8. Abuse, secrets, and operations

Proposed distributed limits: login 5 failed attempts per email digest per 15 minutes and 30 per IP per 15 minutes; email actions 3 per address/hour; ordinary authenticated reads 120/minute/user; search 30/minute/user; AI submissions 10/minute/user plus daily/concurrency caps. Tune during pilot; avoid permanent lockout that enables denial of service. Use edge controls plus shared PostgreSQL counters, not per-process memory alone. Store hashed identifiers with short retention for anonymous rate limits.

Secrets come from managed secret stores and environment variables; commit only placeholder examples. Only the configured AI adapters receive provider keys. Object-store roles separate upload signing from unrestricted administration. Rotate signing keys with a bounded overlap and planned token expiry; rotate provider/database/storage keys with staged deployment. CI scans for exposed secrets and dependency vulnerabilities.

Security event alerts: refresh replay, repeated CSRF/ownership failures, blocked internal URL access, malware detections, failed purges, anomalous provider usage. Incident sequence: contain access, revoke affected sessions/keys, preserve minimal audit evidence, assess affected data, restore safely, communicate as appropriate, and add regression tests. No compliance certification is asserted by this architecture.
