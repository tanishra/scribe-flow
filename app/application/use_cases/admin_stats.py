"""AdminStats use case."""

from __future__ import annotations

from sqlmodel import Session

from ...repositories.blogs import BlogRepository
from ...repositories.feedback import FeedbackRepository
from ...repositories.payments import PaymentRepository
from ...repositories.publications import PublicationRepository
from ...repositories.users import UserRepository
from ..dto import AdminStats


class GetAdminStats:
    def __init__(self, session: Session) -> None:
        self.session = session

    def execute(self) -> AdminStats:
        published = PublicationRepository(self.session).published_counts()
        return AdminStats(
            total_users=UserRepository(self.session).count(),
            total_blogs=BlogRepository(self.session).count(),
            total_feedback=FeedbackRepository(self.session).count(),
            devto_published=published["devto"],
            hashnode_published=published["hashnode"],
            medium_published=published["medium"],
            linkedin_published=published["linkedin"],
            total_revenue=(
                PaymentRepository(self.session).total_revenue_paise() / 100
            ),
        )
