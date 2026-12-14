"""VerifyPayment use case."""

from __future__ import annotations

from sqlmodel import Session

from ...schemas.db_models import User
from ...services import audit_service, payment_service
from ..dto import VerificationResult


class VerifyPayment:
    def __init__(self, session: Session, user: User) -> None:
        self.session = session
        self.user = user

    def execute(
        self,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> VerificationResult:
        result = payment_service.verify_checkout_payment(
            self.session,
            self.user,
            order_id,
            payment_id,
            signature,
        )
        if not result.already_processed:
            audit_service.record(
                self.session,
                actor_id=self.user.id,
                action="payment.credits_granted",
                target_type="payment_order",
                target_id=order_id,
                metadata={
                    "payment_id": payment_id,
                    "credits": result.transaction.credits_added,
                },
            )
            self.session.commit()
        return VerificationResult(
            order_id=order_id,
            payment_id=payment_id,
            already_processed=result.already_processed,
            credits=result.transaction.credits_added,
        )
