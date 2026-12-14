from datetime import datetime

import pytest

from app.domain.entities import CreditLedger, Job, Publication
from app.domain.jobs import InvalidJobTransition, JobStatus
from app.domain.values import (
    CreditAmount,
    Email,
    JobId,
    Money,
    Slug,
    UserId,
)


def test_value_objects_normalize_and_validate() -> None:
    assert Email("  User@Example.COM ").value == "user@example.com"
    assert Slug.from_text("Hello, World!").value == "hello-world"
    assert Money(99900).major_units == 999.0

    with pytest.raises(ValueError):
        UserId(0)
    with pytest.raises(ValueError):
        JobId("../escape")
    with pytest.raises(ValueError):
        Email("not-an-email")
    with pytest.raises(ValueError):
        CreditAmount(0)
    with pytest.raises(ValueError):
        Money(-1)
    with pytest.raises(ValueError):
        Slug("Not A Slug")


def test_job_entity_enforces_state_transitions() -> None:
    job = Job(
        job_id=JobId("job-1"),
        user_id=UserId(1),
        topic="Architecture",
    )

    assert job.transition_to(JobStatus.RUNNING) is JobStatus.RUNNING
    assert job.can_retry()
    job.attempts = job.max_attempts
    assert not job.can_retry()

    job.transition_to(JobStatus.SUCCEEDED)
    with pytest.raises(InvalidJobTransition):
        job.transition_to(JobStatus.QUEUED)


def test_credit_and_publication_entities_are_framework_free() -> None:
    entry = CreditLedger(
        user_id=UserId(1),
        delta=-1,
        reason="hold",
        idempotency_key="hold:job-1",
    )
    publication = Publication(
        job_id=JobId("job-1"),
        provider="devto",
        url="https://dev.to/example",
        published_at=datetime.utcnow(),
        slug=Slug("example-post"),
    )

    assert entry.delta == -1
    assert publication.provider == "devto"
