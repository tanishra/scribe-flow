# Feature flags

Only flags that are actually read by the application are listed here. Stale
Week-by-week plan entries are intentionally kept in `refactor.md` for history.

| Flag | Default | Purpose |
|---|---|---|
| `USE_DURABLE_JOBS` | `false` | Use the Arq/Redis worker path (`true` in compose); `false` keeps the single-process local fallback |
| `USE_OBJECT_STORAGE` | `false` | Use the S3/R2 adapter instead of local `outputs/` |
| `PUBLISH_ASYNC` | `false` | Queue the first publish attempt instead of waiting synchronously |
| `ENABLE_OUTLINE_APPROVAL` | `false` | Pause the graph for outline approval |
| `ENABLE_REACT_RESEARCH` | `false` | Bounded ReAct research loop |
| `ENABLE_EDITOR_PASS` | `true` | Run the editor/quality node |
| `ENFORCE_CITATION_GATE` | `true` | Block open-book/hybrid publishing with weak citations |
| `ENABLE_URL_LIVENESS_CHECK` | `true` | Check cited URLs during the editor pass |
| `ENABLE_MODEL_AB` | `false` | Experiment routing for writer/editor roles |
| `LANGSMITH_TRACING` | `false` | Optional LangSmith tracing (settings are exported to LangChain) |
| `METRICS_ENABLED` | `true` | Expose Prometheus metrics at `/metrics` |
