# Week 2 — Server-authoritative payments

## What changed

- Added a server-side plan catalog (`basic` = ₹999 / 20 credits, `pro` = ₹1999 / 50 credits).
- Added `payment_orders` and `payment_events` tables.
- `POST /payment/create-order` now stores the plan, amount, currency, and credits on the server.
- `POST /payment/verify` ignores any client-supplied plan and verifies:
  - the Razorpay signature,
  - the order owner,
  - the order amount and currency,
  - the payment order ID, amount, currency, and captured status,
  - the order notes (`user_id`, `plan`).
- Credits are granted exactly once keyed by `razorpay_payment_id`; a unique index makes replay impossible.
- Added `POST /payment/webhook` with signature verification and event-ID idempotency.
- `payment.captured` is authoritative; `payment.failed` marks the order failed; `refund.processed` is recorded for manual follow-up.
- Added `GET /payment/plans` and `GET /payment/orders/{order_id}`.
- Removed the frontend mock-payment branch; it always uses Razorpay Checkout.
- Added `scripts/reconcile_payments.py` and `make reconcile`.
- Added the `0003_payments` migration.

## Verification

- `pytest` — 48 passing tests.
- `ruff` — clean.
- `npm run build` — clean.
- Alembic upgrade/check — clean on SQLite and Postgres.
- Tests cover plan tampering, amount mismatch, wrong user, bad signature, replay, webhook-only payment, webhook replay, failed payment, and reconciliation mismatch.

## Deployment notes

Before going live, set:

```env
RAZORPAY_KEY_ID=...
RAZORPAY_KEY_SECRET=...
RAZORPAY_WEBHOOK_SECRET=...
PUBLIC_APP_URL=https://your-frontend
PUBLIC_API_URL=https://your-api
```

In the Razorpay dashboard:

1. Use **test mode** keys first.
2. Add a webhook pointing to `https://your-api/api/v1/payment/webhook`.
3. Subscribe to `payment.captured`, `payment.failed`, and `refund.processed`.
4. Copy the webhook secret into `RAZORPAY_WEBHOOK_SECRET`.
5. Run a test payment and verify credits, the transaction row, and `make reconcile`.

## Notes

- The browser callback is only a UX shortcut. The webhook is the authoritative event.
- Refund reversal is recorded but not automatically applied; handle refunds manually until the credit ledger lands in Week 8.
- The plan catalog is in code for now; move it to the database if pricing needs an admin UI.
