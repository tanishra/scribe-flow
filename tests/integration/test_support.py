from uuid import uuid4

from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import Feedback


def _payload():
    return {
        "name": "Test User",
        "email": f"support-{uuid4().hex}@example.com",
        "subject": "Need help",
        "message": "Something is not working.",
    }


def test_support_feedback_is_saved(client):
    response = client.post("/api/v1/support/send", json=_payload())
    assert response.status_code == 200

    with next(get_session()) as session:
        feedback = session.exec(select(Feedback).order_by(Feedback.id.desc())).first()
        assert feedback is not None
        assert feedback.subject == "Need help"


def test_support_endpoint_is_rate_limited(client):
    for _ in range(3):
        assert client.post("/api/v1/support/send", json=_payload()).status_code == 200

    limited = client.post("/api/v1/support/send", json=_payload())
    assert limited.status_code == 429
