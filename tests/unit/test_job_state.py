import pytest

from app.domain.jobs import (
    InvalidJobTransition,
    JobStatus,
    ensure_transition,
    is_terminal,
)
from app.services.job_service import retry_delay_seconds


def test_happy_path_transitions() -> None:
    assert (
        ensure_transition(JobStatus.QUEUED, JobStatus.RUNNING) is JobStatus.RUNNING
    )
    assert (
        ensure_transition(JobStatus.RUNNING, JobStatus.SUCCEEDED)
        is JobStatus.SUCCEEDED
    )
    assert (
        ensure_transition(JobStatus.RUNNING, JobStatus.QUEUED) is JobStatus.QUEUED
    )


def test_terminal_states_cannot_transition() -> None:
    for status in (
        JobStatus.SUCCEEDED,
        JobStatus.FAILED,
        JobStatus.TIMED_OUT,
        JobStatus.CANCELLED,
        JobStatus.DEAD_LETTER,
    ):
        assert is_terminal(status)
        with pytest.raises(InvalidJobTransition):
            ensure_transition(status, JobStatus.RUNNING)


def test_retry_backoff_is_exponential_and_capped() -> None:
    assert retry_delay_seconds(1) == 10
    assert retry_delay_seconds(2) == 20
    assert retry_delay_seconds(3) == 40
    assert retry_delay_seconds(20) == 300
