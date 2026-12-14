# ADR 0008 — Billing bounded context

- **Status:** Accepted
- **Date:** 2026-12-14
- **Week:** 11

## Decision

Billing owns server-side plan selection, payment-order creation, signature
verification, credit grants, and refunds. Routers call
`CreatePaymentOrder`/`VerifyPayment`; the Razorpay gateway is a port adapter
provided by the composition root.

## Consequences

- The browser never chooses an amount, plan, or credit count.
- Payment verification and credit grants remain idempotent.
- Tests use the fake gateway without network access.
