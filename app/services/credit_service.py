"""Immutable credit ledger and one-credit job holds.

The `user.credits_left` column is a cached read model kept in sync with the
ledger in the same transaction. All mutations go through this service.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Optional
from uuid import uuid4

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ..repositories.credits import CreditRepository
from ..schemas.db_models import CreditHold, CreditLedger, User


class CreditError(Exception):
    """Base class for safe credit errors."""


class InsufficientCredits(CreditError):
    pass


class CreditConflict(CreditError):
    pass


@dataclass
class CreditGrant:
    entry: CreditLedger
    already_processed: bool


class CreditService:
    def _repo(self, session: Session) -> CreditRepository:
        return CreditRepository(session)

    def _lock_user(self, session: Session, user_id: int) -> User:
        user = self._repo(session).lock_user(user_id)
        if not user:
            raise CreditError("User not found.")
        return user

    def ensure_account(
        self,
        session: Session,
        user_id: int,
        *,
        commit: bool = False,
    ) -> User:
        """Create the opening-balance entry for a user that has no ledger yet."""
        user = self._lock_user(session, user_id)
        if self._repo(session).has_ledger(user_id):
            return user

        session.add(
            CreditLedger(
                user_id=user_id,
                delta=user.credits_left,
                reason="opening_balance",
                ref_type="system",
                ref_id="opening",
                idempotency_key=f"opening:{user_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(user)
        return user

    def balance(self, session: Session, user_id: int) -> int:
        self.ensure_account(session, user_id, commit=True)
        return self._repo(session).sum_delta(user_id)

    def hold(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        amount: int = 1,
        commit: bool = True,
    ) -> CreditHold:
        if amount <= 0:
            raise CreditError("Hold amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = self._repo(session).get_hold(job_id)
        if existing:
            if existing.status == "released":
                raise CreditConflict("This job's credit hold was already released.")
            return existing

        if user.credits_left < amount:
            raise InsufficientCredits("Free tier limit reached. Please upgrade.")

        now = datetime.utcnow()
        hold = CreditHold(
            user_id=user_id,
            job_id=job_id,
            amount=amount,
            status="held",
            created_at=now,
            updated_at=now,
        )
        self._repo(session).add_hold(hold)
        self._repo(session).add(
            CreditLedger(
                user_id=user_id,
                delta=-amount,
                reason="hold",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"hold:{job_id}",
            )
        )
        user.credits_left -= amount
        session.add(user)

        if commit:
            try:
                session.commit()
                session.refresh(hold)
            except IntegrityError as exc:
                session.rollback()
                existing = self._repo(session).get_hold(job_id)
                if existing:
                    return existing
                raise CreditConflict("Could not reserve a credit for this job.") from exc
        return hold

    def capture(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        commit: bool = True,
    ) -> CreditHold | None:
        self.ensure_account(session, user_id, commit=False)
        hold = self._repo(session).get_hold(job_id)
        if not hold or hold.status != "held":
            return hold

        now = datetime.utcnow()
        hold.status = "captured"
        hold.captured_at = now
        hold.updated_at = now
        self._repo(session).add_hold(hold)
        self._repo(session).add(
            CreditLedger(
                user_id=user_id,
                delta=0,
                reason="capture",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"capture:{job_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(hold)
        return hold

    def release(
        self,
        session: Session,
        user_id: int,
        job_id: str,
        *,
        commit: bool = True,
    ) -> CreditHold | None:
        user = self.ensure_account(session, user_id, commit=False)
        hold = self._repo(session).get_hold(job_id)
        if not hold or hold.status != "held":
            return hold

        now = datetime.utcnow()
        hold.status = "released"
        hold.released_at = now
        hold.updated_at = now
        user.credits_left += hold.amount
        self._repo(session).add_hold(hold)
        session.add(user)
        self._repo(session).add(
            CreditLedger(
                user_id=user_id,
                delta=hold.amount,
                reason="release",
                ref_type="job",
                ref_id=job_id,
                idempotency_key=f"release:{job_id}",
            )
        )
        if commit:
            session.commit()
            session.refresh(hold)
        return hold

    def grant(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        reason: str,
        ref_type: Optional[str] = None,
        ref_id: Optional[str] = None,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Grant amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = self._repo(session).get_by_idempotency(idempotency_key)
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This grant belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            idempotency_key=idempotency_key,
        )
        user.credits_left += amount
        session.add(user)
        session.add(entry)

        if commit:
            try:
                session.commit()
                session.refresh(entry)
            except IntegrityError as exc:
                session.rollback()
                existing = self._repo(session).get_by_idempotency(
                    idempotency_key
                )
                if existing:
                    return CreditGrant(entry=existing, already_processed=True)
                raise CreditConflict("This credit grant was already processed.") from exc
        return CreditGrant(entry=entry, already_processed=False)

    def refund(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        reason: str = "refund",
        ref_type: Optional[str] = None,
        ref_id: Optional[str] = None,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Refund amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = self._repo(session).get_by_idempotency(idempotency_key)
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This refund belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=-amount,
            reason=reason,
            ref_type=ref_type,
            ref_id=ref_id,
            idempotency_key=idempotency_key,
        )
        user.credits_left -= amount
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return CreditGrant(entry=entry, already_processed=False)

    def adjust(
        self,
        session: Session,
        user_id: int,
        target_balance: int,
        *,
        actor_id: int,
        reason: str = "admin adjustment",
        idempotency_key: Optional[str] = None,
        commit: bool = True,
    ) -> CreditLedger | None:
        if target_balance < 0:
            raise CreditError("Balance cannot be negative.")

        user = self.ensure_account(session, user_id, commit=False)
        delta = target_balance - user.credits_left
        if delta == 0:
            return None

        entry = CreditLedger(
            user_id=user_id,
            delta=delta,
            reason="adjustment",
            ref_type="admin",
            ref_id=str(actor_id),
            idempotency_key=idempotency_key or f"adjust:{uuid4().hex}",
        )
        user.credits_left = target_balance
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return entry

    def expire(
        self,
        session: Session,
        user_id: int,
        amount: int,
        *,
        idempotency_key: str,
        commit: bool = True,
    ) -> CreditGrant:
        if amount <= 0:
            raise CreditError("Expiry amount must be positive.")

        user = self.ensure_account(session, user_id, commit=False)
        existing = self._repo(session).get_by_idempotency(idempotency_key)
        if existing:
            if existing.user_id != user_id:
                raise CreditConflict("This expiry belongs to another user.")
            return CreditGrant(entry=existing, already_processed=True)

        entry = CreditLedger(
            user_id=user_id,
            delta=-amount,
            reason="expiry",
            ref_type="system",
            ref_id="expiry",
            idempotency_key=idempotency_key,
        )
        user.credits_left -= amount
        session.add(user)
        session.add(entry)

        if commit:
            session.commit()
            session.refresh(entry)
        return CreditGrant(entry=entry, already_processed=False)


credit_service = CreditService()


def reconcile_credits(session: Session) -> list[dict]:
    """Compare cached balances, ledger grants, transactions, jobs, and holds."""
    mismatches: list[dict] = []

    repo = CreditRepository(session)
    for user in repo.list_users():
        ledger_balance = repo.sum_delta(user.id or 0)
        if ledger_balance != user.credits_left:
            mismatches.append(
                {
                    "type": "user_balance_mismatch",
                    "user_id": user.id,
                    "cached": user.credits_left,
                    "ledger": ledger_balance,
                }
            )

    for transaction in repo.list_transactions():
        opening = repo.get_user_entry(
            transaction.user_id,
            f"opening:{transaction.user_id}",
        )
        if opening and transaction.created_at < opening.created_at:
            # Historical transaction already represented in opening balance.
            continue

        grant = repo.get_by_idempotency(
            f"payment:{transaction.razorpay_payment_id}"
        )
        if not grant:
            mismatches.append(
                {
                    "type": "transaction_without_ledger_grant",
                    "payment_id": transaction.razorpay_payment_id,
                }
            )
        elif grant.delta != transaction.credits_added:
            mismatches.append(
                {
                    "type": "transaction_credit_mismatch",
                    "payment_id": transaction.razorpay_payment_id,
                    "transaction": transaction.credits_added,
                    "ledger": grant.delta,
                }
            )

    job_ids = set()
    expected_hold_status = {
        "queued": "held",
        "running": "held",
        "succeeded": "captured",
        "failed": "released",
        "timed_out": "released",
        "cancelled": "released",
        "dead_letter": "released",
    }
    for job in repo.list_jobs():
        job_ids.add(job.job_id)
        hold = repo.get_hold(job.job_id)
        expected = expected_hold_status.get(job.status)
        if expected and (not hold or hold.status != expected):
            mismatches.append(
                {
                    "type": "job_hold_mismatch",
                    "job_id": job.job_id,
                    "job_status": job.status,
                    "expected": expected,
                    "actual": hold.status if hold else None,
                }
            )

    for blog in repo.list_blogs():
        if blog.job_id in job_ids:
            continue
        hold = repo.get_hold(blog.job_id)
        if not hold:
            # Content-only legacy rows may predate credit holds. Jobs created
            # through the service are checked above and must have a hold.
            continue
        expected = {
            "queued": "held",
            "processing": "held",
            "completed": "captured",
            "failed": "released",
            "abandoned": "released",
        }.get(blog.status)
        if expected and hold.status != expected:
            mismatches.append(
                {
                    "type": "blog_hold_mismatch",
                    "job_id": blog.job_id,
                    "blog_status": blog.status,
                    "expected": expected,
                    "actual": hold.status,
                }
            )

    return mismatches
