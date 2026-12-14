"""Unit of work that owns a session and exposes repositories."""

from __future__ import annotations

from types import TracebackType
from typing import Callable, Generator, Optional, Type

from sqlmodel import Session

from ..database import get_session
from .assets import AssetRepository
from .audit import AuditRepository
from .blogs import BlogRepository
from .credentials import CredentialRepository
from .credits import CreditRepository
from .evals import EvalRepository
from .feedback import FeedbackRepository
from .jobs import JobRepository
from .otp import OtpRepository
from .payments import PaymentRepository
from .publications import PublicationRepository
from .sessions import SessionRepository
from .usage import UsageRepository
from .users import UserRepository


class UnitOfWork:
    def __init__(
        self,
        session_factory: Callable[[], Generator[Session, None, None]] = get_session,
    ) -> None:
        self._session_factory = session_factory
        self._session_cm: Optional[Generator[Session, None, None]] = None
        self._owns_session = True
        self.session: Optional[Session] = None

    @classmethod
    def from_session(cls, session: Session) -> "UnitOfWork":
        uow = cls()
        uow._owns_session = False
        uow.session = session
        uow._bind(session)
        return uow

    def _bind(self, session: Session) -> None:
        self.users = UserRepository(session)
        self.blogs = BlogRepository(session)
        self.jobs = JobRepository(session)
        self.credits = CreditRepository(session)
        self.assets = AssetRepository(session)
        self.publications = PublicationRepository(session)
        self.payments = PaymentRepository(session)
        self.feedback = FeedbackRepository(session)
        self.usage = UsageRepository(session)
        self.evals = EvalRepository(session)
        self.sessions = SessionRepository(session)
        self.audit = AuditRepository(session)
        self.credentials = CredentialRepository(session)
        self.otp = OtpRepository(session)

    def __enter__(self) -> "UnitOfWork":
        if self.session is None:
            self._session_cm = self._session_factory()
            session = next(self._session_cm)
            self.session = session
            self._bind(session)
        return self

    def commit(self) -> None:
        if not self.session:
            raise RuntimeError("UnitOfWork is not active.")
        self.session.commit()

    def rollback(self) -> None:
        if not self.session:
            raise RuntimeError("UnitOfWork is not active.")
        self.session.rollback()

    def __exit__(
        self,
        exc_type: Type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if exc_type is not None and self.session is not None:
            self.session.rollback()
        if self._owns_session and self._session_cm is not None:
            self._session_cm.close()
        self.session = None
