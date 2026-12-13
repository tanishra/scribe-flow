# Security findings tracker

Source: [`Review.md`](../Review.md) §8. Update the status and add a PR link as each item is fixed.

**Status key:** Open · In progress · Fixed · Accepted risk

| ID | Severity | Finding | Week | Status | PR / notes |
|---|---|---|---|---|---|
| S1 | P0 | `mock` login bypass | 1 | Fixed (Week 1) | Branch removed; regression test added |
| S2 | P0 | Google token audience and `email_verified` not checked | 1 | Fixed (Week 1) | Audience, issuer, and verified-email checks added |
| S3 | P1 | Integration tokens and password hash returned by APIs | 1, 5 | Fixed (Week 1) | `UserOut`/`AdminUserOut` return only integration status; Week 5 vault remains |
| S4 | P0 | Payment plan tampering | 2 | Fixed (Week 2) | Server-side plan/amount checks + Razorpay order lookup |
| S5 | P0 | Payment replay | 2 | Fixed (Week 2) | Unique payment ID, exactly-once grant, webhook event idempotency |
| S6 | P1 | Blog filename collisions | 3, 9 | Fixed (Week 3) | Owner/job-scoped storage paths + collision test |
| S7 | P1 | Public static drafts | 3, 9 | Fixed (Week 3) | Broad `/static` removed; public access requires `is_public` |
| S8 | P1 | Image filename path traversal | 3 | Fixed (Week 3) | Server UUID filenames + path-root validation |
| S9 | P1 | OTP generation, storage, and limits | 4 | Open | |
| S10 | P1 | OTP logged when SMTP is missing | 4 | Open | |
| S11 | P1 | Synchronous SMTP in async handlers | 4 | Open | |
| S12 | P1 | Seven-day JWT in `localStorage` | 5 | Open | |
| S13 | P1 | Email and Google ID not unique | 1 | Fixed (Week 1) | Unique indexes + `0002_auth_unique` migration + dedupe script |
| S14 | P1 | `ENCRYPTION_KEY` not enforced at startup | 1, 5 | Fixed (Week 0) | Settings require a valid Fernet key in staging/production |
| S15 | P1 | Plaintext fallback on decryption failure | 5 | Open | |
| S16 | P1 | Public status and stream endpoints | 3, 7 | Fixed (Week 3) | Status owner-only; SSE short-lived signed token |
| S17 | P1 | Rate limiting by proxy IP, per process, only `/generate` | 4, 16 | Open | |
| S18 | P1 | Stored XSS in public render | 3 | Fixed (Week 3) | `nh3` sanitizer + escaped title/meta + strict CSP |
| S19 | P1 | Publish endpoints missing ownership checks | 3, 15 | Fixed (Week 3) | All publish/teaser routes enforce ownership |
| S20 | P1 | No `.dockerignore`; secrets in image | 0, 4 | In progress (Week 0) | `.dockerignore` added; non-root/healthcheck in Week 4 |
| S21 | P1 | Broken requirements and Docker path | 4 | Open | |
| S22 | P1 | Profile upload accepts any type/size | 4 | Open | |
| S23 | P1 | Support endpoint abuse and hardcoded email | 4 | Open | |
| S24 | P1 | No CSP or security headers | 3, 4 | Fixed (Week 3) | API strict CSP + Vercel security headers/CSP |
