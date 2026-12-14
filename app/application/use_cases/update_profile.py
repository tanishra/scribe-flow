"""UpdateProfile use case."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Awaitable, Callable

from sqlmodel import Session

from ...schemas.db_models import User
from ...services import credential_service
from ...services.logging_service import logger

_SECRET_FIELDS = {
    "devto_api_key": "devto",
    "hashnode_api_key": "hashnode",
    "medium_token": "medium",
    "linkedin_access_token": "linkedin",
}

_CONFIG_FIELDS = {
    "hashnode_publication_id": ("hashnode", "publication_id"),
    "linkedin_urn": ("linkedin", "urn"),
}


class UpdateProfile:
    def __init__(
        self,
        session: Session,
        user: User,
        fetch_linkedin_urn: Callable[[str], Awaitable[str]],
    ) -> None:
        self.session = session
        self.user = user
        self.fetch_linkedin_urn = fetch_linkedin_urn

    async def execute(self, update_data: dict[str, Any]) -> User:
        update_data = dict(update_data)
        credential_updates = {
            key: update_data.pop(key)
            for key in list(update_data)
            if key in _SECRET_FIELDS or key in _CONFIG_FIELDS
        }

        new_li_token = credential_updates.get("linkedin_access_token")
        if new_li_token and not credential_updates.get("linkedin_urn"):
            try:
                credential_updates["linkedin_urn"] = (
                    await self.fetch_linkedin_urn(new_li_token)
                )
            except Exception as exc:
                logger.error("Failed to auto-fetch LinkedIn URN: %s", exc)

        for key, value in update_data.items():
            setattr(self.user, key, value)

        self.user.updated_at = datetime.utcnow()
        self.session.add(self.user)
        self.session.commit()
        self.session.refresh(self.user)

        for secret_field, provider in _SECRET_FIELDS.items():
            if secret_field not in credential_updates:
                continue
            secret = credential_updates[secret_field]
            if not secret:
                credential_service.delete_credential(
                    self.session,
                    user_id=self.user.id or 0,
                    provider=provider,
                    actor_id=self.user.id,
                )
                continue

            config = {}
            for config_field, (config_provider, config_key) in _CONFIG_FIELDS.items():
                if config_provider != provider:
                    continue
                value = credential_updates.get(config_field)
                if value:
                    config[config_key] = value
            credential_service.set_credential(
                self.session,
                user_id=self.user.id or 0,
                provider=provider,
                secret=secret,
                config=config,
                actor_id=self.user.id,
            )

        for config_field, (provider, config_key) in _CONFIG_FIELDS.items():
            secret_field = next(
                (
                    field
                    for field, provider_name in _SECRET_FIELDS.items()
                    if provider_name == provider
                ),
                None,
            )
            if config_field not in credential_updates or (
                secret_field and secret_field in credential_updates
            ):
                continue
            value = credential_updates[config_field]
            if value:
                credential_service.update_config(
                    self.session,
                    user_id=self.user.id or 0,
                    provider=provider,
                    updates={config_key: value},
                    actor_id=self.user.id,
                )

        return self.user
