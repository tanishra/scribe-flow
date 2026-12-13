# Runbook — AI provider outage

## Symptoms

- A spike in LLM, image, or search errors.
- Jobs fail at the same stage.
- Retry counts increase and queue latency grows.

## Checks

1. Check the provider status page and the error rate by provider/model.
2. Look for 429 (rate limit), 5xx, timeout, or auth errors.
3. Confirm the API key is valid and has quota.
4. Check whether the fallback model is configured and healthy.

## Actions

- Let per-node retries run with backoff.
- Switch to the fallback model/provider if the outage is prolonged.
- Pause new jobs if the queue is growing faster than it drains.
- Communicate degraded service if the outage affects users.
- Release credit holds for terminal failures.

## Rollback / notes

- Do not disable retries globally; cap them instead.
- Record which provider/model failed for the post-incident review.
- Add the incident to the eval notes if quality changed.
