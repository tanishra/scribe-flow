# Security findings tracker

Source: [Final security review](final-security-review.md) and the internal audit notes. Update the status and add a PR link as each item is fixed.

**Status key:** Open · In progress · Fixed · Accepted risk

| ID | Severity | Finding | Status | PR / notes |
|---|---|---|---|---|
| S1 | P0 | `mock` login bypass | Fixed | Branch removed; regression test added |
| S2 | P0 | Google token audience and `email_verified` not checked | Fixed | Audience, issuer, and verified-email checks added |
| S3 | P1 | Integration tokens and password hash returned by APIs | Fixed | `UserOut`/`AdminUserOut` return only status; secrets moved to the encrypted vault |
| S4 | P0 | Payment plan tampering | Fixed | Server-side plan/amount checks + Razorpay order lookup |
| S5 | P0 | Payment replay | Fixed | Unique payment ID, exactly-once grant, webhook event idempotency |
| S6 | P1 | Blog filename collisions | Fixed | Owner/job-scoped storage paths + collision test |
| S7 | P1 | Public static drafts | Fixed | Broad `/static` removed; public access requires `is_public` |
| S8 | P1 | Image filename path traversal | Fixed | Server UUID filenames + path-root validation |
| S9 | P1 | OTP generation, storage, and limits | Fixed | `secrets`, HMAC hash, 5 attempts, 3 sends/15 min |
| S10 | P1 | OTP logged when SMTP is missing | Fixed | OTP is never logged; SMTP failure returns 503 |
| S11 | P1 | Synchronous SMTP in async handlers | Fixed | SMTP runs in a thread with a 10s timeout |
| S12 | P1 | Seven-day JWT in `localStorage` | Fixed | 15-minute access tokens, rotating refresh cookie, server-side revocation |
| S13 | P1 | Email and Google ID not unique | Fixed | Unique indexes + `0002_auth_unique` migration + dedupe script |
| S14 | P1 | `ENCRYPTION_KEY` not enforced at startup | Fixed | Settings require a valid Fernet key in staging/production |
| S15 | P1 | Plaintext fallback on decryption failure | Fixed | Versioned key ring; unknown key/invalid token fails closed |
| S16 | P1 | Public status and stream endpoints | Fixed | Status owner-only; SSE short-lived signed token |
| S17 | P1 | Rate limiting by proxy IP, per process, only `/generate` | Fixed | User/IP-aware limiter, applied to auth/payment/publish/support, optional Redis |
| S18 | P1 | Stored XSS in public render | Fixed | `nh3` sanitizer + escaped title/meta + strict CSP |
| S19 | P1 | Publish endpoints missing ownership checks | Fixed | All publish/teaser routes enforce ownership |
| S20 | P1 | No `.dockerignore`; secrets in image | Fixed | `.dockerignore`, non-root user, healthcheck |
| S21 | P1 | Broken requirements and Docker path | Fixed | Clean requirements, Gunicorn/psycopg2, Docker build in CI |
| S22 | P1 | Profile upload accepts any type/size | Fixed | 5 MB cap, JPEG/PNG/WebP only, WebP re-encode, EXIF stripped |
| S23 | P1 | Support endpoint abuse and hardcoded email | Fixed | Configurable recipient, 3/min limit, threaded email |
| S24 | P1 | No CSP or security headers | Fixed | API strict CSP + Vercel security headers/CSP |
| S25 | P1 | No audit trail for sensitive actions | Fixed | Append-only `audit_log`; admin credit/deactivation, vault access, payments, sessions |
| S26 | P1 | In-process jobs lost on restart; no idempotency | Fixed | Durable `jobs` table, Arq/Redis, idempotency keys, heartbeat, retries, reaper |
| S27 | P1 | In-memory streams lost on restart; wrong-worker SSE | Fixed | Postgres `job_events`, cursor SSE, polling fallback, no `StreamManager` |
| S28 | P1 | Mutable credits without an audit trail | Fixed | `credit_ledger`, per-job holds, idempotent grants/refunds, daily reconciliation |
| S29 | P1 | Content tied to one server's local disk | Fixed | Storage port, S3/R2 adapter, assets, signed URLs, CDN, dual-read migration |
| S30 | P1 | SDK clients constructed inside nodes and services | Fixed | Ports, adapters, and `app/container.py`; nodes receive injected ports |
| S31 | P1 | SQL composed in routers and services | Fixed | Repositories own queries; `UnitOfWork` owns session/commit boundaries |
| S32 | P1 | God modules mixed HTTP, application flow, and SDK details | Fixed | Use cases, `app/api` package, reducer/publishing splits, bounded contexts |
| S33 | P2 | Naive UTC timestamps and deprecated `datetime.utcnow()` | Fixed | `utcnow()` helper and `UTCDateTime` type decorator |
| S34 | P1 | Graph could not resume, retry, time out, or bound cost | Fixed | Checkpointer, retry/timeout policies, fallback model, budgets, prompt registry |
| S35 | P1 | Articles could repeat, miss budgets, or publish unsupported claims silently | Fixed | Editor pass, word/bullet checks, citation registry/liveness, quality report, publishing gate |
| S36 | P1 | Runaway AI cost and no per-job cost visibility | Fixed | `usage_events`, token/image budgets, model routing, admin cost endpoints |
| S37 | P1 | Unsafe, PII, or plagiarized content could publish | Fixed | Moderation/PII gate, originality overlap, citation gate |
| S38 | P1 | Publishing could duplicate or lose attempts with no audit/retry | Fixed | `publications` outbox, idempotency keys, retries, dead-letter, status/retry API |
| S39 | P1 | LinkedIn OAuth/refresh and token lifecycle missing | Fixed | OAuth state/callback, encrypted refresh token, refresh job |
| S40 | P1 | No structured logs, traces, metrics, or SLO alerts | Fixed | JSON logs/redaction, OTLP traces, Sentry, Prometheus SLOs/alerts, Grafana dashboard |
| S41 | P1 | No SAST, secret scan, or blocking dependency audit | Fixed | Bandit, gitleaks, pip-audit/npm audit, CI gates; python-jose replaced with PyJWT |
| S42 | P1 | Backups and disaster recovery were unproven | Fixed | RDS PITR/S3 versioning Terraform, RTO/RPO, logical and object restore drills |
