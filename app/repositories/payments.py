"""Payment and transaction read repository."""

from __future__ import annotations

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import PaymentEvent, PaymentOrder, Transaction, User
from .base import Repository


class PaymentRepository(Repository):
    def list_transactions_with_users(
        self,
    ) -> list[tuple[Transaction, str | None, str | None]]:
        rows = self.session.exec(
            select(Transaction, User.full_name, User.email)
            .join(User, Transaction.user_id == User.id)
            .order_by(Transaction.created_at.desc())
        ).all()
        return [(txn, name, email) for txn, name, email in rows]

    def get_transaction_by_payment_id(
        self,
        payment_id: str,
    ) -> Transaction | None:
        return self.session.exec(
            select(Transaction).where(
                Transaction.razorpay_payment_id == payment_id
            )
        ).first()

    def get_transaction_by_order_id(
        self,
        order_id: str,
    ) -> Transaction | None:
        return self.session.exec(
            select(Transaction).where(
                Transaction.razorpay_order_id == order_id
            )
        ).first()

    def get_order_by_payment_id(
        self,
        payment_id: str,
    ) -> PaymentOrder | None:
        return self.session.exec(
            select(PaymentOrder).where(
                PaymentOrder.provider_payment_id == payment_id
            )
        ).first()

    def get_event(self, event_id: str) -> PaymentEvent | None:
        return self.session.exec(
            select(PaymentEvent).where(
                PaymentEvent.provider_event_id == event_id
            )
        ).first()

    def add(self, entity) -> None:
        self.session.add(entity)

    def list_paid_orders(self) -> list[PaymentOrder]:
        return list(
            self.session.exec(
                select(PaymentOrder).where(PaymentOrder.status == "paid")
            ).all()
        )

    def list_transactions(self) -> list[Transaction]:
        return list(self.session.exec(select(Transaction)).all())

    def total_revenue_paise(self) -> int:
        return int(
            self.session.exec(select(func.sum(Transaction.amount))).one() or 0
        )

    def get_order_by_provider_id(
        self,
        provider_order_id: str,
    ) -> PaymentOrder | None:
        return self.session.exec(
            select(PaymentOrder).where(
                PaymentOrder.provider_order_id == provider_order_id
            )
        ).first()
