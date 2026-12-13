"""otp hardening

Revision ID: 0005_otp_hardening
Revises: 0004_blog_sharing
Create Date: 2026-12-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0005_otp_hardening"
down_revision: Union[str, None] = "0004_blog_sharing"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("otp") as batch_op:
        batch_op.add_column(
            sa.Column("attempts", sa.Integer(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("send_count", sa.Integer(), nullable=False, server_default="1")
        )
        batch_op.add_column(
            sa.Column(
                "window_started_at",
                sa.DateTime(),
                nullable=False,
                server_default=sa.func.now(),
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("otp") as batch_op:
        batch_op.drop_column("window_started_at")
        batch_op.drop_column("send_count")
        batch_op.drop_column("attempts")
