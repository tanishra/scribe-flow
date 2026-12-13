# Baseline metrics

Run the read-only snapshot against the current database:

```bash
python scripts/baseline_metrics.py
```

Record the values here in Week 0, then update them at the end of every week.

| Metric | Baseline (Week 0) | Current | Target |
|---|---:|---:|---:|
| Users | ___ | ___ | — |
| Blogs | ___ | ___ | — |
| Completed blogs | ___ | ___ | — |
| Completion rate | ___ | ___ | > 97% |
| Transactions | ___ | ___ | — |
| Revenue (paise) | ___ | ___ | — |
| Generation p95 latency | ___ | ___ | < 5 minutes |
| Jobs stuck > 10 minutes | ___ | ___ | 0 |
| Duplicate charges/credits | ___ | ___ | 0 |
| Payment/credit mismatch | ___ | ___ | 0 |
| Publish success rate | ___ | ___ | > 98% |
| Citation coverage (open/hybrid) | ___ | ___ | > 90% |
| Factuality judge score | ___ | ___ | > 4.2 / 5 |
| Duplication between sections | ___ | ___ | < 10% |
| Cost per post | ___ | ___ | Within plan margin |
| API p95 latency | ___ | ___ | < 300 ms |

## Notes

- The script reads counts and status distribution; it does not compute latency or cost.
- Latency and cost come from logs and `usage_events` once Weeks 14–16 land.
- Do not paste production credentials or raw connection strings into this file.
