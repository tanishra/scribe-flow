"""CreatePaymentOrder use case."""

from __future__ import annotations

from sqlmodel import Session

from ...schemas.db_models import User
from ...services import payment_service
from ...settings import get_settings
from ..dto import PaymentOrderView


class CreatePaymentOrder:
    def __init__(self, session: Session, user: User) -> None:
        self.session = session
        self.user = user
        self.settings = get_settings()

    def execute(self, plan_id: str) -> PaymentOrderView:
        plan = payment_service.get_plan(plan_id)
        order = payment_service.create_payment_order(
            self.session,
            self.user,
            plan.id,
        )
        return PaymentOrderView(
            order_id=order.provider_order_id,
            amount=order.amount,
            currency=order.currency,
            key=self.settings.razorpay_key_id,
            plan=order.plan,
            credits=order.credits,
            name=plan.name,
        )
