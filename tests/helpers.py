from uuid import uuid4

from app.database import get_session
from app.schemas.db_models import User
from app.services.auth_service import create_access_token


def create_user(**overrides) -> User:
    with next(get_session()) as session:
        user = User(
            email=overrides.pop("email", f"{uuid4().hex}@example.com"),
            credits_left=overrides.pop("credits_left", 3),
            onboarding_completed=True,
            **overrides,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return user


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}
