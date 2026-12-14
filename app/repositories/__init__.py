"""Repository layer: one module per aggregate."""

from .assets import AssetRepository
from .audit import AuditRepository
from .blogs import BlogRepository
from .credentials import CredentialRepository
from .credits import CreditRepository
from .feedback import FeedbackRepository
from .jobs import JobRepository
from .otp import OtpRepository
from .payments import PaymentRepository
from .publications import PublicationRepository
from .sessions import SessionRepository
from .unit_of_work import UnitOfWork
from .users import UserRepository

__all__ = [
    "AssetRepository",
    "AuditRepository",
    "BlogRepository",
    "CredentialRepository",
    "CreditRepository",
    "FeedbackRepository",
    "JobRepository",
    "OtpRepository",
    "PaymentRepository",
    "PublicationRepository",
    "SessionRepository",
    "UnitOfWork",
    "UserRepository",
]
