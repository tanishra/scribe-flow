import asyncio
from datetime import timedelta

from sqlmodel import select

from app.adapters.events_postgres import event_store
from app.database import get_session
from app.schemas.db_models import Job, JobEvent
from app.services import job_service
from app.services.generation_service import GenerationOutput
from app.utils.time import utcnow
from tests.helpers import auth_headers, authenticate_client, create_user
from workers import generation_worker


def _make_job(user):
    with next(get_session()) as session:
        job, created = job_service.create_job(
            session,
            user=user,
            topic="Event log",
            tone="Technical",
        )
        assert created
        return job.job_id


async def _append(job_id: str, count: int, event_type: str = "thought") -> None:
    for index in range(count):
        await event_store.publish(
            job_id,
            event_type,
            {"message": f"event-{index + 1}"},
        )


async def test_events_are_ordered_and_job_scoped() -> None:
    user = create_user(credits_left=3)
    first = _make_job(user)
    second = _make_job(user)

    await asyncio.gather(
        *[
            event_store.publish(first, "thought", {"message": f"parallel-{index}"})
            for index in range(12)
        ]
    )
    await event_store.publish(second, "thought", {"message": "other"})

    events = await event_store.list_after(first, 0, 100)
    assert [event.seq for event in events] == list(range(1, 13))
    assert all(event.job_id == first for event in events)

    second_events = await event_store.list_after(second, 0, 100)
    assert [event.seq for event in second_events] == [1]


async def test_events_api_cursor_and_ownership(client) -> None:
    user = create_user(credits_left=3)
    other = create_user()
    job_id = _make_job(user)
    await _append(job_id, 12)
    await event_store.publish(job_id, "job_completed", {"status": "succeeded"})

    response = client.get(
        f"/api/v1/jobs/{job_id}/events?after=10",
        headers=auth_headers(user),
    )

    assert response.status_code == 200
    events = response.json()
    assert [event["seq"] for event in events] == [11, 12, 13]
    assert "event-11" in str(events[0]["payload"])

    denied = client.get(
        f"/api/v1/jobs/{job_id}/events",
        headers=auth_headers(other),
    )
    assert denied.status_code == 404


async def test_sse_replays_cursor_and_closes_on_terminal(client) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    await _append(job_id, 12)
    await event_store.publish(job_id, "job_completed", {"status": "succeeded"})

    with client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream?after=10",
        headers=auth_headers(user),
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: thought" in body
    assert "event: job_completed" in body
    assert "id: 11" in body
    assert "id: 12" in body
    assert "id: 10\n" not in body


async def test_sse_accepts_stream_token(client) -> None:
    from app.services.auth_service import create_stream_token

    user = create_user(credits_left=3)
    job_id = _make_job(user)
    await event_store.publish(job_id, "job_completed", {"status": "succeeded"})
    token = create_stream_token(job_id, user.id or 0)

    with client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream?token={token}",
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: job_completed" in body


async def test_sse_accepts_cookie_auth(client) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    authenticate_client(client, user)
    await event_store.publish(job_id, "job_completed", {"status": "succeeded"})

    with client.stream(
        "GET",
        f"/api/v1/jobs/{job_id}/stream",
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "event: job_completed" in body


async def test_stream_rejects_another_user(client) -> None:
    owner = create_user(credits_left=3)
    other = create_user()
    job_id = _make_job(owner)

    response = client.get(
        f"/api/v1/jobs/{job_id}/stream",
        headers=auth_headers(other),
    )

    assert response.status_code == 404


async def test_cancellation_is_idempotent_and_emits_once(client) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)
    with next(get_session()) as session:
        job_service.mark_running(session, job_id, "test-worker")

    first = client.post(
        f"/api/v1/cancel/{job_id}",
        headers=auth_headers(user),
    )
    second = client.post(
        f"/api/v1/cancel/{job_id}",
        headers=auth_headers(user),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    with next(get_session()) as session:
        job = session.get(Job, job_id)
        assert job.status == "cancelled"
        assert job.cancel_requested_at is not None
        events = session.exec(
            select(JobEvent).where(
                JobEvent.job_id == job_id,
                JobEvent.type == "job_cancelled",
            )
        ).all()
    assert len(events) == 1


async def test_worker_emits_lifecycle_events(monkeypatch) -> None:
    user = create_user(credits_left=3)
    job_id = _make_job(user)

    async def fake_execute(*args, **kwargs):
        return GenerationOutput(
            plan={"blog_title": "Events"},
            final="# Events\n\nBody.",
        )

    monkeypatch.setattr(
        generation_worker.generation_service,
        "execute_generation",
        fake_execute,
    )

    await generation_worker.generate_blog_job({}, job_id)

    with next(get_session()) as session:
        types = [
            event.type
            for event in session.exec(
                select(JobEvent)
                .where(JobEvent.job_id == job_id)
                .order_by(JobEvent.seq)
            ).all()
        ]
    assert types[0] == "job_started"
    assert types[-1] == "job_completed"


async def test_event_retention_prunes_old_rows() -> None:
    user = create_user(credits_left=3)
    old_job = _make_job(user)
    new_job = _make_job(user)
    await event_store.publish(old_job, "thought", {"message": "old"})
    await event_store.publish(new_job, "thought", {"message": "new"})

    with next(get_session()) as session:
        event = session.exec(
            select(JobEvent).where(JobEvent.job_id == old_job)
        ).first()
        event.created_at = utcnow() - timedelta(days=30)
        session.add(event)
        session.commit()

    deleted = await event_store.prune(utcnow() - timedelta(days=14))

    assert deleted >= 1
    assert await event_store.list_after(old_job, 0, 100) == []
    assert len(await event_store.list_after(new_job, 0, 100)) == 1
