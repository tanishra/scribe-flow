# Dependency audit — Week 0

Command:

```bash
pip-audit -r requirements.txt
```

The audit is wired into CI as an **informational** step. Week 4 cleaned the direct dependency list, but the remaining advisories need the coordinated LangGraph/LangChain/FastAPI upgrades scheduled for Weeks 12 and 16, so the Python audit stays non-blocking until then. The frontend audit is blocking for production dependencies (`npm audit --omit=dev --audit-level=high`); remaining low/moderate advisories are in build-time dev dependencies.

## Findings

The first audit flagged advisories in the LangChain/LangGraph family, Starlette, `ecdsa`, and `orjson`. The exact list changes as advisories are published; re-run the command for the current state.

| Package | Current | Notes |
|---|---:|---|
| `langchain-core` | 1.2.5 | Several advisories; fixed in later 1.2/1.3 releases |
| `langgraph` | 1.0.5 | Advisory fixed in 1.0.10+ |
| `langsmith` | 0.5.0 | Several advisories; newer 0.8+ releases |
| `langchain-openai` | 1.1.6 | Advisory fixed in 1.1.14 |
| `langchain-classic` | 1.0.1 (transitive) | Fixed in 1.0.7 |
| `langchain-text-splitters` | 1.1.0 (transitive) | Fixed in 1.1.2 |
| `langgraph-checkpoint` | 3.0.1 (transitive) | Fixed in 4.x; requires a LangGraph upgrade |
| `langgraph-sdk` | 0.3.15 (transitive) | Fixed in 0.4.4; requires a LangGraph upgrade |
| `starlette` | 0.50.0 (transitive) | Fixed in 1.x; requires a FastAPI upgrade |
| `ecdsa` | 0.19.2 (transitive) | No fixed release listed; consider replacing `python-jose` with `PyJWT` |
| `orjson` | 3.13.0 (transitive) | Advisories listed; newer release may be required |

## Decision

Week 0 does **not** perform a risky major upgrade. The goal is to establish a baseline and a scan, not to destabilize the app while security fixes are about to land.

The remediation is staged:

1. **Week 1/5:** replace `python-jose` with `PyJWT` during auth hardening, if the feature set allows it. This removes the `ecdsa` dependency.
2. **Week 4:** clean and pin the direct dependencies, add the Docker/frontend CI jobs, and apply the safe frontend updates (`npm audit fix` reduced 21 advisories to 8). The Python audit stays informational because the remaining fixes are major upgrades.
3. **Week 6:** add Arq for durable jobs. Arq requires `redis<6`, so the Python client is pinned to 5.3.1 while the Redis server remains 7.x.
4. **Week 12:** upgrade LangGraph/LangChain as one deliberate change with the event-mapping and graph integration tests, then make `pip-audit` blocking.
5. **Week 16:** re-run the audit, upgrade FastAPI/Starlette if compatible, and block the release on remaining high/critical advisories.

## Rules

- Do not upgrade an AI dependency and change prompt behavior in the same PR.
- Every upgrade needs a passing test suite and a smoke generation on staging.
- If an advisory has no fix and no exploit path in this app, record it as accepted risk with a review date.
- Re-run `pip-audit` weekly and before every release.
