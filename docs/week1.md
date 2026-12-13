# Week 1 — Auth hardening

## What changed

- Removed the `mock` login branch entirely.
- Google ID tokens are verified with the configured `GOOGLE_CLIENT_ID` audience, the Google issuer, and `email_verified`.
- Existing OTP users are linked to a Google identity only when the email matches; conflicting Google IDs are rejected.
- `user.email` and `user.google_id` are unique; the `0002_auth_unique` migration adds the constraints.
- Added `scripts/dedupe_users.py` to report or merge existing duplicates before the migration.
- `UserOut` and `AdminUserOut` no longer expose integration tokens, `password_hash`, or other secrets.
- Added `GET /auth/integrations` with `connected`, `masked_hint`, and `last_updated`.
- Integration credentials are write-only on `PATCH /auth/profile`.
- The frontend profile and publishing screens now read integration status instead of raw keys.
- Added `SECURITY.md`.

## Verification

- `ruff check app tests scripts` — clean.
- `mypy app/settings.py app/middleware.py app/health.py` — clean.
- `pytest` — 24 passing tests on Python 3.11 and 3.13.
- `alembic upgrade head` + `alembic check` — clean on SQLite.
- `npm run build` in `frontend-react/` — clean.
- Dedupe script tested against a database with duplicate emails and then migrated successfully.

## Notes

- The new response shape is frontend-breaking. Deploy the backend and frontend together.
- The token columns remain in the database until the Week 5 credential vault migration; they are no longer serialized.
- CI validation is pending the first push/PR for this branch.

## Next

Week 2: make payments server-authoritative, replay-proof, and webhook-driven.
