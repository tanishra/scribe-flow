# Runbook — Payment or credit mismatch

## Symptoms

- A captured payment has no credit grant.
- A credit grant has no matching payment.
- The daily reconciliation reports a non-zero mismatch.

## Checks

1. Compare `payment_orders`, `transactions`, `credit_ledger`, and the Razorpay dashboard.
2. Check the webhook event log for the payment ID.
3. Check whether the user was charged but the callback never arrived.
4. Check for duplicate grants keyed by the same payment ID.

## Actions

- If the payment is captured and the grant is missing, grant credits once with an idempotency key.
- If credits were granted twice, reverse the duplicate through the ledger with an audit reason.
- If the order and payment do not match, escalate to Razorpay support.
- Notify the user with a clear explanation.

## Rollback / notes

- Never edit `credits_left` directly; write a ledger entry.
- Record the actor, reason, payment ID, and timestamp in the audit log.
- Run reconciliation again after the fix.
