import pytest

from app.domain.credits import CreditAccount, CreditPolicyError


class FakeCreditRepository:
    """Repository-shaped adapter around the pure credit policy."""

    def __init__(self, balance: int):
        self.account = CreditAccount(balance=balance)

    def hold(self, job_id: str, amount: int = 1) -> int:
        return self.account.hold(job_id, amount)

    def capture(self, job_id: str) -> int:
        return self.account.capture(job_id)

    def release(self, job_id: str) -> int:
        return self.account.release(job_id)

    def balance(self) -> int:
        return self.account.balance


def test_hold_capture_release_with_a_fake_repository() -> None:
    repo = FakeCreditRepository(balance=3)

    assert repo.hold("job-1") == 2
    assert repo.hold("job-1") == 2
    assert repo.capture("job-1") == 2
    assert repo.capture("job-1") == 2
    assert repo.balance() == 2

    assert repo.hold("job-2") == 1
    assert repo.release("job-2") == 2
    assert repo.release("job-2") == 2


def test_insufficient_credits_do_not_create_a_hold() -> None:
    repo = FakeCreditRepository(balance=1)
    repo.hold("job-1")

    with pytest.raises(CreditPolicyError):
        repo.hold("job-2")
    assert repo.balance() == 0
    assert "job-2" not in repo.account.holds


def test_released_hold_cannot_be_reused() -> None:
    repo = FakeCreditRepository(balance=3)
    repo.hold("job-1")
    repo.release("job-1")

    with pytest.raises(CreditPolicyError):
        repo.hold("job-1")
