"""publication outbox and idempotency

Revision ID: 0014_publications
Revises: 0013_usage_evals
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0014_publications"
down_revision: Union[str, None] = "0013_usage_evals"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "publications",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("blog_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("platform", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        sa.Column("content_version", sa.String(), nullable=False),
        sa.Column("external_url", sa.String(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("max_attempts", sa.Integer(), nullable=False),
        sa.Column("last_error", sa.String(), nullable=True),
        sa.Column("response_json", sa.String(), nullable=True),
        sa.Column("scheduled_at", sa.DateTime(), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(), nullable=True),
        sa.Column("locked_at", sa.DateTime(), nullable=True),
        sa.Column("locked_by", sa.String(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.ForeignKeyConstraint(["blog_id"], ["blog.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_publications_idempotency"),
    )
    op.create_index("ix_publications_user_id", "publications", ["user_id"])
    op.create_index("ix_publications_blog_id", "publications", ["blog_id"])
    op.create_index("ix_publications_job_id", "publications", ["job_id"])
    op.create_index("ix_publications_platform", "publications", ["platform"])
    op.create_index("ix_publications_status", "publications", ["status"])
    op.create_index(
        "ix_publications_job_platform",
        "publications",
        ["job_id", "platform"],
    )
    op.create_index(
        "ix_publications_status_next",
        "publications",
        ["status", "next_attempt_at"],
    )
    op.create_index(
        "ix_publications_user_created",
        "publications",
        ["user_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_publications_user_created", table_name="publications")
    op.drop_index("ix_publications_status_next", table_name="publications")
    op.drop_index("ix_publications_job_platform", table_name="publications")
    op.drop_index("ix_publications_status", table_name="publications")
    op.drop_index("ix_publications_platform", table_name="publications")
    op.drop_index("ix_publications_job_id", table_name="publications")
    op.drop_index("ix_publications_blog_id", table_name="publications")
    op.drop_index("ix_publications_user_id", table_name="publications")
    op.drop_table("publications")
