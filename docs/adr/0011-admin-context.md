# ADR 0011 — Admin bounded context

- **Status:** Accepted
- **Date:** 2026-12-14
- **Week:** 11

## Decision

Admin owns operational read models and administrative actions: statistics,
user status, credit adjustments, blog status, audit reads, and feedback. The
stats read model is a use case (`GetAdminStats`); mutations continue to use
audited application services.

## Consequences

- Admin routes stay thin and query repositories/use cases.
- Every sensitive mutation keeps an audit row in the same transaction.
- Admin cannot read credential secrets.
