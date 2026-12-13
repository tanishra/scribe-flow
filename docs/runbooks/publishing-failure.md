# Runbook — Publishing failure

## Symptoms

- A publish attempt fails or times out.
- A post appears twice on a platform.
- A token is expired or revoked.

## Checks

1. Check `publications` for the attempt, status, and last error.
2. Check the platform API status and the token expiry.
3. Check whether the request actually succeeded but the response was lost.
4. Check the idempotency key and whether a duplicate was created.

## Actions

- If the token expired, refresh it through OAuth or ask the user to reconnect.
- If the post succeeded but the response was lost, mark it succeeded without retrying.
- If a duplicate was created, delete the duplicate manually and record the incident.
- Retry with the same idempotency key when safe.

## Rollback / notes

- Do not retry blindly; always check the platform first.
- Record the platform response body for debugging.
- Add a contract test for the failing platform.
