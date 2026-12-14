import re

from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlmodel import Session

from ..container import get_container
from ..database import get_session
from ..dependencies import get_current_user
from ..ports.publishers import PublicationRequest, PublisherError
from ..rate_limit import limiter
from ..repositories.blogs import BlogRepository
from ..repositories.publications import PublicationRepository
from ..schemas.db_models import Blog, User
from ..services import credential_service, storage_service
from ..services.linkedin_service import LinkedInService
from ..services.logging_service import logger
from ..settings import get_settings

router = APIRouter(prefix="/publish", tags=["Publishing"])
settings = get_settings()


def _require_owned_blog(db_blog: Blog | None, current_user: User) -> Blog:
    if not db_blog or db_blog.status != "completed":
        raise HTTPException(status_code=404, detail="Blog not found or not completed.")
    if db_blog.user_id != current_user.id and not current_user.is_admin:
        raise HTTPException(status_code=404, detail="Blog not found or not completed.")
    return db_blog


def _read_blog_content(db_blog: Blog) -> str:
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id)
    if not content:
        raise HTTPException(status_code=400, detail="Blog content is empty.")
    return content


_ASSET_PATH_RE = re.compile(
    r"/api/v1/assets/([A-Za-z0-9._-]+)/([^)\s\"']+)"
)


def _absolute_asset_urls(
    content: str,
    backend_url: str,
    db_blog: Blog,
) -> str:
    backend_url = backend_url.rstrip("/")

    def replace(match: re.Match) -> str:
        job_id, raw_filename = match.group(1), match.group(2)
        filename = raw_filename.split("?", 1)[0]
        try:
            signed = storage_service.signed_asset_url(
                db_blog.user_id,
                job_id,
                filename,
                expires_seconds=7 * 24 * 60 * 60,
            )
        except ValueError:
            signed = None
        if signed:
            return signed if signed.startswith("http") else f"{backend_url}{signed}"
        return f"{backend_url}{match.group(0)}"

    return _ASSET_PATH_RE.sub(replace, content)


@router.get("/linkedin/teaser/{job_id}")
@limiter.limit("10/minute")
async def get_linkedin_teaser(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Generates an attractive LinkedIn teaser for the blog."""
    db_blog = _require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    content = _read_blog_content(db_blog)

    try:
        teaser = await LinkedInService(
            get_container().llm
        ).generate_teaser(content, db_blog.title)
        return {"teaser": teaser}
    except Exception as e:
        logger.error(f"Failed to generate LinkedIn teaser: {e}")
        raise HTTPException(status_code=500, detail="AI failed to generate teaser.") from e

async def _publish(
    provider: str,
    session: Session,
    db_blog: Blog,
    credential,
    content: str,
    *,
    title: str,
    existing_url: str | None = None,
) -> str:
    request = PublicationRequest(
        secret=credential.secret,
        title=title,
        content=content,
        canonical_url=settings.share_url(db_blog.job_id),
        description=db_blog.meta_description or "",
        keywords=db_blog.keywords or "",
        existing_url=existing_url,
        config=credential.config,
    )
    try:
        url = await get_container().publishers.get(provider).publish(request)
    except PublisherError as exc:
        logger.error("%s publishing failed: %s", provider, exc)
        raise HTTPException(
            status_code=exc.status_code,
            detail=str(exc),
        ) from exc

    PublicationRepository(session).mark_published(db_blog, provider, url)
    session.commit()
    return url


@router.post("/linkedin/{job_id}")
@limiter.limit("10/minute")
async def publish_to_linkedin(
    request: Request,
    job_id: str,
    teaser_text: str = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Publishes the teaser + article link to LinkedIn."""
    db_blog = _require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    try:
        credential = credential_service.resolve(
            session,
            user_id=current_user.id or 0,
            provider="linkedin",
            actor_id=current_user.id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    url = await _publish(
        "linkedin",
        session,
        db_blog,
        credential,
        teaser_text,
        title=db_blog.title,
    )
    return {
        "status": "success",
        "message": "Successfully posted to LinkedIn!",
        "url": url,
    }


@router.post("/devto/{job_id}")
@limiter.limit("10/minute")
async def publish_to_devto(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Posts the blog LIVE to Dev.to. Supports re-publishing (updates)."""
    db_blog = _require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    try:
        credential = credential_service.resolve(
            session,
            user_id=current_user.id or 0,
            provider="devto",
            actor_id=current_user.id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    content = _absolute_asset_urls(
        _read_blog_content(db_blog),
        settings.public_api_url,
        db_blog,
    )
    action = "updated" if db_blog.devto_url else "posted"
    url = await _publish(
        "devto",
        session,
        db_blog,
        credential,
        content,
        title=db_blog.title,
        existing_url=db_blog.devto_url,
    )
    return {
        "status": "success",
        "message": f"Blog {action} successfully on Dev.to!",
        "url": url,
    }


@router.post("/hashnode/{job_id}")
@limiter.limit("10/minute")
async def publish_to_hashnode(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Publishes the blog to Hashnode via GraphQL API."""
    db_blog = _require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    try:
        credential = credential_service.resolve(
            session,
            user_id=current_user.id or 0,
            provider="hashnode",
            actor_id=current_user.id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    content = _absolute_asset_urls(
        _read_blog_content(db_blog),
        settings.public_api_url,
        db_blog,
    )
    url = await _publish(
        "hashnode",
        session,
        db_blog,
        credential,
        content,
        title=db_blog.title,
    )
    return {
        "status": "success",
        "message": "Blog published successfully to Hashnode!",
        "url": url,
    }


@router.post("/medium/{job_id}")
@limiter.limit("10/minute")
async def publish_to_medium(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Publishes the blog to Medium using an Integration Token."""
    db_blog = _require_owned_blog(
        BlogRepository(session).get(job_id),
        current_user,
    )
    try:
        credential = credential_service.resolve(
            session,
            user_id=current_user.id or 0,
            provider="medium",
            actor_id=current_user.id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    content = _absolute_asset_urls(
        _read_blog_content(db_blog),
        settings.public_api_url,
        db_blog,
    )
    url = await _publish(
        "medium",
        session,
        db_blog,
        credential,
        content,
        title=db_blog.title,
    )
    return {
        "status": "success",
        "message": "Blog published successfully to Medium!",
        "url": url,
    }
