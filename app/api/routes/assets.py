"""Protected and signed asset delivery."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import RedirectResponse, Response
from sqlmodel import Session

from ...database import get_session
from ...dependencies import get_current_user_optional
from ...schemas.db_models import User
from ...services import asset_service, storage_service
from ..helpers import get_blog

router = APIRouter()


@router.get("/assets/{job_id}/{filename}")
async def get_blog_asset(
    job_id: str,
    filename: str,
    expires: str | None = None,
    signature: str | None = None,
    current_user: User | None = Depends(get_current_user_optional),
    session: Session = Depends(get_session),
):
    db_blog = get_blog(session, job_id)
    if not db_blog:
        raise HTTPException(status_code=404, detail="Asset not found.")

    signed_access = storage_service.verify_asset_signature(
        job_id,
        filename,
        expires,
        signature,
    )
    owner_access = bool(
        current_user
        and (db_blog.user_id == current_user.id or current_user.is_admin)
    )
    if not signed_access and not db_blog.is_public and not owner_access:
        raise HTTPException(status_code=404, detail="Asset not found.")

    try:
        key = storage_service.image_key(
            db_blog.user_id,
            db_blog.job_id,
            filename,
        )
        content_type = storage_service.image_content_type(filename)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Asset not found.") from exc

    asset = asset_service.get_asset(
        session,
        job_id,
        filename,
        kind="image",
    )
    cache_control = (
        "public, max-age=86400"
        if db_blog.is_public and not signed_access
        else "private, max-age=3600"
    )
    headers = {
        "Cache-Control": cache_control,
        "Access-Control-Allow-Origin": "*",
    }

    if db_blog.is_public and (not asset or asset.visibility == "public"):
        public_url = storage_service.public_asset_url(key)
        if public_url:
            return RedirectResponse(
                public_url,
                status_code=307,
                headers=headers,
            )

    external_url = storage_service.external_signed_asset_url(
        db_blog.user_id,
        job_id,
        filename,
    )
    if external_url:
        return RedirectResponse(
            external_url,
            status_code=307,
            headers=headers,
        )

    try:
        data = storage_service.read_image_bytes(
            db_blog.user_id,
            job_id,
            filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="Asset not found.") from exc
    if data is None:
        raise HTTPException(status_code=404, detail="Asset not found.")

    return Response(
        content=data,
        media_type=asset.content_type if asset else content_type,
        headers=headers,
    )
