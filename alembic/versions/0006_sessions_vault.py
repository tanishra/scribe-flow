"""sessions, credential vault, and audit log

Revision ID: 0006_sessions_vault
Revises: 0005_otp_hardening
Create Date: 2026-12-13

"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

from app.services import encryption_service

revision: str = "0006_sessions_vault"
down_revision: Union[str, None] = "0005_otp_hardening"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_CREDENTIAL_COLUMNS = {
    "devto": ("devto_api_key", ()),
    "hashnode": (
        "hashnode_api_key",
        (("hashnode_publication_id", "publication_id"),),
    ),
    "medium": ("medium_token", ()),
    "linkedin": ("linkedin_access_token", (("linkedin_urn", "urn"),)),
}


def upgrade() -> None:
    op.create_table(
        "sessions",
        sa.Column("id", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("refresh_token_hash", sa.String(), nullable=False),
        sa.Column("user_agent", sa.String(), nullable=True),
        sa.Column("ip", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sessions_user_id", "sessions", ["user_id"])
    op.create_index(
        "ix_sessions_refresh_token_hash",
        "sessions",
        ["refresh_token_hash"],
        unique=True,
    )

    op.create_table(
        "integration_credentials",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("encrypted_secret", sa.String(), nullable=False),
        sa.Column("masked_hint", sa.String(), nullable=True),
        sa.Column("key_version", sa.String(), nullable=False),
        sa.Column("scopes", sa.String(), nullable=True),
        sa.Column("config_json", sa.String(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("refresh_token_encrypted", sa.String(), nullable=True),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "provider",
            name="uq_integration_credentials_user_provider",
        ),
    )
    op.create_index(
        "ix_integration_credentials_user_id",
        "integration_credentials",
        ["user_id"],
    )
    op.create_index(
        "ix_integration_credentials_provider",
        "integration_credentials",
        ["provider"],
    )

    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target_type", sa.String(), nullable=True),
        sa.Column("target_id", sa.String(), nullable=True),
        sa.Column("metadata_json", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["actor_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_log_actor_id", "audit_log", ["actor_id"])
    op.create_index("ix_audit_log_action", "audit_log", ["action"])

    bind = op.get_bind()
    user_table = sa.Table("user", sa.MetaData(), autoload_with=bind)
    available = set(user_table.c.keys())
    secret_columns = [
        column
        for column, _ in _CREDENTIAL_COLUMNS.values()
        if column in available
    ]
    migration_columns = list(secret_columns)
    for _, config_columns in _CREDENTIAL_COLUMNS.values():
        migration_columns.extend(
            column for column, _ in config_columns if column in available
        )
    migration_columns = list(dict.fromkeys(migration_columns))

    if secret_columns:
        rows = (
            bind.execute(
                sa.select(
                    user_table.c.id,
                    *[user_table.c[col] for col in migration_columns],
                )
            )
            .mappings()
            .all()
        )
        if any(row[col] for row in rows for col in secret_columns):
            credential_table = sa.Table(
                "integration_credentials",
                sa.MetaData(),
                autoload_with=bind,
            )
            now = datetime.utcnow()
            for row in rows:
                for provider, (secret_column, config_columns) in _CREDENTIAL_COLUMNS.items():
                    if secret_column not in available:
                        continue
                    stored = row[secret_column]
                    if not stored:
                        continue
                    try:
                        plaintext = encryption_service.decrypt_legacy(stored)
                    except encryption_service.CredentialDecryptionError as exc:
                        raise RuntimeError(
                            f"Cannot decrypt legacy {secret_column} for the credential "
                            "migration. Restore the original ENCRYPTION_KEY before upgrading."
                        ) from exc

                    ciphertext, version = encryption_service.encrypt_secret(plaintext)
                    config = {
                        config_key: row[column]
                        for column, config_key in config_columns
                        if column in available and row.get(column)
                    }
                    bind.execute(
                        credential_table.insert().values(
                            user_id=row["id"],
                            provider=provider,
                            encrypted_secret=ciphertext,
                            masked_hint=encryption_service.mask_secret(plaintext),
                            key_version=version,
                            config_json=json.dumps(config, sort_keys=True),
                            status="active",
                            created_at=now,
                            updated_at=now,
                        )
                    )

    with op.batch_alter_table("user") as batch_op:
        for column in (
            "devto_api_key",
            "hashnode_api_key",
            "hashnode_publication_id",
            "medium_token",
            "linkedin_access_token",
            "linkedin_urn",
        ):
            if column in available:
                batch_op.drop_column(column)


def downgrade() -> None:
    with op.batch_alter_table("user") as batch_op:
        batch_op.add_column(sa.Column("devto_api_key", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("hashnode_api_key", sa.String(), nullable=True))
        batch_op.add_column(
            sa.Column("hashnode_publication_id", sa.String(), nullable=True)
        )
        batch_op.add_column(sa.Column("medium_token", sa.String(), nullable=True))
        batch_op.add_column(
            sa.Column("linkedin_access_token", sa.String(), nullable=True)
        )
        batch_op.add_column(sa.Column("linkedin_urn", sa.String(), nullable=True))

    op.drop_index("ix_audit_log_action", table_name="audit_log")
    op.drop_index("ix_audit_log_actor_id", table_name="audit_log")
    op.drop_table("audit_log")

    op.drop_index(
        "ix_integration_credentials_provider",
        table_name="integration_credentials",
    )
    op.drop_index(
        "ix_integration_credentials_user_id",
        table_name="integration_credentials",
    )
    op.drop_table("integration_credentials")

    op.drop_index("ix_sessions_refresh_token_hash", table_name="sessions")
    op.drop_index("ix_sessions_user_id", table_name="sessions")
    op.drop_table("sessions")
