# End-to-end tests

`test_full_portfolio_flow.py` exercises the complete API flow with real
Postgres/SQLite, storage, event log, credit ledger, and the real LangGraph
worker, while external providers are deterministic fakes:

1. Google sign-in and session cookie
2. Durable job creation with an idempotency key
3. LangGraph worker generation, SEO/quality persistence, and events
4. Draft edit and public share/render
5. Dev.to publish with idempotent replay and publication status
6. Payment order, verification, replay, and credit/payment reconciliation

Run:

```bash
pytest tests/e2e
```
