# Service level objectives

The Prometheus rules in `infra/prometheus/alerts.yml` and the Grafana dashboard
in `infra/grafana/dashboards/authograph-overview.json` encode these objectives.

| SLI | SLO | Measurement |
|---|---|---|
| API latency | p95 < 300 ms | `authograph_http_request_duration_seconds` |
| Generation success | > 97% | `authograph_jobs_total{kind="generation",status="succeeded"}` / total |
| Generation latency | p95 < 5 minutes | `authograph_job_duration_seconds` |
| Stream availability | > 99.9% | `1 - failed/started` from `authograph_sse_streams_total` |
| Publish success | > 98% | `authograph_publications_total{status="published"}` / total |
| Queue freshness | oldest job < 5 minutes | `authograph_queue_oldest_age_seconds` |
| Payment integrity | zero mismatches | `authograph_payment_mismatches_current` |
| Storage health | zero write/read errors | `authograph_storage_errors_total` |
| Provider rate limits | < 5% of LLM calls are 429 | `authograph_llm_errors_total{error_kind="429"}` |

## PromQL

```promql
# API p95
histogram_quantile(
  0.95,
  sum(rate(authograph_http_request_duration_seconds_bucket{route!="<unmatched>"}[5m])) by (le)
)

# Generation success ratio
sum(rate(authograph_jobs_total{kind="generation",status="succeeded"}[30m]))
/
clamp_min(sum(rate(authograph_jobs_total{kind="generation"}[30m])), 0.001)

# Generation p95
histogram_quantile(
  0.95,
  sum(rate(authograph_job_duration_seconds_bucket{kind="generation"}[15m])) by (le)
)

# Stream availability
1 - (
  sum(rate(authograph_sse_streams_total{event="failed"}[10m]))
  /
  clamp_min(sum(rate(authograph_sse_streams_total{event="started"}[10m])), 0.001)
)

# Publish success
sum(rate(authograph_publications_total{status="published"}[30m]))
/
clamp_min(sum(rate(authograph_publications_total[30m])), 0.001)
```

## Error budget policy

- **Warning burn**: investigate within one business day; do not start risky
  migrations until the burn is understood.
- **Critical burn** (generation or payments): freeze feature deploys, page the
  on-call owner, and use the matching runbook.
- A release that would consume more than 25% of the remaining 30-day error
  budget requires an explicit exception in the release notes.

## Instrumentation notes

- API latency uses the matched route template, not raw paths, to keep label
  cardinality bounded.
- Jobs record terminal status in the worker wrapper; queued rows also increment
  the retry counter.
- Provider errors are mapped to bounded `error_kind` labels (`429`, `auth`,
  `timeout`, `5xx`, or exception class).
- Cost is an estimate from `usage_events` and provider pricing settings; it is
  not billing-grade.
- Metrics are exposed at `/metrics`. If `METRICS_TOKEN` is set, scrape with a
  bearer token and keep the endpoint private.
