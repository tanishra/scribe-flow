# Final security review — S1–S24

Date: 2026-12-14
Scope: portfolio release candidate (`v1.0.0-rc.1`), not deployed to production.

Every P0/P1 finding from the original review (`S1`–`S24`) is closed in code and
covered by an automated test or a documented CI/runtime control. No critical
or high findings remain open for the local release candidate.

| ID | Control verified | Evidence |
|---|---|---|
| S1 mock login | Mock branch removed; only verified Google tokens or OTP sessions can issue sessions | `tests/integration/test_auth_security.py::test_mock_login_is_rejected` |
| S2 Google token claims | Audience, issuer, and `email_verified` are checked | `tests/unit/test_google_auth.py` |
| S3 token exposure | Responses expose only integration booleans; credentials live in the encrypted vault | `tests/integration/test_auth_security.py`, `tests/security/test_owasp_suite.py::test_profile_response_does_not_expose_secrets` |
| S4 payment plan tampering | Plan and amount come from the server catalog and are checked against the gateway | `tests/integration/test_payment_api.py`, `tests/unit/test_payment_service.py` |
| S5 payment replay | Unique payment IDs, idempotent webhook events, exactly-once ledger grants | `tests/unit/test_payment_service.py`, `tests/integration/test_payment_api.py` |
| S6 blog file collisions | Keys are scoped by owner and job; filenames are server-generated | `tests/unit/test_storage_service.py`, `tests/integration/test_blog_access.py` |
| S7 public static drafts | Broad static mount removed; public access requires explicit share | `tests/integration/test_blog_access.py`, `tests/security/test_owasp_suite.py::test_public_blog_requires_explicit_share` |
| S8 image path traversal | Path validation rejects traversal/absolute paths; unknown keys fail closed | `tests/unit/test_storage_service.py`, `tests/security/test_owasp_suite.py::test_asset_path_traversal_is_rejected` |
| S9 OTP strength/limits | `secrets` generation, HMAC hashes, attempt lockout, send windows | `tests/unit/test_otp_security.py`, `tests/integration/test_otp_flow.py` |
| S10 OTP logging | OTP codes are never logged; log redaction covers OTP-like context | `tests/unit/test_otp_security.py`, `tests/unit/test_observability.py` |
| S11 SMTP blocking | SMTP runs in a worker thread with a timeout; failure is explicit | `app/services/auth_service.py::send_email_otp`, `tests/integration/test_otp_flow.py` |
| S12 long-lived browser token | Short access token, rotating refresh cookie, server-side revocation; no active token in localStorage | `tests/integration/test_sessions.py`, `tests/security/test_owasp_suite.py::test_frontend_has_no_active_localstorage_token_write` |
| S13 unique identity | Unique email/Google ID constraints and duplicate-merge migration | `alembic/versions/0002_auth_unique_constraints.py`, `tests/integration/test_auth_security.py` |
| S14 encryption key required | Production/staging settings fail fast without a valid Fernet key | `tests/unit/test_settings.py` |
| S15 plaintext fallback | Decryption fails closed for wrong key versions/invalid ciphertext | `tests/unit/test_encryption.py`, `tests/integration/test_credentials.py` |
| S16 public status/stream | Status is owner-only; SSE requires cookie or short-lived signed token | `tests/integration/test_blog_access.py`, `tests/integration/test_job_events.py` |
| S17 rate limits | User/IP-aware limiter on auth, payments, publishing, support, generation | `tests/security/test_owasp_suite.py::test_rate_limit_blocks_repeated_otp_requests`, `tests/integration/test_otp_flow.py`, `tests/integration/test_support.py` |
| S18 stored XSS | Markdown HTML sanitized with nh3; title/meta escaped; strict CSP | `tests/security/test_owasp_suite.py::test_public_render_sanitizes_xss_and_sets_csp`, `tests/unit/test_content_safety.py` |
| S19 publish ownership | Every publish/teaser/retry route enforces owner/admin access | `tests/security/test_owasp_suite.py::test_cross_user_access_is_denied_for_blog_job_asset_and_publish`, `tests/unit/test_publication_outbox.py` |
| S20 Docker image hygiene | `.dockerignore` excludes secrets/artifacts; container runs non-root | `tests/security/test_owasp_suite.py::test_dockerignore_keeps_secrets_out_of_image`, `Dockerfile` |
| S21 dependencies/Docker | Pinned requirements, clean audit, CI Docker build and runtime smoke | `.github/workflows/ci.yml`, `requirements.txt` |
| S22 upload validation | JPEG/PNG/WebP only, 5 MB cap, re-encode and EXIF strip, SVG/HTML rejected | `tests/integration/test_upload.py` |
| S23 support abuse/config | Configurable recipient, rate limit, no bare exception swallowing | `tests/integration/test_support.py`, `app/routers/support.py` |
| S24 CSP/security headers | API headers, public-render CSP, Vercel headers/CSP, HSTS | `tests/security/test_owasp_suite.py::test_security_headers_are_present`, `test_vercel_headers_include_csp_and_hsts` |

## Verification commands

```bash
pytest -q tests/security tests/unit/test_observability.py
pytest -q tests/integration/test_auth_security.py tests/integration/test_payment_api.py
pytest -q tests/integration/test_blog_access.py tests/integration/test_job_events.py
pytest -q tests/integration/test_upload.py tests/integration/test_support.py
```

## Accepted residual risks (not exploitable in the local portfolio release)

- Real provider credentials and third-party OAuth app review are intentionally
  not configured.
- Rate limits default to in-memory storage when `REDIS_URL` is absent; the
  production path uses Redis.
- The service was not subjected to an external penetration test or bug bounty.
- The current dependency audit passes with one time-boxed exception: CVE-2026-137940 in Pillow 13.0.0 has no fixed release yet and is explicitly ignored in CI until upstream patches it.
