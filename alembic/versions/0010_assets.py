"""asset metadata

Revision ID: 0010_assets
Revises: 0009_credit_ledger
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0010_assets"
down_revision: Union[str, None] = "0009_credit_ledger"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "assets",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("filename", sa.String(), nullable=False),
        sa.Column("object_key", sa.String(), nullable=False),
        sa.Column("content_type", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("checksum", sa.String(), nullable=False),
        sa.Column("visibility", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("object_key", name="uq_assets_object_key"),
    )
    op.create_index("ix_assets_user_id", "assets", ["user_id"])
    op.create_index("ix_assets_job_id", "assets", ["job_id"])
    op.create_index("ix_assets_kind", "assets", ["kind"])
    op.create_index("ix_assets_visibility", "assets", ["visibility"])
    op.create_index("ix_assets_job_kind", "assets", ["job_id", "kind"])
    op.create_index(
        "ix_assets_user_created",
        "assets",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_assets_user_created", table_name="assets")
    op.drop_index("ix_assets_job_kind", table_name="assets")
    op.drop_index("ix_assets_visibility", table_name="assets")
    op.drop_index("ix_assets_kind", table_name="assets")
    op.drop_index("ix_assets_job_id", table_name="assets")
    op.drop_index("ix_assets_user_id", table_name="assets")
    op.drop_table("assets")
