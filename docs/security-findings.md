# Security findings tracker

Source: [`Review.md`](../Review.md) §8. Update the status and add a PR link as each item is fixed.

**Status key:** Open · In progress · Fixed · Accepted risk

| ID | Severity | Finding | Week | Status | PR / notes |
|---|---|---|---|---|---|
| S1 | P0 | `mock` login bypass | 1 | Fixed (Week 1) | Branch removed; regression test added |
| S2 | P0 | Google token audience and `email_verified` not checked | 1 | Fixed (Week 1) | Audience, issuer, and verified-email checks added |
| S3 | P1 | Integration tokens and password hash returned by APIs | 1, 5 | Fixed (Week 5) | `UserOut`/`AdminUserOut` return only status; secrets moved to the encrypted vault |
| S4 | P0 | Payment plan tampering | 2 | Fixed (Week 2) | Server-side plan/amount checks + Razorpay order lookup |
| S5 | P0 | Payment replay | 2 | Fixed (Week 2) | Unique payment ID, exactly-once grant, webhook event idempotency |
| S6 | P1 | Blog filename collisions | 3, 9 | Fixed (Week 3) | Owner/job-scoped storage paths + collision test |
| S7 | P1 | Public static drafts | 3, 9 | Fixed (Week 3) | Broad `/static` removed; public access requires `is_public` |
| S8 | P1 | Image filename path traversal | 3 | Fixed (Week 3) | Server UUID filenames + path-root validation |
| S9 | P1 | OTP generation, storage, and limits | 4 | Fixed (Week 4) | `secrets`, HMAC hash, 5 attempts, 3 sends/15 min |
| S10 | P1 | OTP logged when SMTP is missing | 4 | Fixed (Week 4) | OTP is never logged; SMTP failure returns 503 |
| S11 | P1 | Synchronous SMTP in async handlers | 4 | Fixed (Week 4) | SMTP runs in a thread with a 10s timeout |
| S12 | P1 | Seven-day JWT in `localStorage` | 5 | Fixed (Week 5) | 15-minute access tokens, rotating refresh cookie, server-side revocation |
| S13 | P1 | Email and Google ID not unique | 1 | Fixed (Week 1) | Unique indexes + `0002_auth_unique` migration + dedupe script |
| S14 | P1 | `ENCRYPTION_KEY` not enforced at startup | 1, 5 | Fixed (Week 0) | Settings require a valid Fernet key in staging/production |
| S15 | P1 | Plaintext fallback on decryption failure | 5 | Fixed (Week 5) | Versioned key ring; unknown key/invalid token fails closed |
| S16 | P1 | Public status and stream endpoints | 3, 7 | Fixed (Week 3) | Status owner-only; SSE short-lived signed token |
| S17 | P1 | Rate limiting by proxy IP, per process, only `/generate` | 4, 16 | Fixed (Week 4) | User/IP-aware limiter, applied to auth/payment/publish/support, optional Redis |
| S18 | P1 | Stored XSS in public render | 3 | Fixed (Week 3) | `nh3` sanitizer + escaped title/meta + strict CSP |
| S19 | P1 | Publish endpoints missing ownership checks | 3, 15 | Fixed (Week 3) | All publish/teaser routes enforce ownership |
| S20 | P1 | No `.dockerignore`; secrets in image | 0, 4 | Fixed (Week 4) | `.dockerignore`, non-root user, healthcheck |
| S21 | P1 | Broken requirements and Docker path | 4 | Fixed (Week 4) | Clean requirements, Gunicorn/psycopg2, Docker build in CI |
| S22 | P1 | Profile upload accepts any type/size | 4 | Fixed (Week 4) | 5 MB cap, JPEG/PNG/WebP only, WebP re-encode, EXIF stripped |
| S23 | P1 | Support endpoint abuse and hardcoded email | 4 | Fixed (Week 4) | Configurable recipient, 3/min limit, threaded email |
| S24 | P1 | No CSP or security headers | 3, 4 | Fixed (Week 3) | API strict CSP + Vercel security headers/CSP |
| S25 | P1 | No audit trail for sensitive actions | 5 | Fixed (Week 5) | Append-only `audit_log`; admin credit/deactivation, vault access, payments, sessions |
| S26 | P1 | In-process jobs lost on restart; no idempotency | 6 | Fixed (Week 6) | Durable `jobs` table, Arq/Redis, idempotency keys, heartbeat, retries, reaper |
| S27 | P1 | In-memory streams lost on restart; wrong-worker SSE | 7 | Fixed (Week 7) | Postgres `job_events`, cursor SSE, polling fallback, no `StreamManager` |
| S28 | P1 | Mutable credits without an audit trail | 8 | Fixed (Week 8) | `credit_ledger`, per-job holds, idempotent grants/refunds, daily reconciliation |
| S29 | P1 | Content tied to one server's local disk | 9 | Fixed (Week 9) | Storage port, S3/R2 adapter, assets, signed URLs, CDN, dual-read migration |
| S30 | P1 | SDK clients constructed inside nodes and services | 10 | Fixed (Week 10) | Ports, adapters, and `app/container.py`; nodes receive injected ports |
| S31 | P1 | SQL composed in routers and services | 10 | Fixed (Week 10) | Repositories own queries; `UnitOfWork` owns session/commit boundaries |
| S32 | P1 | God modules mixed HTTP, application flow, and SDK details | 11 | Fixed (Week 11) | Use cases, `app/api` package, reducer/publishing splits, bounded contexts |
| S33 | P2 | Naive UTC timestamps and deprecated `datetime.utcnow()` | 11 | Fixed (Week 11) | `utcnow()` helper and `UTCDateTime` type decorator |
| S34 | P1 | Graph could not resume, retry, time out, or bound cost | 12 | Fixed (Week 12) | Checkpointer, retry/timeout policies, fallback model, budgets, prompt registry |
| S35 | P1 | Articles could repeat, miss budgets, or publish unsupported claims silently | 13 | Fixed (Week 13) | Editor pass, word/bullet checks, citation registry/liveness, quality report, publishing gate |
| S36 | P1 | Runaway AI cost and no per-job cost visibility | 14 | Fixed (Week 14) | `usage_events`, token/image budgets, model routing, admin cost endpoints |
| S37 | P1 | Unsafe, PII, or plagiarized content could publish | 14 | Fixed (Week 14) | Moderation/PII gate, originality overlap, citation gate |
| S38 | P1 | Publishing could duplicate or lose attempts with no audit/retry | 15 | Fixed (Week 15) | `publications` outbox, idempotency keys, retries, dead-letter, status/retry API |
| S39 | P1 | LinkedIn OAuth/refresh and token lifecycle missing | 15 | Fixed (Week 15) | OAuth state/callback, encrypted refresh token, refresh job |
| S40 | P1 | No structured logs, traces, metrics, or SLO alerts | 16 | Fixed (Week 16) | JSON logs/redaction, OTLP traces, Sentry, Prometheus SLOs/alerts, Grafana dashboard |
| S41 | P1 | No SAST, secret scan, or blocking dependency audit | 16 | Fixed (Week 16) | Bandit, gitleaks, pip-audit/npm audit, CI gates; python-jose replaced with PyJWT |
| S42 | P1 | Backups and disaster recovery were unproven | 16 | Fixed (Week 16) | RDS PITR/S3 versioning Terraform, RTO/RPO, logical and object restore drills |
