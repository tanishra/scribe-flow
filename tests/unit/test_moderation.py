import pytest

from app.application.errors import ApplicationError
from app.application.use_cases.publish_post import PublishPost
from app.database import get_session
from app.ports.moderation import ModerationResult
from app.ports.publishers import PublisherRegistry
from app.schemas.db_models import Blog
from app.services.credential_service import ResolvedCredential
from app.services.moderation_service import (
    ModerationService,
    detect_pii,
    redact_pii,
)
from tests.fakes import FakePublisher


class FlaggedModeration:
    async def check(self, text: str) -> ModerationResult:
        return ModerationResult(
            flagged=True,
            categories={"violence": 0.9},
            provider="fake",
        )


def test_pii_detection_and_redaction() -> None:
    text = "Contact user@example.com or +1 415 555 0100, SSN 123-45-6789."
    findings = detect_pii(text)
    assert {"email", "phone", "ssn"} <= set(findings)
    redacted = redact_pii(text)
    assert "user@example.com" not in redacted
    assert "[" in redacted


@pytest.mark.asyncio
async def test_moderation_service_combines_provider_and_pii() -> None:
    report = await ModerationService(FlaggedModeration()).scan(
        "Reach me at user@example.com."
    )
    assert report.flagged is True
    assert "email" in report.pii
    assert report.provider == "fake"


@pytest.mark.asyncio
async def test_publishing_blocks_flagged_content() -> None:
    blog = Blog(
        job_id="job-moderation",
        user_id=1,
        topic="Safety",
        title="Safety",
        status="completed",
    )
    with next(get_session()) as session:
        use_case = PublishPost(
            session,
            PublisherRegistry({"devto": FakePublisher()}),
            credential=ResolvedCredential(
                id=1,
                provider="devto",
                secret="secret",
            ),
            moderation=ModerationService(FlaggedModeration()),
        )

        with pytest.raises(ApplicationError):
            await use_case.execute("devto", blog, "content")
