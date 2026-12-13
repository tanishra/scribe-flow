import io
import uuid
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..database import get_session
from ..dependencies import get_current_user
from ..rate_limit import limiter
from ..schemas.auth_models import (
    GoogleLogin,
    IntegrationStatus,
    OTPRequest,
    OTPVerify,
    Token,
    UserOut,
    UserProfileUpdate,
)
from ..schemas.db_models import OTP, User
from ..services import storage_service
from ..services.auth_service import (
    ACCESS_TOKEN_EXPIRE_MINUTES,
    build_user_out,
    create_access_token,
    generate_otp_code,
    hash_otp,
    send_email_otp,
    user_integrations,
    verify_google_token,
    verify_otp_code,
)
from ..services.logging_service import logger

router = APIRouter(prefix="/auth", tags=["Authentication"])

OTP_EXPIRE_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_SEND_LIMIT = 3
OTP_SEND_WINDOW_MINUTES = 15
MAX_PROFILE_BYTES = 5 * 1024 * 1024


@router.post("/send-otp")
@limiter.limit("10/minute")
async def send_otp(
    request: Request,
    payload: OTPRequest,
    session: Session = Depends(get_session),
):
    now = datetime.utcnow()
    identifier = payload.identifier.strip().lower()
    existing_otp = session.exec(
        select(OTP).where(OTP.identifier == identifier)
    ).first()

    if existing_otp:
        window_start = existing_otp.window_started_at or now
        if window_start > now - timedelta(minutes=OTP_SEND_WINDOW_MINUTES):
            if existing_otp.send_count >= OTP_SEND_LIMIT:
                raise HTTPException(
                    status_code=429,
                    detail="Too many codes requested. Try again later.",
                )
            existing_otp.send_count += 1
        else:
            existing_otp.send_count = 1
            existing_otp.window_started_at = now
    else:
        existing_otp = OTP(
            identifier=identifier,
            code="",
            send_count=1,
            window_started_at=now,
            expires_at=now + timedelta(minutes=OTP_EXPIRE_MINUTES),
        )

    code = generate_otp_code()
    sent = await send_email_otp(identifier, code)
    if not sent:
        raise HTTPException(
            status_code=503,
            detail="Email service is unavailable. Please try again later.",
        )

    existing_otp.code = hash_otp(code)
    existing_otp.attempts = 0
    existing_otp.expires_at = now + timedelta(minutes=OTP_EXPIRE_MINUTES)
    session.add(existing_otp)
    session.commit()

    return {"message": "OTP sent successfully."}


@router.post("/verify-otp", response_model=Token)
@limiter.limit("10/minute")
def verify_otp(
    request: Request,
    payload: OTPVerify,
    session: Session = Depends(get_session),
):
    identifier = payload.identifier.strip().lower()
    otp_entry = session.exec(
        select(OTP).where(OTP.identifier == identifier)
    ).first()
    if not otp_entry:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    if datetime.utcnow() > otp_entry.expires_at:
        session.delete(otp_entry)
        session.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    if otp_entry.attempts >= OTP_MAX_ATTEMPTS:
        raise HTTPException(
            status_code=429,
            detail="Too many incorrect attempts. Request a new code.",
        )

    if not verify_otp_code(payload.code, otp_entry.code):
        otp_entry.attempts += 1
        session.add(otp_entry)
        session.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    session.delete(otp_entry)
    session.commit()

    # Email only authentication
    user = session.exec(select(User).where(User.email == identifier)).first()
    if not user:
        user = User(email=identifier, credits_left=3)
        session.add(user)
        try:
            session.commit()
            session.refresh(user)
        except IntegrityError as exc:
            # Another request created the same user between our select and insert.
            session.rollback()
            user = session.exec(select(User).where(User.email == identifier)).first()
            if not user:
                raise HTTPException(
                    status_code=409, detail="Account could not be created."
                ) from exc

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your account has been disabled.")
            
    access_token = create_access_token(data={"sub": str(user.id)}, expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/google-login", response_model=Token)
@limiter.limit("10/minute")
async def google_login(
    request: Request,
    login: GoogleLogin,
    session: Session = Depends(get_session),
):
    id_info = await verify_google_token(login.token)
    if not id_info:
        raise HTTPException(status_code=401, detail="Invalid Google token.")

    email = (id_info.get("email") or "").strip().lower()
    google_id = id_info.get("sub")
    if not email or not google_id:
        raise HTTPException(status_code=401, detail="Google token is missing required claims.")

    user = session.exec(select(User).where(User.email == email)).first()
    if not user:
        user = User(
            email=email,
            full_name=id_info.get("name"),
            google_id=google_id,
            credits_left=3,
        )
        session.add(user)
        try:
            session.commit()
            session.refresh(user)
        except IntegrityError as exc:
            session.rollback()
            user = session.exec(select(User).where(User.email == email)).first()
            if not user:
                raise HTTPException(
                    status_code=409, detail="Account could not be created."
                ) from exc
    elif user.google_id and user.google_id != google_id:
        raise HTTPException(
            status_code=409,
            detail="This email is already linked to a different Google account.",
        )
    elif not user.google_id:
        user.google_id = google_id
        session.add(user)
        try:
            session.commit()
            session.refresh(user)
        except IntegrityError as exc:
            session.rollback()
            raise HTTPException(
                status_code=409,
                detail="This Google account is already linked to another user.",
            ) from exc

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your account has been disabled.")

    access_token = create_access_token(
        data={"sub": str(user.id)},
        expires_delta=timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
    )
    return {"access_token": access_token, "token_type": "bearer"}


@router.get("/integrations", response_model=dict[str, IntegrationStatus])
def list_integrations(current_user: User = Depends(get_current_user)):
    """Return only safe connection status; never the stored credentials."""
    return user_integrations(current_user)


@router.get("/me", response_model=UserOut)
def read_users_me(current_user: User = Depends(get_current_user)):
    return build_user_out(current_user)

@router.patch("/profile", response_model=UserOut)
async def update_profile(
    data: UserProfileUpdate, 
    current_user: User = Depends(get_current_user), 
    session: Session = Depends(get_session)
):
    update_data = data.model_dump(exclude_unset=True)
    
    # AUTO-FETCH LINKEDIN URN
    # If user provided a token but no URN, or a NEW token, fetch it automatically
    new_li_token = update_data.get("linkedin_access_token")
    if new_li_token and (not current_user.linkedin_urn or new_li_token != current_user.linkedin_access_token):
        try:
            from ..services.linkedin_service import LinkedInService
            auto_urn = await LinkedInService.get_user_urn(new_li_token)
            update_data["linkedin_urn"] = auto_urn
            logger.info(f"Auto-fetched LinkedIn URN for user {current_user.id}: {auto_urn}")
        except Exception as e:
            logger.error(f"Failed to auto-fetch LinkedIn URN: {e}")
            # We don't raise error here, just let the user save the token at least

    credential_fields = {
        "devto_api_key",
        "hashnode_api_key",
        "hashnode_publication_id",
        "medium_token",
        "linkedin_access_token",
        "linkedin_urn",
    }
    for key, value in update_data.items():
        # An explicitly empty credential clears it; the UI omits untouched fields.
        if key in credential_fields and value == "":
            value = None
        setattr(current_user, key, value)

    current_user.updated_at = datetime.utcnow()
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return build_user_out(current_user)

@router.post("/profile-image", response_model=UserOut)
async def upload_profile_image(
    file: UploadFile = File(...), 
    current_user: User = Depends(get_current_user), 
    session: Session = Depends(get_session)
):
    data = await file.read(MAX_PROFILE_BYTES + 1)
    if len(data) > MAX_PROFILE_BYTES:
        raise HTTPException(status_code=413, detail="Profile image is too large.")
    if not data:
        raise HTTPException(status_code=400, detail="Profile image is empty.")

    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"JPEG", "PNG", "WEBP"}:
                raise HTTPException(
                    status_code=400,
                    detail="Only JPEG, PNG, and WebP images are allowed.",
                )
            has_alpha = "A" in image.getbands()
            processed = image.convert("RGBA" if has_alpha else "RGB")
            processed.thumbnail((1024, 1024))
            output = io.BytesIO()
            processed.save(output, format="WEBP", quality=85, method=6)
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status_code=400,
            detail="Only JPEG, PNG, and WebP images are allowed.",
        ) from exc

    filename = f"{uuid.uuid4().hex}.webp"
    storage_service.PROFILE_ROOT.mkdir(parents=True, exist_ok=True)
    (storage_service.PROFILE_ROOT / filename).write_bytes(output.getvalue())

    current_user.profile_image = f"/static/profiles/{filename}"
    session.add(current_user)
    session.commit()
    session.refresh(current_user)
    return build_user_out(current_user)
