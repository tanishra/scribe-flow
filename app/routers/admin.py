from datetime import datetime, timedelta
from typing import List

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlmodel import Session

from ..database import get_session
from ..dependencies import get_current_user
from ..repositories.blogs import BlogRepository
from ..repositories.feedback import FeedbackRepository
from ..repositories.payments import PaymentRepository
from ..repositories.publications import PublicationRepository
from ..repositories.users import UserRepository
from ..schemas.auth_models import AdminUserOut
from ..schemas.db_models import AuditLog, Feedback, User
from ..services import audit_service, job_service, session_service, storage_service
from ..services.auth_service import build_admin_user_out
from ..services.credit_service import CreditError
from ..services.credit_service import credit_service as credit_svc

router = APIRouter(prefix="/admin", tags=["Admin"])

def check_admin(current_user: User = Depends(get_current_user)):
    if not current_user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required.")
    return current_user

@router.get("/stats")
async def get_stats(session: Session = Depends(get_session), _ = Depends(check_admin)):
    total_users = UserRepository(session).count()
    total_blogs = BlogRepository(session).count()
    total_feedback = FeedbackRepository(session).count()

    published = PublicationRepository(session).published_counts()
    total_revenue = PaymentRepository(session).total_revenue_paise() / 100

    return {
        "total_users": total_users,
        "total_blogs": total_blogs,
        "total_feedback": total_feedback,
        "devto_published": published["devto"],
        "hashnode_published": published["hashnode"],
        "medium_published": published["medium"],
        "linkedin_published": published["linkedin"],
        "total_revenue": total_revenue
    }

@router.get("/transactions")
async def list_transactions(session: Session = Depends(get_session), _ = Depends(check_admin)):
    """Fetch all successful credit purchases with user details."""
    txns = []
    for txn, name, email in PaymentRepository(
        session
    ).list_transactions_with_users():
        d = txn.model_dump()
        d["user_name"] = name or "Anonymous"
        d["user_email"] = email
        txns.append(d)
    return txns

@router.get("/analytics/growth")
async def get_growth_data(session: Session = Depends(get_session), _ = Depends(check_admin)):
    growth = []
    now = datetime.utcnow()
    for i in range(6, -1, -1):
        target_date = (now - timedelta(days=i)).date()
        # end_of_day is the start of the NEXT day
        end_of_day = datetime.combine(target_date + timedelta(days=1), datetime.min.time())
        
        # Cumulative total up to this day
        users = UserRepository(session)
        total_count = users.count_created_before(end_of_day)
        
        # New users strictly on this day
        start_of_day = datetime.combine(target_date, datetime.min.time())
        daily_new = UserRepository(session).count_created_between(
            start_of_day,
            end_of_day,
        )
        
        growth.append({
            "date": target_date.strftime("%b %d"), 
            "users": total_count,
            "daily_new": daily_new
        })
    return growth

@router.get("/users", response_model=List[AdminUserOut])
async def list_users(
    session: Session = Depends(get_session),
    _: User = Depends(check_admin),
):
    users = UserRepository(session).list_newest()
    return [build_admin_user_out(user, session) for user in users]

@router.post("/users/{user_id}/credits")
async def update_user_credits(
    user_id: int,
    credits: int = Query(..., ge=0),
    session: Session = Depends(get_session),
    current_admin: User = Depends(check_admin),
):
    """Admin only: Manually update a user's credit balance."""
    user = UserRepository(session).get(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    previous = user.credits_left
    try:
        credit_svc.adjust(
            session,
            user.id or 0,
            credits,
            actor_id=current_admin.id or 0,
            commit=False,
        )
    except CreditError as exc:
        session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    audit_service.record(
        session,
        actor_id=current_admin.id,
        action="admin.credits_changed",
        target_type="user",
        target_id=user.id,
        metadata={"before": previous, "after": credits},
    )
    session.commit()
    return {"status": "success", "message": f"Credits updated to {credits}"}

@router.delete("/users/{user_id}")
async def toggle_user_status(
    user_id: int,
    session: Session = Depends(get_session),
    current_admin: User = Depends(check_admin),
):
    """Soft Delete: Mark user as inactive instead of deleting history."""
    user = UserRepository(session).get(user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    user.is_active = not user.is_active
    session.add(user)

    revoked = 0
    if not user.is_active:
        revoked = session_service.revoke_all_for_user(
            session,
            user.id or 0,
            commit=False,
        )

    audit_service.record(
        session,
        actor_id=current_admin.id,
        action="admin.user_deactivated" if not user.is_active else "admin.user_activated",
        target_type="user",
        target_id=user.id,
        metadata={"sessions_revoked": revoked},
    )
    session.commit()
    status = "Deactivated" if not user.is_active else "Activated"
    return {"status": "success", "message": f"User account {status}."}

@router.get("/blogs")
async def list_all_blogs(session: Session = Depends(get_session), _ = Depends(check_admin)):
    """Join Blog and User tables to show who created what."""
    blogs_with_users = []
    for blog, name, email in BlogRepository(session).list_with_users():
        blog_dict = blog.model_dump()
        blog_dict["user_name"] = name or "Anonymous"
        blog_dict["user_email"] = email
        blogs_with_users.append(blog_dict)
        
    return blogs_with_users

@router.get("/blogs/{job_id}")
async def get_blog_detail(job_id: str, session: Session = Depends(get_session), _ = Depends(check_admin)):
    """Fetch full blog content and details for admin review."""
    db_blog = BlogRepository(session).get(job_id)
    if not db_blog:
        raise HTTPException(status_code=404, detail="Blog not found")
    
    content = storage_service.read_blog(db_blog.user_id, db_blog.job_id) or ""

    return {
        "blog": db_blog,
        "content": content
    }

@router.patch("/blogs/{job_id}/status")
async def update_blog_status(
    job_id: str,
    status: str = Query(...),
    session: Session = Depends(get_session),
    current_admin: User = Depends(check_admin),
):
    """Admin only: Manually update a blog's generation status."""
    db_blog = BlogRepository(session).get(job_id)
    if not db_blog:
        raise HTTPException(status_code=404, detail="Blog not found")

    previous = db_blog.status
    db_blog.status = status
    db_blog.updated_at = datetime.utcnow()
    session.add(db_blog)
    audit_service.record(
        session,
        actor_id=current_admin.id,
        action="admin.blog_status_changed",
        target_type="blog",
        target_id=db_blog.job_id,
        metadata={"before": previous, "after": status},
    )
    session.commit()
    return {"status": "success", "message": f"Blog status updated to {status}"}


@router.get("/jobs")
async def list_jobs(
    status: str | None = Query(default=None),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    _: User = Depends(check_admin),
):
    """Admin view of durable job status, attempts, and errors."""
    return job_service.list_jobs(
        session,
        status=status,
        limit=limit,
        offset=offset,
    )


@router.get("/audit", response_model=List[AuditLog])
async def list_audit_log(
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    session: Session = Depends(get_session),
    _: User = Depends(check_admin),
):
    """Read the append-only audit trail, newest first."""
    return audit_service.list_entries(session, limit=limit, offset=offset)

@router.get("/feedback", response_model=List[Feedback])
async def list_feedback(session: Session = Depends(get_session), _ = Depends(check_admin)):
    return FeedbackRepository(session).list_newest()
