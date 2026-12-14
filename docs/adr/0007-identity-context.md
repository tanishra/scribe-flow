# ADR 0007 — Identity bounded context

- **Status:** Accepted
- **Date:** 2026-12-14
- **Week:** 11

## Decision

Identity owns profile changes, session-facing user data, and integration
credential updates. HTTP adapters call `app.modules.identity.UpdateProfile`;
the use case owns validation, LinkedIn URN lookup, credential-vault writes, and
audit-compatible persistence.

## Consequences

- Profile behavior is testable without FastAPI or provider SDKs.
- Credential secrets remain write-only and encrypted at rest.
- Password authentication is not part of identity; the unused `password_hash`
  column was removed.
