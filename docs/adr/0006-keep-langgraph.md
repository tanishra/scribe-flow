# ADR 0006 — Keep LangGraph; do not rewrite the pipeline as ReAct

- **Status:** Accepted
- **Date:** 2026-12-13
- **Week:** 0 (decision), Week 12 (implementation)

## Context

The content pipeline has known stages: route, research, plan, write sections in parallel, illustrate, and finalize. It already uses LangGraph for state, fan-out, and streaming. ReAct agents decide their own next step, which is powerful for open-ended work but expensive and hard to evaluate for a paid content pipeline.

## Decision

- Keep **LangGraph** as the main orchestrator.
- Keep **LangChain** as the model/tool integration layer.
- Use **chains** only for small deterministic steps (router, SEO, teaser).
- Add a **bounded ReAct research subgraph** only behind a flag, with search-only tools, a maximum of five steps, a timeout, and a cost cap.
- Do not replace the main workflow with autonomous agents.

## Consequences

- Positive: deterministic stages, testable prompts, bounded cost, replayable progress.
- Negative: less adaptive than a fully autonomous agent.
- Follow-up: add Postgres checkpointing, retries, timeouts, a prompt registry, and evals in Week 12.
