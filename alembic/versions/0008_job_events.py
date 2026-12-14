"""job events and cancellation request

Revision ID: 0008_job_events
Revises: 0007_jobs
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0008_job_events"
down_revision: Union[str, None] = "0007_jobs"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch_op:
        batch_op.add_column(
            sa.Column("cancel_requested_at", sa.DateTime(), nullable=True)
        )

    op.create_table(
        "job_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("type", sa.String(), nullable=False),
        sa.Column("payload_json", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", "seq", name="uq_job_events_job_id_seq"),
    )
    op.create_index(
        "ix_job_events_job_id_seq",
        "job_events",
        ["job_id", "seq"],
    )
    op.create_index(
        "ix_job_events_created_at",
        "job_events",
        ["created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_job_events_created_at", table_name="job_events")
    op.drop_index("ix_job_events_job_id_seq", table_name="job_events")
    op.drop_table("job_events")

    with op.batch_alter_table("jobs") as batch_op:
        batch_op.drop_column("cancel_requested_at")
