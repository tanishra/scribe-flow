# Week 4 — OTP, rate limits, uploads, and the container path

## What changed

- OTPs are generated with `secrets` and stored as HMAC-SHA256 hashes, never plaintext.
- OTP identifiers are normalized to lowercase, so a code requested with `User@Example.com` works when verified with any casing.
- OTPs expire after 5 minutes, allow at most 5 wrong attempts, and cap sends at 3 per 15 minutes per email.
- OTP codes are no longer written to logs.
- Email sending runs in a worker thread with a timeout, so a slow SMTP server cannot block the event loop.
- Added a shared rate limiter keyed by user ID when authenticated, otherwise by the trusted peer address.
- Rate limits are applied to auth, payment, publish, support, and generate endpoints.
- Optional Redis-backed rate-limit storage via `REDIS_URL`; memory storage is used when Redis is absent.
- Added a global request-size limit (`MAX_REQUEST_BYTES`, default 10 MB).
- Profile images are limited to 5 MB, restricted to JPEG/PNG/WebP, and re-encoded to WebP at 1024px with EXIF stripped.
- Support email is configurable via `SUPPORT_EMAIL`; the hardcoded personal address is gone.
- Docker now runs as a non-root user, has a healthcheck, trusts only the local proxy for forwarded IPs, and builds in CI.
- Added Pillow and Redis to the runtime dependencies.
- Added a frontend CI job that installs from the lockfile, audits production dependencies, and builds the app.
- `npm audit fix` reduced frontend advisories from 21 to 8; the remaining high advisory is in a build-time dependency that requires a breaking change.

## Verification

- `pytest` — 87 passing tests on Python 3.11 and 3.13.
- `ruff` — clean.
- `npm run build` — clean.
- `npm audit --omit=dev --audit-level=high` — clean.
- Alembic upgrade/check — clean on SQLite and Postgres.
- `docker build -t authograph:ci .` — clean.
- Container starts, `/healthz` returns `{"status":"ok"}`.
- Tests cover OTP hashing, send limits, attempt lockout, rate-limit keys, request-size limits, image re-encoding, SVG rejection, oversize rejection, and support rate limiting.

## Deployment notes

- Set `SUPPORT_EMAIL` if you want feedback emails delivered.
- Set `REDIS_URL` when Redis is available; otherwise rate limits are per process.
- Keep `FORWARDED_ALLOW_IPS=127.0.0.1` so Uvicorn trusts only the local Nginx proxy.
- SMTP credentials are required for email OTP login. Without them, OTP requests return 503.
- The container runs as `appuser`; `outputs/` is created and owned by that user.

## Next

Week 5: short-lived sessions, refresh/revocation, the credential vault, and audit logs.
