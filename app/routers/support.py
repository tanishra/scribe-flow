import asyncio
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlmodel import Session

from ..database import get_session
from ..rate_limit import limiter
from ..schemas.db_models import Feedback
from ..services.auth_service import SMTP_PASSWORD, SMTP_PORT, SMTP_SERVER, SMTP_USER
from ..services.logging_service import logger
from ..settings import get_settings

router = APIRouter(prefix="/support", tags=["Support"])
settings = get_settings()


class FeedbackRequest(BaseModel):
    name: str = Field(..., max_length=100)
    email: EmailStr
    subject: str = Field(..., max_length=200)
    message: str = Field(..., max_length=5000)


def _send_support_email(recipient: str, req: FeedbackRequest) -> None:
    msg = MIMEMultipart()
    msg["From"] = SMTP_USER or ""
    msg["To"] = recipient
    msg["Subject"] = f"AuthoGraph Feedback: {req.subject}"
    body = f"Support Message from {req.name} ({req.email})\n\n{req.message}"
    msg.attach(MIMEText(body, "plain"))
    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, recipient, msg.as_string())


@router.post("/send")
@limiter.limit("3/minute")
async def send_feedback(
    request: Request,
    req: FeedbackRequest,
    session: Session = Depends(get_session),
):
    """Save feedback and email it when a support address is configured."""
    new_feedback = Feedback(
        name=req.name,
        email=req.email,
        subject=req.subject,
        message=req.message,
    )
    session.add(new_feedback)
    session.commit()

    recipient = settings.support_email
    if not recipient or not SMTP_USER or not SMTP_PASSWORD:
        return {"status": "success", "message": "Feedback received!"}

    try:
        await asyncio.to_thread(_send_support_email, recipient, req)
    except Exception as exc:
        # The feedback is already saved; email is best-effort.
        logger.warning("Support email failed: %s", exc)

    return {"status": "success", "message": "Feedback received!"}
