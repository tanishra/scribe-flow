"""Credit ledger and hold repository."""

from __future__ import annotations

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import (
    Blog,
    CreditHold,
    CreditLedger,
    Job,
    Transaction,
    User,
)
from .base import Repository


class CreditRepository(Repository):
    def lock_user(self, user_id: int) -> User | None:
        return self.session.exec(
            select(User).where(User.id == user_id).with_for_update()
        ).first()

    def has_ledger(self, user_id: int) -> bool:
        return (
            self.session.exec(
                select(CreditLedger.id)
                .where(CreditLedger.user_id == user_id)
                .limit(1)
            ).first()
            is not None
        )

    def add(self, entry: CreditLedger) -> CreditLedger:
        self.session.add(entry)
        return entry

    def add_hold(self, hold: CreditHold) -> CreditHold:
        self.session.add(hold)
        return hold

    def sum_delta(self, user_id: int) -> int:
        total = self.session.exec(
            select(func.sum(CreditLedger.delta)).where(
                CreditLedger.user_id == user_id
            )
        ).one()
        return int(total or 0)

    def get_hold(self, job_id: str) -> CreditHold | None:
        return self.session.exec(
            select(CreditHold).where(CreditHold.job_id == job_id)
        ).first()

    def get_by_idempotency(self, key: str) -> CreditLedger | None:
        return self.session.exec(
            select(CreditLedger).where(
                CreditLedger.idempotency_key == key
            )
        ).first()

    def get_user_entry(self, user_id: int, key: str) -> CreditLedger | None:
        return self.session.exec(
            select(CreditLedger).where(
                CreditLedger.user_id == user_id,
                CreditLedger.idempotency_key == key,
            )
        ).first()

    def list_users(self) -> list[User]:
        return list(self.session.exec(select(User)).all())

    def list_transactions(self) -> list[Transaction]:
        return list(self.session.exec(select(Transaction)).all())

    def list_jobs(self) -> list[Job]:
        return list(self.session.exec(select(Job)).all())

    def list_blogs(self) -> list[Blog]:
        return list(self.session.exec(select(Blog)).all())
