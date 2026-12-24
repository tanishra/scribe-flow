import io
import uuid
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import RedirectResponse
from PIL import Image, UnidentifiedImageError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from ..container import get_container
from ..database import get_session
from ..dependencies import get_current_user
from ..modules.identity import UpdateProfile
from ..rate_limit import limiter
from ..repositories.otp import OtpRepository
from ..repositories.users import UserRepository
from ..schemas.auth_models import (
    GoogleLogin,
    IntegrationStatus,
    IntegrationUpdate,
    OTPRequest,
    OTPVerify,
    SessionOut,
    Token,
    UserOut,
    UserProfileUpdate,
)
from ..schemas.db_models import OTP, User
from ..services import (
    audit_service,
    credential_service,
    linkedin_oauth,
    session_service,
    storage_service,
)
from ..services.auth_service import (
    build_user_out,
    decode_access_token,
    generate_otp_code,
    hash_otp,
    send_email_otp,
    verify_google_token,
    verify_otp_code,
)
from ..services.credit_service import credit_service
from ..settings import get_settings
from ..utils.time import utcnow

settings = get_settings()

router = APIRouter(prefix="/auth", tags=["Authentication"])

OTP_EXPIRE_MINUTES = 5
OTP_MAX_ATTEMPTS = 5
OTP_SEND_LIMIT = 3
OTP_SEND_WINDOW_MINUTES = 15
MAX_PROFILE_BYTES = 5 * 1024 * 1024


def _request_token(request: Request) -> str | None:
    authorization = request.headers.get("Authorization", "")
    if authorization.startswith("Bearer "):
        return authorization.removeprefix("Bearer ").strip()
    return request.cookies.get(session_service.ACCESS_COOKIE_NAME)


def _current_session_id(request: Request) -> str | None:
    token = _request_token(request)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    return str(payload["sid"]) if payload.get("sid") else None


def _begin_session(
    response: Response,
    session: Session,
    user: User,
    request: Request,
) -> str:
    auth_session, refresh_token = session_service.create_session(
        session,
        user.id or 0,
        request,
    )
    access_token = session_service.issue_access_token(
        user.id or 0,
        auth_session.id,
    )
    audit_service.record(
        session,
        actor_id=user.id,
        action="session.created",
        target_type="session",
        target_id=auth_session.id,
        metadata={"ip": auth_session.ip},
    )
    session.commit()
    session_service.set_auth_cookies(response, access_token, refresh_token)
    return access_token


@router.post("/send-otp")
@limiter.limit("10/minute")
async def send_otp(
    request: Request,
    payload: OTPRequest,
    session: Session = Depends(get_session),
):
    now = utcnow()
    identifier = payload.identifier.strip().lower()
    existing_otp = OtpRepository(session).get(identifier)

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
    response: Response,
    payload: OTPVerify,
    session: Session = Depends(get_session),
):
    identifier = payload.identifier.strip().lower()
    otp_entry = OtpRepository(session).get(identifier)
    if not otp_entry:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP.")

    if utcnow() > otp_entry.expires_at:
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
    user = UserRepository(session).get_by_email(identifier)
    if not user:
        user = User(email=identifier, credits_left=3)
        session.add(user)
        try:
            session.commit()
            session.refresh(user)
        except IntegrityError as exc:
            # Another request created the same user between our select and insert.
            session.rollback()
            user = UserRepository(session).get_by_email(identifier)
            if not user:
                raise HTTPException(
                    status_code=409, detail="Account could not be created."
                ) from exc

    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your account has been disabled.")

    credit_service.ensure_account(session, user.id or 0, commit=True)
    access_token = _begin_session(response, session, user, request)
    return {"access_token": access_token, "token_type": "bearer"}

@router.post("/google-login", response_model=Token)
@limiter.limit("10/minute")
async def google_login(
    request: Request,
    response: Response,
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

    user = UserRepository(session).get_by_email(email)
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
            user = UserRepository(session).get_by_email(email)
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

    credit_service.ensure_account(session, user.id or 0, commit=True)
    access_token = _begin_session(response, session, user, request)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/refresh", response_model=Token)
@limiter.limit("60/minute")
def refresh_session(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Rotate the refresh token and issue a new short-lived access token."""
    refresh_token = request.cookies.get(session_service.REFRESH_COOKIE_NAME)
    auth_session = session_service.get_active_by_refresh_token(session, refresh_token)
    if not auth_session:
        session_service.clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    user = UserRepository(session).get(auth_session.user_id)
    if not user or not user.is_active:
        session_service.revoke_session(session, auth_session)
        audit_service.record(
            session,
            actor_id=auth_session.user_id,
            action="session.refresh_denied",
            target_type="session",
            target_id=auth_session.id,
            metadata={"reason": "inactive_user"},
        )
        session.commit()
        session_service.clear_auth_cookies(response)
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

    new_refresh_token = session_service.rotate_session(
        session,
        auth_session,
        commit=False,
    )
    access_token = session_service.issue_access_token(user.id or 0, auth_session.id)
    audit_service.record(
        session,
        actor_id=user.id,
        action="session.refreshed",
        target_type="session",
        target_id=auth_session.id,
    )
    session.commit()
    session_service.set_auth_cookies(response, access_token, new_refresh_token)
    return {"access_token": access_token, "token_type": "bearer"}


@router.post("/logout")
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
):
    """Revoke the current session server-side and clear both cookies."""
    refresh_token = request.cookies.get(session_service.REFRESH_COOKIE_NAME)
    auth_session = session_service.get_active_by_refresh_token(session, refresh_token)

    if not auth_session:
        token = _request_token(request)
        payload = decode_access_token(token) if token else None
        if payload and payload.get("sid") and payload.get("sub"):
            try:
                user_id = int(payload["sub"])
            except (TypeError, ValueError):
                user_id = 0
            if user_id:
                auth_session = session_service.get_session_for_user(
                    session,
                    str(payload["sid"]),
                    user_id,
                )

    if auth_session and auth_session.revoked_at is None:
        session_service.revoke_session(session, auth_session)
        audit_service.record(
            session,
            actor_id=auth_session.user_id,
            action="session.revoked",
            target_type="session",
            target_id=auth_session.id,
            metadata={"reason": "logout"},
        )
        session.commit()

    session_service.clear_auth_cookies(response)
    return {"message": "Logged out."}


@router.get("/sessions", response_model=list[SessionOut])
def list_sessions(
    request: Request,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    current_session_id = _current_session_id(request)
    return [
        SessionOut(
            id=auth_session.id,
            user_agent=auth_session.user_agent,
            ip=auth_session.ip,
            created_at=auth_session.created_at,
            last_used_at=auth_session.last_used_at,
            expires_at=auth_session.expires_at,
            current=auth_session.id == current_session_id,
        )
        for auth_session in session_service.list_active_for_user(
            session,
            current_user.id or 0,
        )
    ]


@router.delete("/sessions/{session_id}")
def revoke_session(
    session_id: str,
    request: Request,
    response: Response,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if not session_service.revoke_for_user(
        session,
        current_user.id or 0,
        session_id,
    ):
        raise HTTPException(status_code=404, detail="Session not found.")

    audit_service.record(
        session,
        actor_id=current_user.id,
        action="session.revoked",
        target_type="session",
        target_id=session_id,
        metadata={"reason": "user_request"},
    )
    session.commit()

    if session_id == _current_session_id(request):
        session_service.clear_auth_cookies(response)
    return {"status": "success", "message": "Session revoked."}


@router.get("/integrations", response_model=dict[str, IntegrationStatus])
def list_integrations(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Return only safe connection status; never the stored credentials."""
    return credential_service.status_map(session, current_user.id or 0)


@router.patch("/integrations/{provider}", response_model=UserOut)
async def update_integration(
    provider: str,
    data: IntegrationUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Connect or replace one publishing credential (write-only)."""
    if provider not in credential_service.PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown integration provider.")
    if provider == "medium":
        raise HTTPException(
            status_code=400,
            detail="Medium uses the official import flow and does not store credentials.",
        )

    secret = (data.secret or "").strip()
    if not secret:
        raise HTTPException(status_code=400, detail="A credential is required.")

    config = {}
    if provider == "hashnode":
        publication_id = (data.publication_id or "").strip()
        if not publication_id:
            raise HTTPException(status_code=400, detail="Publication ID is required.")
        config["publication_id"] = publication_id
    elif provider == "linkedin":
        urn = (data.urn or "").strip()
        if not urn:
            try:
                urn = await get_container().linkedin.get_user_urn(secret)
            except Exception as exc:
                raise HTTPException(
                    status_code=400,
                    detail="Could not fetch LinkedIn Person ID. Paste it manually and try again.",
                ) from exc
        if not urn:
            raise HTTPException(status_code=400, detail="LinkedIn Person ID is required.")
        config["urn"] = urn

    try:
        credential_service.set_credential(
            session,
            user_id=current_user.id or 0,
            provider=provider,
            secret=secret,
            config=config,
            actor_id=current_user.id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return build_user_out(current_user, session)


@router.delete("/integrations/{provider}", response_model=UserOut)
def disconnect_integration(
    provider: str,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    """Remove one publishing credential."""
    if provider not in credential_service.PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown integration provider.")
    if provider == "medium":
        raise HTTPException(
            status_code=400,
            detail="Medium uses the official import flow and does not store credentials.",
        )
    credential_service.delete_credential(
        session,
        user_id=current_user.id or 0,
        provider=provider,
        actor_id=current_user.id,
    )
    return build_user_out(current_user, session)


@router.get("/linkedin/oauth/url")
@limiter.limit("10/minute")
def linkedin_oauth_url(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Return the LinkedIn authorization URL for the current user."""
    try:
        url = linkedin_oauth.authorize_url(
            linkedin_oauth.build_state(current_user.id or 0)
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"url": url}


@router.get("/linkedin/oauth/callback")
@limiter.limit("10/minute")
async def linkedin_oauth_callback(
    request: Request,
    code: str,
    state: str,
    session: Session = Depends(get_session),
):
    """Exchange a LinkedIn authorization code and store the credential."""
    user_id = linkedin_oauth.verify_state(state)
    if user_id is None:
        raise HTTPException(status_code=400, detail="Invalid OAuth state.")
    try:
        payload = await linkedin_oauth.exchange_code(code)
        access_token = payload["access_token"]
        urn = await get_container().linkedin.get_user_urn(access_token)
    except Exception as exc:
        raise HTTPException(
            status_code=400,
            detail="LinkedIn OAuth exchange failed.",
        ) from exc
    try:
        credential_service.set_credential(
            session,
            user_id=user_id,
            provider="linkedin",
            secret=access_token,
            config={"urn": urn},
            refresh_token=payload.get("refresh_token"),
            expires_at=linkedin_oauth.expiry_from_payload(payload),
            actor_id=user_id,
        )
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return RedirectResponse(
        f"{settings.public_app_url.rstrip('/')}/studio/publishing/linkedin?linkedin=connected",
        status_code=302,
    )


@router.get("/me", response_model=UserOut)
def read_users_me(
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    return build_user_out(current_user, session)

@router.patch("/profile", response_model=UserOut)
async def update_profile(
    data: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    from ..container import get_container

    try:
        user = await UpdateProfile(
            session,
            current_user,
            get_container().linkedin.get_user_urn,
        ).execute(data.model_dump(exclude_unset=True))
    except credential_service.CredentialError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return build_user_out(user, session)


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
    return build_user_out(current_user, session)
