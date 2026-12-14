from uuid import uuid4

from sqlmodel import Session

from app.database import get_session
from app.schemas.db_models import AuthSession, User
from app.services import session_service
from app.services.auth_service import create_access_token
from app.services.credit_service import credit_service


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
        credit_service.ensure_account(session, user.id or 0, commit=True)
        return user


def auth_headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}


def create_session_for(
    user: User,
    db: Session | None = None,
) -> tuple[AuthSession, str]:
    """Create a server-side session and return it plus its refresh token."""
    owns_session = db is None
    active_db = db or next(get_session())
    auth_session, refresh_token = session_service.create_session(
        active_db,
        user.id or 0,
    )
    if owns_session:
        active_db.close()
    return auth_session, refresh_token


def authenticate_client(client, user: User) -> tuple[AuthSession, str]:
    """Put an access and refresh cookie for ``user`` into the test client."""
    auth_session, refresh_token = create_session_for(user)
    access_token = session_service.issue_access_token(
        user.id or 0,
        auth_session.id,
    )
    client.cookies.set(session_service.ACCESS_COOKIE_NAME, access_token, path="/")
    client.cookies.set(
        session_service.REFRESH_COOKIE_NAME,
        refresh_token,
        path=session_service.REFRESH_COOKIE_PATH,
    )
    return auth_session, refresh_token
