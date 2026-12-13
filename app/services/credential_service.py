"""Encrypted integration credential vault."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Optional

from sqlmodel import Session, select

from ..schemas.auth_models import IntegrationStatus
from ..schemas.db_models import IntegrationCredential
from . import audit_service, encryption_service
from .logging_service import logger

PROVIDERS = ("devto", "hashnode", "medium", "linkedin")

_REQUIRED_CONFIG: dict[str, tuple[str, ...]] = {
    "devto": (),
    "hashnode": ("publication_id",),
    "medium": (),
    "linkedin": ("urn",),
}


class CredentialError(Exception):
    """A safe, user-facing credential error."""


@dataclass(frozen=True)
class ResolvedCredential:
    id: int
    provider: str
    secret: str
    config: dict[str, str] = field(default_factory=dict)
    expires_at: Optional[datetime] = None


def _parse_config(raw: str | None) -> dict[str, str]:
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
    except (TypeError, ValueError):
        return {}
    if not isinstance(parsed, dict):
        return {}
    return {str(key): str(value) for key, value in parsed.items() if value is not None}


def _find(
    db: Session,
    user_id: int,
    provider: str,
) -> IntegrationCredential | None:
    return db.exec(
        select(IntegrationCredential).where(
            IntegrationCredential.user_id == user_id,
            IntegrationCredential.provider == provider,
        )
    ).first()


def set_credential(
    db: Session,
    *,
    user_id: int,
    provider: str,
    secret: str,
    config: Optional[dict[str, Any]] = None,
    scopes: Optional[str] = None,
    expires_at: Optional[datetime] = None,
    refresh_token: Optional[str] = None,
    actor_id: Optional[int] = None,
) -> IntegrationCredential:
    """Create or replace a provider credential.

    ``config`` is merged into the existing non-secret configuration so a
    publication ID or LinkedIn URN can be updated without resending a token.
    """
    if provider not in PROVIDERS:
        raise CredentialError("Unknown integration provider.")
    if not secret:
        raise CredentialError("Credential secret cannot be empty.")

    existing = _find(db, user_id, provider)
    merged_config = _parse_config(existing.config_json) if existing else {}
    for key, value in (config or {}).items():
        if value is None or value == "":
            continue
        merged_config[str(key)] = str(value)

    try:
        ciphertext, version = encryption_service.encrypt_secret(secret)
        encrypted_refresh = (
            encryption_service.encrypt_secret(refresh_token)[0]
            if refresh_token
            else None
        )
    except encryption_service.CredentialEncryptionError as exc:
        raise CredentialError("Credential vault is not configured.") from exc

    masked_hint = encryption_service.mask_secret(secret)
    if existing:
        existing.encrypted_secret = ciphertext
        existing.masked_hint = masked_hint
        existing.key_version = version
        existing.config_json = json.dumps(merged_config, sort_keys=True)
        existing.scopes = scopes or existing.scopes
        existing.expires_at = expires_at
        existing.refresh_token_encrypted = encrypted_refresh or existing.refresh_token_encrypted
        existing.status = "active"
        existing.updated_at = datetime.utcnow()
        credential = existing
    else:
        credential = IntegrationCredential(
            user_id=user_id,
            provider=provider,
            encrypted_secret=ciphertext,
            masked_hint=masked_hint,
            key_version=version,
            config_json=json.dumps(merged_config, sort_keys=True),
            scopes=scopes,
            expires_at=expires_at,
            refresh_token_encrypted=encrypted_refresh,
            status="active",
        )

    db.add(credential)
    audit_service.record(
        db,
        actor_id=actor_id or user_id,
        action="credential.updated",
        target_type="integration_credential",
        target_id=provider,
        metadata={"provider": provider},
    )
    db.commit()
    db.refresh(credential)
    return credential


def update_config(
    db: Session,
    *,
    user_id: int,
    provider: str,
    updates: dict[str, Any],
    actor_id: Optional[int] = None,
) -> IntegrationCredential | None:
    credential = _find(db, user_id, provider)
    if not credential:
        return None
    config = _parse_config(credential.config_json)
    for key, value in updates.items():
        if value is None or value == "":
            continue
        config[str(key)] = str(value)
    credential.config_json = json.dumps(config, sort_keys=True)
    credential.updated_at = datetime.utcnow()
    db.add(credential)
    audit_service.record(
        db,
        actor_id=actor_id or user_id,
        action="credential.config_updated",
        target_type="integration_credential",
        target_id=provider,
        metadata={"provider": provider, "keys": sorted(updates)},
    )
    db.commit()
    db.refresh(credential)
    return credential


def delete_credential(
    db: Session,
    *,
    user_id: int,
    provider: str,
    actor_id: Optional[int] = None,
) -> bool:
    credential = _find(db, user_id, provider)
    if not credential:
        return False
    db.delete(credential)
    audit_service.record(
        db,
        actor_id=actor_id or user_id,
        action="credential.deleted",
        target_type="integration_credential",
        target_id=provider,
        metadata={"provider": provider},
    )
    db.commit()
    return True


def resolve(
    db: Session,
    *,
    user_id: int,
    provider: str,
    actor_id: Optional[int] = None,
) -> ResolvedCredential:
    """Decrypt an active credential or raise a safe error."""
    if provider not in PROVIDERS:
        raise CredentialError("Unknown integration provider.")

    credential = _find(db, user_id, provider)
    if not credential or credential.status != "active":
        raise CredentialError(f"{provider} is not connected.")
    if credential.expires_at and credential.expires_at <= datetime.utcnow():
        raise CredentialError(f"{provider} credentials have expired. Reconnect the integration.")

    try:
        secret = encryption_service.decrypt_secret(
            credential.encrypted_secret,
            credential.key_version,
        )
    except encryption_service.CredentialDecryptionError as exc:
        logger.error(
            "Credential decryption failed for user %s provider %s",
            user_id,
            provider,
        )
        raise CredentialError(
            f"{provider} credentials could not be read. Reconnect the integration."
        ) from exc

    credential.last_used_at = datetime.utcnow()
    db.add(credential)
    audit_service.record(
        db,
        actor_id=actor_id or user_id,
        action="credential.accessed",
        target_type="integration_credential",
        target_id=provider,
        metadata={"provider": provider},
    )
    db.commit()

    config = _parse_config(credential.config_json)
    missing = [key for key in _REQUIRED_CONFIG[provider] if not config.get(key)]
    if missing:
        raise CredentialError(
            f"{provider} is missing required configuration: {', '.join(missing)}."
        )

    return ResolvedCredential(
        id=credential.id or 0,
        provider=provider,
        secret=secret,
        config=config,
        expires_at=credential.expires_at,
    )


def status_map(db: Session, user_id: int) -> dict[str, IntegrationStatus]:
    """Return safe connection status for every supported provider."""
    credentials = {
        credential.provider: credential
        for credential in db.exec(
            select(IntegrationCredential).where(
                IntegrationCredential.user_id == user_id
            )
        ).all()
    }

    result: dict[str, IntegrationStatus] = {}
    for provider in PROVIDERS:
        credential = credentials.get(provider)
        connected = False
        masked_hint = None
        last_updated = None

        if (
            credential
            and credential.status == "active"
            and (not credential.expires_at or credential.expires_at > datetime.utcnow())
        ):
            config = _parse_config(credential.config_json)
            has_config = all(config.get(key) for key in _REQUIRED_CONFIG[provider])
            connected = bool(credential.encrypted_secret and has_config)
            masked_hint = credential.masked_hint
            last_updated = credential.updated_at

        result[provider] = IntegrationStatus(
            provider=provider,
            connected=connected,
            masked_hint=masked_hint,
            last_updated=last_updated,
        )
    return result
