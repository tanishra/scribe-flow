# Security

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Use GitHub's private
security advisory flow for this repository, or contact the maintainer directly.
Include the affected endpoint, reproduction steps, and impact.

## Authentication model

- Google sign-in verifies the ID token signature, issuer, audience, and
  `email_verified` claim.
- Email sign-in uses a short-lived one-time code.
- Access tokens are signed JWTs; they are being shortened and moved to
  refreshable sessions in Week 5.
- Integration credentials are encrypted at rest and are never returned by the
  API. The browser only receives `connected`, `masked_hint`, and
  `last_updated`.

## Secrets

- Never commit `.env` or real credentials.
- Use `.env.example` as the template.
- Production secrets belong in a secrets manager, not in the repository or an
  image layer.
- Rotate any credential that may have been exposed.

## Current hardening plan

The week-by-week remediation plan lives in [`refactor.md`](refactor.md), and the
finding tracker is in [`docs/security-findings.md`](docs/security-findings.md).
