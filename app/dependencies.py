from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlmodel import Session, select

from .database import get_session
from .schemas.db_models import Blog, User
from .services.auth_service import decode_access_token

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")
oauth2_scheme_optional = OAuth2PasswordBearer(tokenUrl="auth/token", auto_error=False)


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
    user_id = payload.get("sub")
    if user_id is None:
        return None
    user = session.get(User, int(user_id))
    if user is None:
        return None
    return user


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: Session = Depends(get_session),
) -> User:
    user = _user_from_token(token, session)
    if user is None:
        raise _credentials_exception()
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Your account has been disabled. Please contact support.",
        )
    return user


async def get_current_user_optional(
    token: str | None = Depends(oauth2_scheme_optional),
    session: Session = Depends(get_session),
) -> User | None:
    """Return the user when a valid token is present, otherwise None."""
    if not token:
        return None
    user = _user_from_token(token, session)
    if user is None or not user.is_active:
        return None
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
    blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    if not blog or (blog.user_id != current_user.id and not current_user.is_admin):
        raise HTTPException(status_code=404, detail="Blog not found.")
    return blog
