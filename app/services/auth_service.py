import asyncio
import hashlib
import hmac
import secrets
import smtplib
import string
from datetime import datetime, timedelta
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import Optional

from google.auth.transport import requests
from google.oauth2 import id_token
from jose import JWTError, jwt
from sqlmodel import Session, select

from ..schemas.auth_models import AdminUserOut, IntegrationStatus, UserOut
from ..schemas.db_models import User
from ..services.logging_service import logger
from ..settings import get_settings

settings = get_settings()

# Secure keys
SECRET_KEY = settings.secret_key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7
STREAM_TOKEN_EXPIRE_MINUTES = 10

# SMTP Configuration
SMTP_SERVER = settings.smtp_server
SMTP_PORT = settings.smtp_port
SMTP_USER = settings.smtp_user
SMTP_PASSWORD = settings.smtp_password


def _mask_secret(value: Optional[str]) -> Optional[str]:
    """Return a safe hint such as ``••••abcd`` and never the full secret."""
    if not value:
        return None
    if len(value) <= 4:
        return "••••"
    return f"••••{value[-4:]}"


def user_integrations(user: User) -> dict[str, IntegrationStatus]:
    """Describe connected providers without exposing their credentials."""
    last_updated = user.updated_at
    return {
        "devto": IntegrationStatus(
            provider="devto",
            connected=bool(user.devto_api_key),
            masked_hint=_mask_secret(user.devto_api_key),
            last_updated=last_updated,
        ),
        "hashnode": IntegrationStatus(
            provider="hashnode",
            connected=bool(user.hashnode_api_key and user.hashnode_publication_id),
            masked_hint=_mask_secret(user.hashnode_api_key),
            last_updated=last_updated,
        ),
        "medium": IntegrationStatus(
            provider="medium",
            connected=bool(user.medium_token),
            masked_hint=_mask_secret(user.medium_token),
            last_updated=last_updated,
        ),
        "linkedin": IntegrationStatus(
            provider="linkedin",
            connected=bool(user.linkedin_access_token and user.linkedin_urn),
            masked_hint=_mask_secret(user.linkedin_access_token),
            last_updated=last_updated,
        ),
    }


def build_user_out(user: User) -> UserOut:
    """Build the only user shape the API is allowed to return."""
    return UserOut(
        id=user.id or 0,
        email=user.email,
        full_name=user.full_name,
        gender=user.gender,
        profession=user.profession,
        source=user.source,
        bio=user.bio,
        profile_image=user.profile_image,
        onboarding_completed=user.onboarding_completed,
        is_admin=user.is_admin,
        credits_left=user.credits_left,
        is_premium=user.is_premium,
        integrations=user_integrations(user),
    )


def build_admin_user_out(user: User) -> AdminUserOut:
    """Admin-safe user shape without credentials or password hashes."""
    return AdminUserOut(
        id=user.id or 0,
        email=user.email,
        full_name=user.full_name,
        gender=user.gender,
        profession=user.profession,
        source=user.source,
        bio=user.bio,
        profile_image=user.profile_image,
        onboarding_completed=user.onboarding_completed,
        is_admin=user.is_admin,
        is_active=user.is_active,
        credits_left=user.credits_left,
        is_premium=user.is_premium,
        integrations=user_integrations(user),
        created_at=user.created_at,
        updated_at=user.updated_at,
    )


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)

def decode_access_token(token: str):
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None


def create_stream_token(job_id: str, user_id: int) -> str:
    """Short-lived token for an SSE connection (EventSource cannot send headers)."""
    expire = datetime.utcnow() + timedelta(minutes=STREAM_TOKEN_EXPIRE_MINUTES)
    return jwt.encode(
        {
            "sub": str(user_id),
            "job_id": job_id,
            "scope": "stream",
            "exp": expire,
        },
        SECRET_KEY,
        algorithm=ALGORITHM,
    )


def decode_stream_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
    if payload.get("scope") != "stream":
        return None
    return payload

def generate_otp_code(length: int = 6) -> str:
    return "".join(secrets.choice(string.digits) for _ in range(length))


def hash_otp(code: str) -> str:
    """HMAC the code so a database leak does not reveal live OTPs."""
    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        code.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def verify_otp_code(code: str, stored_hash: str) -> bool:
    return hmac.compare_digest(hash_otp(code), stored_hash)


def _send_email_sync(receiver_email: str, code: str) -> None:
    msg = MIMEMultipart()
    msg["From"] = f"AuthoGraph AI <{SMTP_USER}>"
    msg["To"] = receiver_email
    msg["Subject"] = f"{code} is your AuthoGraph verification code"

    body = f"""
    <html>
        <body style="font-family: sans-serif; padding: 20px; color: #333;">
            <h2 style="color: #2563eb;">Welcome to AuthoGraph AI</h2>
            <p>Use the following code to sign in to your account:</p>
            <div style="background: #f3f4f6; padding: 20px; font-size: 32px; font-weight: bold; letter-spacing: 5px; text-align: center; border-radius: 10px; margin: 20px 0;">
                {code}
            </div>
            <p style="font-size: 12px; color: #666;">This code will expire in 5 minutes. If you didn't request this, please ignore this email.</p>
        </body>
    </html>
    """
    msg.attach(MIMEText(body, "html"))

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT, timeout=10) as server:
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, receiver_email, msg.as_string())


async def send_email_otp(receiver_email: str, code: str) -> bool:
    """Send the OTP off the event loop, and never log the code."""
    if not SMTP_USER or not SMTP_PASSWORD:
        logger.warning("SMTP is not configured; OTP email was not sent.")
        return False

    try:
        await asyncio.to_thread(_send_email_sync, receiver_email, code)
        logger.info("OTP email sent to %s", receiver_email)
        return True
    except Exception as exc:
        logger.error("Failed to send OTP email: %s", exc)
        return False

async def verify_google_token(token: str) -> Optional[dict]:
    client_id = settings.google_client_id
    if not client_id:
        logger.error("GOOGLE_CLIENT_ID is not configured; refusing Google login.")
        return None

    try:
        id_info = id_token.verify_oauth2_token(
            token,
            requests.Request(),
            audience=client_id,
        )
    except Exception as exc:
        logger.warning("Google token verification failed: %s", exc)
        return None

    issuer = id_info.get("iss")
    if issuer not in {"accounts.google.com", "https://accounts.google.com"}:
        logger.warning("Google token had an unexpected issuer.")
        return None

    email_verified = id_info.get("email_verified")
    if email_verified is not True and str(email_verified).lower() != "true":
        logger.warning("Google token email is not verified.")
        return None

    if not id_info.get("email") or not id_info.get("sub"):
        logger.warning("Google token is missing email or subject.")
        return None

    return id_info

def get_user_by_email(session: Session, email: str) -> Optional[User]:
    return session.exec(select(User).where(User.email == email)).first()

def create_user(session: Session, email: str = None, google_id: str = None, name: str = None) -> User:
    user = User(email=email, google_id=google_id, full_name=name, credits_left=3, is_premium=False)
    session.add(user)
    session.commit()
    session.refresh(user)
    return user
