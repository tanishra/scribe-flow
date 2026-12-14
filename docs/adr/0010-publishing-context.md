# ADR 0010 — Publishing bounded context

- **Status:** Accepted
- **Date:** 2026-12-14
- **Week:** 11

## Decision

Publishing owns credential resolution, platform payloads, publication state,
and provider error mapping. `PublishPost` is the use case; Dev.to, Hashnode,
Medium, and LinkedIn live in separate HTTP route modules and separate adapters.

## Consequences

- Adding a platform means adding an adapter and a route, not editing a god
  router.
- Provider-specific payloads never leak into the domain.
- Week 15 adds the outbox/retry layer behind the same use case.
