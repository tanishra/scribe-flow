"""Payment gateway port."""

from __future__ import annotations

from typing import Any, Protocol


class PaymentGateway(Protocol):
    def create_order(
        self,
        *,
        amount: int,
        currency: str,
        receipt: str,
        notes: dict[str, str],
    ) -> dict[str, Any]: ...

    def fetch_order(self, order_id: str) -> dict[str, Any]: ...

    def fetch_payment(self, payment_id: str) -> dict[str, Any]: ...

    def verify_payment_signature(self, params: dict[str, str]) -> None: ...

    def verify_webhook_signature(self, body: str, signature: str) -> None: ...
