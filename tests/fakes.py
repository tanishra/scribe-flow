from uuid import uuid4

from app.services.payment_service import PaymentSignatureError


class FakeGateway:
    """In-memory Razorpay stand-in used by payment tests."""

    def __init__(self) -> None:
        self.orders: dict[str, dict] = {}
        self.payments: dict[str, dict] = {}
        self.signature_valid = True
        self.webhook_valid = True
        self.created: list[dict] = []

    def create_order(self, *, amount, currency, receipt, notes):
        order_id = f"order_{uuid4().hex}"
        order = {
            "id": order_id,
            "amount": amount,
            "currency": currency,
            "receipt": receipt,
            "notes": notes,
            "status": "created",
        }
        self.orders[order_id] = order
        self.created.append(order)
        return order

    def fetch_order(self, order_id):
        return self.orders[order_id]

    def fetch_payment(self, payment_id):
        return self.payments[payment_id]

    def verify_payment_signature(self, params):
        if not self.signature_valid:
            raise PaymentSignatureError("bad signature")

    def verify_webhook_signature(self, body, signature):
        if not self.webhook_valid:
            raise PaymentSignatureError("bad webhook signature")

    def mark_captured(
        self,
        order_id,
        payment_id=None,
        *,
        amount=None,
        currency=None,
        status="captured",
    ):
        order = self.orders[order_id]
        payment_id = payment_id or f"pay_{uuid4().hex}"
        self.payments[payment_id] = {
            "id": payment_id,
            "order_id": order_id,
            "amount": order["amount"] if amount is None else amount,
            "currency": order["currency"] if currency is None else currency,
            "status": status,
        }
        if status == "captured":
            order["status"] = "paid"
        return payment_id
