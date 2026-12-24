from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class OTPRequest(BaseModel):
    identifier: EmailStr = Field(..., description="A valid email address is required.")


class OTPVerify(BaseModel):
    identifier: EmailStr
    code: str


class GoogleLogin(BaseModel):
    token: str


class Token(BaseModel):
    access_token: str
    token_type: str


class SessionOut(BaseModel):
    id: str
    user_agent: Optional[str] = None
    ip: Optional[str] = None
    created_at: datetime
    last_used_at: datetime
    expires_at: datetime
    current: bool = False


class IntegrationStatus(BaseModel):
    """What the browser is allowed to know about a stored credential."""

    provider: str
    connected: bool
    masked_hint: Optional[str] = None
    last_updated: Optional[datetime] = None


class UserProfileUpdate(BaseModel):
    full_name: Optional[str] = None
    gender: Optional[str] = None
    profession: Optional[str] = None
    source: Optional[str] = None
    bio: Optional[str] = None
    onboarding_completed: Optional[bool] = None

    # Credentials are write-only. They are accepted here but never returned.
    devto_api_key: Optional[str] = None
    hashnode_api_key: Optional[str] = None
    hashnode_publication_id: Optional[str] = None
    medium_token: Optional[str] = None
    linkedin_access_token: Optional[str] = None
    linkedin_urn: Optional[str] = None


class IntegrationUpdate(BaseModel):
    secret: Optional[str] = Field(default=None, max_length=4096)
    publication_id: Optional[str] = Field(default=None, max_length=256)
    urn: Optional[str] = Field(default=None, max_length=256)


class UserOut(BaseModel):
    id: int
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    gender: Optional[str] = None
    profession: Optional[str] = None
    source: Optional[str] = None
    bio: Optional[str] = None
    profile_image: Optional[str] = None
    onboarding_completed: bool
    is_admin: bool
    credits_left: int
    is_premium: bool
    integrations: dict[str, IntegrationStatus] = Field(default_factory=dict)


class AdminUserOut(BaseModel):
    """Safe user representation for the admin dashboard."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: Optional[EmailStr] = None
    full_name: Optional[str] = None
    gender: Optional[str] = None
    profession: Optional[str] = None
    source: Optional[str] = None
    bio: Optional[str] = None
    profile_image: Optional[str] = None
    onboarding_completed: bool
    is_admin: bool
    is_active: bool
    credits_left: int
    is_premium: bool
    integrations: dict[str, IntegrationStatus] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime
