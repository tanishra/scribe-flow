# Week 5 — Sessions, credential vault, and audit log

## What changed

### Server-side sessions

- Added a `sessions` table with a hashed refresh token, user agent, IP, expiry,
  revocation time, and last-used time.
- Access tokens now expire after **15 minutes** and carry a session ID (`sid`).
- Refresh tokens are opaque random values, stored as HMAC-SHA256 hashes, and
  rotate on every refresh.
- Tokens are delivered as `httpOnly`, `SameSite=Lax` cookies. The access cookie
  is scoped to `/`; the refresh cookie is scoped to `/api/v1/auth`.
- `Secure` is automatic in staging/production and can be forced with
  `COOKIE_SECURE`.
- Added:
  - `POST /api/v1/auth/refresh`
  - `POST /api/v1/auth/logout`
  - `GET /api/v1/auth/sessions`
  - `DELETE /api/v1/auth/sessions/{id}`
- Logout, individual revocation, and admin deactivation revoke sessions
  server-side.
- Legacy bearer tokens without a `sid` are still accepted until they expire, so
  API clients have a dual-read window. New tokens are always short-lived.

### Credential vault

- Added `integration_credentials` with provider, encrypted secret, key version,
  masked hint, scopes, provider config, refresh token, expiry, last-used time,
  and status.
- Credentials are encrypted with a versioned Fernet key ring. Ciphertexts are
  prefixed (`v1:<token>`) and the key version is stored in the row.
- The previous key can be supplied through `ENCRYPTION_KEY_PREVIOUS` for
  rotation.
- Decryption fails closed: there is no plaintext fallback. Unknown key versions
  and invalid tokens raise safe errors.
- `CredentialService` provides `set`, `update_config`, `delete`, `resolve`,
  and `status`.
- Dev.to, Hashnode, Medium, and LinkedIn publishing read secrets from the vault.
- Non-secret configuration (Hashnode publication ID, LinkedIn URN) is stored in
  `config_json`; secrets never leave the backend.
- Migration `0006_sessions_vault` moves legacy user-row credentials into the
  vault and drops the old columns from `user`.

### Audit log

- Added an append-only `audit_log` table.
- Audited actions include:
  - admin credit changes
  - user deactivation/activation
  - admin blog status changes
  - credential create/update/delete/access
  - session creation, refresh, revocation, and denied refresh
  - payment credit grants and processed webhooks
- `GET /api/v1/admin/audit` returns the newest entries for admins.

### Frontend

- Removed the long-lived token from `localStorage` and all `Authorization`
  defaults.
- Axios now sends cookies with `withCredentials`.
- A response interceptor refreshes once on a 401 and retries the request.
- Login, Google login, and OTP verification rely on server-set cookies.
- Added an **Active Sessions** card to the profile page with device, IP,
  last-used time, current-session marker, and revoke buttons.

## Verification

- 113 tests pass on Python 3.11 and 3.13.
- `ruff` clean.
- `npm run build` clean.
- Alembic upgrade/check clean on SQLite and Postgres.
- The legacy credential migration was tested with encrypted user rows on SQLite:
  values moved to the vault, provider config was preserved, and all six old
  user columns were dropped.
- Tests cover access-token expiry, refresh rotation, old-token replay, logout,
  deactivation, session listing/revocation, cross-user revocation, cookie flags,
  encryption round-trip, unknown key versions, missing keys, plaintext rejection,
  credential deletion, publish refusal without credentials, and audit rows.

## Deployment notes

1. Back up the database before running `alembic upgrade head`.
2. Keep the **same** `ENCRYPTION_KEY` that encrypted the legacy user columns.
   Migration `0006` aborts rather than guessing if a value cannot be decrypted.
3. After migration, confirm `integration_credentials` contains the expected
   providers and that the six credential columns are gone from `user`.
4. Keep `COOKIE_SECURE=true` in staging/production. The browser leg is HTTPS
   even when a reverse proxy forwards plain HTTP to the app; disable it only for
   a local HTTP deployment.
5. Keep the frontend and API on the same site (the Vercel `/api` rewrite does
   this). If the API is on a different registrable domain, use a
   backend-for-frontend or `SameSite=None; Secure` and add CSRF defense.
6. `ALLOWED_ORIGINS` must list the exact frontend origin and CORS credentials
   must remain enabled.
7. Users with only an old `localStorage` token will sign in once; the new
   frontend never reads or writes that token.
8. To rotate the encryption key:
   - set the old key as `ENCRYPTION_KEY_PREVIOUS` with its version
   - set the new key as `ENCRYPTION_KEY` and bump `ENCRYPTION_KEY_VERSION`
   - re-save or re-encrypt credentials, then remove the previous key
9. Keep the previous release image available. Downgrading `0006` recreates the
   old columns but cannot restore their encrypted values, so restore from backup
   if a rollback is required.

## Deferred

- Suspicious-login detection (new country/device) is a SHOULD and remains
  deferred.
- Dedicated cloud KMS envelope encryption can replace the secrets-manager
  supplied key ring in Week 16.
- Expired-session and audit-log retention jobs belong with the Week 7 retention
  work.
