from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session

from .database import get_session
from .repositories.blogs import BlogRepository
from .repositories.users import UserRepository
from .schemas.db_models import Blog, User
from .services import session_service
from .services.auth_service import decode_access_token
from .services.logging_service import job_id_ctx, user_id_ctx

oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/token", auto_error=False)


def get_access_token(
    request: Request,
    bearer_token: str | None = Depends(oauth2_scheme_optional),
) -> str | None:
    """Accept an Authorization header (API clients) or the access cookie."""
    return bearer_token or request.cookies.get(session_service.ACCESS_COOKIE_NAME)


def _credentials_exception() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def _user_from_token(token: str, session: Session) -> User | None:
    payload = decode_access_token(token)
    if payload is None:
        return None
    if payload.get("scope") == "stream" or payload.get("type") == "refresh":
        return None
    user_id = payload.get("sub")
    if user_id is None:
        return None
    try:
        user = UserRepository(session).get(int(user_id))
    except (TypeError, ValueError):
        return None
    if user is None:
        return None

    session_id = payload.get("sid")
    if session_id:
        auth_session = session_service.get_session_for_user(
            session,
            str(session_id),
            user.id or 0,
        )
        if not session_service.is_active(auth_session):
            return None
    return user


async def get_current_user(
    request: Request,
    token: str | None = Depends(get_access_token),
    session: Session = Depends(get_session),
) -> User:
    if not token:
        raise _credentials_exception()
    user = _user_from_token(token, session)
    if user is None:
        raise _credentials_exception()
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been disabled. Please contact support.",
        )
    request.state.user_id = user.id
    user_id_ctx.set(str(user.id))
    return user


async def get_current_user_optional(
    request: Request,
    token: str | None = Depends(get_access_token),
    session: Session = Depends(get_session),
) -> User | None:
    """Return the user when a valid token is present, otherwise None."""
    if not token:
        return None
    user = _user_from_token(token, session)
    if user is None or not user.is_active:
        return None
    request.state.user_id = user.id
    user_id_ctx.set(str(user.id))
    return user


async def get_owned_blog(
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Blog:
    """Load a blog only when the caller owns it or is an admin.

    A missing blog and someone else's blog both return 404 so job IDs cannot be
    enumerated.
    """
    blog = BlogRepository(session).get(job_id)
    if not blog or (blog.user_id != current_user.id and not current_user.is_admin):
        raise HTTPException(status_code=404, detail="Blog not found.")
    job_id_ctx.set(job_id)
    return blog
