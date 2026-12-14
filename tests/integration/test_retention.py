from datetime import timedelta
from uuid import uuid4

from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import OTP
from app.utils.time import utcnow
from workers import reaper


async def test_expired_otps_are_pruned() -> None:
    expired_id = f"{uuid4().hex}@example.com"
    active_id = f"{uuid4().hex}@example.com"
    now = utcnow()
    with next(get_session()) as session:
        session.add(
            OTP(
                identifier=expired_id,
                code="hash",
                expires_at=now - timedelta(hours=1),
            )
        )
        session.add(
            OTP(
                identifier=active_id,
                code="hash",
                expires_at=now + timedelta(minutes=10),
            )
        )
        session.commit()

    deleted = await reaper.prune_expired_otps_job({})

    assert deleted >= 1
    with next(get_session()) as session:
        remaining = session.exec(
            select(OTP).where(OTP.identifier.in_([expired_id, active_id]))
        ).all()
    assert {entry.identifier for entry in remaining} == {active_id}
