# ADR 0003 — Use short-lived sessions with refresh tokens

- **Status:** Implemented (Week 5)
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 5 (implementation)

## Context

The current app issues a seven-day JWT and stores it in `localStorage`. It cannot be revoked, and any XSS can steal it. Google tokens are accepted without an audience check, and a `mock` branch allows arbitrary login.

## Decision

- Verify Google ID tokens with the expected **audience**, issuer, and `email_verified`.
- Issue a short-lived access token (15 minutes) and a refresh token.
- Store refresh tokens hashed in a `sessions` table with revocation support.
- Prefer `httpOnly`, `Secure`, `SameSite` cookies or a backend-for-frontend over `localStorage`.
- Keep email OTP as an alternative, hardened with `secrets`, hashing, attempt limits, and send limits.

## Consequences

- Positive: revocation, limited blast radius, no long-lived bearer token in JavaScript.
- Negative: a refresh endpoint and session management to build and test.
- Follow-up: because Vercel rewrites `/api`, cookies can remain first-party; if the API is called cross-site, use a BFF or `SameSite=None; Secure` and re-check CSRF.
