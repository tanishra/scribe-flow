import re

import httpx
from fastapi import APIRouter, Body, Depends, HTTPException, Request
from sqlmodel import Session, select

from ..database import get_session
from ..dependencies import get_current_user
from ..rate_limit import limiter
from ..schemas.db_models import Blog, User
from ..services import credential_service, storage_service
from ..services.linkedin_service import LinkedInService
from ..services.logging_service import logger
from ..settings import get_settings
from ..utils.hashnode_slug import slugify_hashnode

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
        session.exec(select(Blog).where(Blog.job_id == job_id)).first(),
        current_user,
    )
    content = _read_blog_content(db_blog)

    try:
        teaser = await LinkedInService.generate_teaser(content, db_blog.title)
        return {"teaser": teaser}
    except Exception as e:
        logger.error(f"Failed to generate LinkedIn teaser: {e}")
        raise HTTPException(status_code=500, detail="AI failed to generate teaser.") from e

@router.post("/linkedin/{job_id}")
@limiter.limit("10/minute")
async def publish_to_linkedin(
    request: Request,
    job_id: str,
    teaser_text: str = Body(..., embed=True),
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Publishes the teaser + article link to LinkedIn."""
    db_blog = _require_owned_blog(
        session.exec(select(Blog).where(Blog.job_id == job_id)).first(),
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

    linkedin_urn = credential.config.get("urn")
    if not linkedin_urn:
        raise HTTPException(
            status_code=400,
            detail="LinkedIn Person ID is missing. Save it in your profile.",
        )

    article_url = settings.share_url(job_id)
    
    try:
        result = await LinkedInService.publish_post(
            credential.secret,
            linkedin_urn,
            teaser_text,
            article_url,
            db_blog.title
        )
        
        db_blog.linkedin_url = f"https://www.linkedin.com/feed/update/{result['urn']}"
        session.add(db_blog)
        session.commit()
        
        return {"status": "success", "message": "Successfully posted to LinkedIn!", "url": db_blog.linkedin_url}
    except Exception as e:
        logger.error(f"LinkedIn Publishing Error: {e}")
        raise HTTPException(status_code=500, detail=str(e)) from e

@router.post("/devto/{job_id}")
@limiter.limit("10/minute")
async def publish_to_devto(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Posts the blog LIVE to Dev.to. Supports re-publishing (updates)."""
    db_blog = _require_owned_blog(
        session.exec(select(Blog).where(Blog.job_id == job_id)).first(),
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

    content = _read_blog_content(db_blog)

    scribe_flow_url = settings.share_url(job_id)
    backend_url = settings.public_api_url
    content = _absolute_asset_urls(content, backend_url, db_blog)

    raw_tags = [t.strip() for t in (db_blog.keywords or "ai, automation").split(",")]
    clean_tags = []
    for t in raw_tags:
        clean = "".join(c for c in t.lower() if c.isalnum())
        if clean and len(clean) >= 2:
            clean_tags.append(clean[:20])
    
    payload = {
        "article": {
            "title": db_blog.title,
            "published": True,
            "body_markdown": content,
            "description": db_blog.meta_description or "",
            "tags": clean_tags[:4],
            "canonical_url": scribe_flow_url
        }
    }

    headers = {
        "api-key": credential.secret,
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient() as client:
        try:
            if db_blog.devto_url:
                article_id = db_blog.devto_url.split("-")[-1]
                response = await client.put(f"https://dev.to/api/articles/{article_id}", json=payload, headers=headers)
                action = "updated"
            else:
                response = await client.post("https://dev.to/api/articles", json=payload, headers=headers)
                action = "posted"

            if response.status_code in [200, 201]:
                data = response.json()
                db_blog.devto_url = data.get("url")
                session.add(db_blog)
                session.commit()
                return {"status": "success", "message": f"Blog {action} successfully on Dev.to!", "url": data.get("url")}
            else:
                raise HTTPException(status_code=response.status_code, detail=f"Dev.to Error: {response.text}")
        except Exception as e:
            raise HTTPException(status_code=500, detail=str(e)) from e

@router.post("/hashnode/{job_id}")
@limiter.limit("10/minute")
async def publish_to_hashnode(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Publishes the blog to Hashnode via GraphQL API."""
    db_blog = _require_owned_blog(
        session.exec(select(Blog).where(Blog.job_id == job_id)).first(),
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

    publication_id = credential.config.get("publication_id")
    if not publication_id:
        raise HTTPException(status_code=400, detail="Hashnode Publication ID is missing.")

    content = _read_blog_content(db_blog)

    scribe_flow_url = settings.share_url(job_id)
    backend_url = settings.public_api_url

    content = _absolute_asset_urls(content, backend_url, db_blog)

    # Find the first image for the cover image.
    cover_image_url = None
    img_match = re.search(
        r"!\[.*?\]\((http[s]?://.*?/api/v1/assets/.*?)\)", content
    )
    if img_match:
        cover_image_url = img_match.group(1)
    elif "/api/v1/assets/" in content:
        img_match = re.search(r"!\[.*?\]\((/api/v1/assets/.*?)\)", content)
        if img_match:
            cover_image_url = f"{backend_url.rstrip('/')}{img_match.group(1)}"

    # Hashnode GraphQL Mutation
    query = """
    mutation PublishPost($input: PublishPostInput!) {
      publishPost(input: $input) {
        post {
          url
          id
        }
      }
    }
    """
    
    # Hashnode requires a specific tag format (slug and name)
    raw_tags = [t.strip() for t in (db_blog.keywords or "ai, automation").split(",")]
    hashnode_tags = []
    for t in raw_tags:
        clean = "".join(c for c in t.lower() if c.isalnum())
        if clean and len(clean) >= 2:
            hashnode_tags.append({"slug": clean[:20], "name": t[:50]})
    
    if not hashnode_tags:
        hashnode_tags = [{"slug": "ai", "name": "AI"}]
    
    # Generate a unique slug for Hashnode using hyphens
    blog_slug = slugify_hashnode(db_blog.title)
    
    variables = {
        "input": {
            "title": db_blog.title,
            "slug": blog_slug,
            "contentMarkdown": content,
            "publicationId": publication_id,
            "tags": hashnode_tags[:5],
            "metaTags": {
                "description": (db_blog.meta_description or "")[:150],
                "title": db_blog.title[:70]
            },
            "originalArticleURL": scribe_flow_url,
        }
    }

    if cover_image_url:
        variables["input"]["coverImageOptions"] = {
            "coverImageURL": cover_image_url
        }

    headers = {
        "Authorization": credential.secret,
        "Content-Type": "application/json"
    }

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(
                "https://gql.hashnode.com/",
                json={"query": query, "variables": variables},
                headers=headers
            )
            res_data = response.json()
            
            if "errors" in res_data:
                logger.error(f"Hashnode API error: {res_data['errors']}")
                raise HTTPException(status_code=400, detail=f"Hashnode Error: {res_data['errors'][0]['message']}")

            post_data = res_data["data"]["publishPost"]["post"]
            db_blog.hashnode_url = post_data["url"]
            session.add(db_blog)
            session.commit()

            return {
                "status": "success",
                "message": "Blog published successfully to Hashnode!",
                "url": post_data["url"]
            }
        except Exception as e:
            logger.error(f"Failed to connect to Hashnode: {e}")
            raise HTTPException(status_code=500, detail=str(e)) from e

@router.post("/medium/{job_id}")
@limiter.limit("10/minute")
async def publish_to_medium(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session)
):
    """Publishes the blog to Medium using an Integration Token."""
    db_blog = _require_owned_blog(
        session.exec(select(Blog).where(Blog.job_id == job_id)).first(),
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

    content = _read_blog_content(db_blog)

    scribe_flow_url = settings.share_url(job_id)
    backend_url = settings.public_api_url
    content = _absolute_asset_urls(content, backend_url, db_blog)

    headers = {
        "Authorization": f"Bearer {credential.secret}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    async with httpx.AsyncClient() as client:
        try:
            # Step 1: Get User ID
            me_res = await client.get("https://api.medium.com/v1/me", headers=headers)
            if me_res.status_code != 200:
                raise HTTPException(status_code=me_res.status_code, detail=f"Medium Auth Error: {me_res.text}")
            
            user_id = me_res.json()["data"]["id"]

            # Step 2: Publish Post
            raw_tags = [t.strip() for t in (db_blog.keywords or "AI").split(",")]
            clean_tags = [re.sub(r'[^a-zA-Z0-9 ]', '', t)[:25] for t in raw_tags if len(t) > 1]

            payload = {
                "title": db_blog.title,
                "contentFormat": "markdown",
                "content": content,
                "canonicalUrl": scribe_flow_url,
                "tags": clean_tags[:5],
                "publishStatus": "public"
            }

            post_res = await client.post(f"https://api.medium.com/v1/users/{user_id}/posts", json=payload, headers=headers)
            if post_res.status_code in [200, 201]:
                data = post_res.json()
                db_blog.medium_url = data["data"]["url"]
                session.add(db_blog)
                session.commit()
                return {"status": "success", "message": "Blog published successfully to Medium!", "url": data["data"]["url"]}
            else:
                raise HTTPException(status_code=post_res.status_code, detail=f"Medium Error: {post_res.text}")

        except Exception as e:
            logger.error(f"Medium integration failure: {e}")
            raise HTTPException(status_code=500, detail=str(e)) from e
