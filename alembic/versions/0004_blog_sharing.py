"""blog sharing

Revision ID: 0004_blog_sharing
Revises: 0003_payments
Create Date: 2026-12-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0004_blog_sharing"
down_revision: Union[str, None] = "0003_payments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("blog") as batch_op:
        batch_op.add_column(
            sa.Column(
                "is_public",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            )
        )
        batch_op.add_column(sa.Column("shared_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("blog") as batch_op:
        batch_op.drop_column("shared_at")
        batch_op.drop_column("is_public")
