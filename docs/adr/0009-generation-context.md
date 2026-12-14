# ADR 0009 — Generation bounded context

- **Status:** Accepted
- **Date:** 2026-12-14
- **Week:** 11

## Decision

Generation owns job creation, legacy in-process scheduling, status projection,
draft saving, cancellation, and sharing. `GenerateBlog`, `CancelJob`,
`GetJobStatus`, `SaveDraft`, and `ShareBlog` are explicit use cases. The reducer
is split into merge, image decision, image generation, and final SEO nodes.

## Consequences

- Routers only translate HTTP to use-case calls.
- Graph nodes receive injected LLM, search, image, and ID ports.
- The legacy in-process path remains isolated from the durable worker path.
