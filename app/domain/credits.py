"""Pure credit-hold policy used by domain tests and future use cases."""

from __future__ import annotations

from dataclasses import dataclass, field


class CreditPolicyError(Exception):
    pass


@dataclass
class CreditAccount:
    balance: int
    holds: dict[str, int] = field(default_factory=dict)
    captured: dict[str, int] = field(default_factory=dict)

    def hold(self, job_id: str, amount: int = 1) -> int:
        if amount <= 0:
            raise CreditPolicyError("Hold amount must be positive.")
        if job_id in self.holds:
            if self.holds[job_id] <= 0:
                raise CreditPolicyError("This hold was already released.")
            return self.balance
        if self.balance < amount:
            raise CreditPolicyError("Insufficient credits.")
        self.balance -= amount
        self.holds[job_id] = amount
        return self.balance

    def capture(self, job_id: str) -> int:
        amount = self.holds.get(job_id)
        if amount is None:
            raise CreditPolicyError("No hold exists for this job.")
        if amount <= 0:
            return self.balance
        self.holds[job_id] = 0
        self.captured[job_id] = amount
        return self.balance

    def release(self, job_id: str) -> int:
        amount = self.holds.get(job_id)
        if amount is None:
            raise CreditPolicyError("No hold exists for this job.")
        if amount <= 0:
            return self.balance
        self.holds[job_id] = 0
        self.balance += amount
        return self.balance
