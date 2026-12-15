# Load testing

## Setup

Seed tokens in the same database the target API uses:

```bash
python scripts/load/seed_load_users.py --users 100 --credits 200 \
  --output load_tokens.json
```

Never commit `load_tokens.json`; it contains bearer tokens.

## Profiles

Health/readiness at 10, 50, and 100 concurrent users:

```bash
for users in 10 50 100; do
  LOAD_HOST=http://localhost:8000 \
    locust -f scripts/load/locustfile.py HealthUser \
    --headless -u "$users" -r 10 -t 30s --only-summary
done
```

Generation jobs (requires a staging API with real or mocked provider keys and
a seeded token file):

```bash
LOAD_HOST=https://staging.example.com \
LOAD_TOKENS_FILE=load_tokens.json \
LOAD_TOPIC="Load test article" \
  locust -f scripts/load/locustfile.py GenerationUser \
  --headless -u 10 -r 5 -t 5m --only-summary
```

Repeat with `-u 50` and `-u 100`. Record p95, 95th-percentile job duration,
failure rate, and queue depth against the objectives in [`docs/slo.md`](../../docs/slo.md).

Provider limits: each seeded user has a separate user ID, so per-user API rate
limits do not serialize the test. LLM/provider limits still apply; watch the
429 metric and queue age.
