import pytest

from app.repositories.unit_of_work import UnitOfWork


class FakeSession:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1


def test_unit_of_work_binds_repositories_and_commits() -> None:
    session = FakeSession()
    uow = UnitOfWork.from_session(session)  # type: ignore[arg-type]

    assert uow.blogs.session is session
    assert uow.credits.session is session
    uow.commit()
    assert session.commits == 1


def test_unit_of_work_rolls_back_on_error() -> None:
    session = FakeSession()
    with pytest.raises(RuntimeError):
        with UnitOfWork.from_session(session):  # type: ignore[arg-type]
            raise RuntimeError("boom")

    assert session.rollbacks == 1
