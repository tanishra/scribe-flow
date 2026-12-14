"""drop password hash and add query indexes

Revision ID: 0011_security_cleanup
Revises: 0010_assets
Create Date: 2026-12-14

"""

from typing import Sequence, Union

from alembic import op

revision: str = "0011_security_cleanup"
down_revision: Union[str, None] = "0010_assets"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column("user", "password_hash")
    op.create_index("ix_blog_created_at", "blog", ["created_at"])
    op.create_index("ix_blog_status", "blog", ["status"])


def downgrade() -> None:
    op.drop_index("ix_blog_status", table_name="blog")
    op.drop_index("ix_blog_created_at", table_name="blog")
    import sqlalchemy as sa

    op.add_column(
        "user",
        sa.Column("password_hash", sa.String(), nullable=True),
    )
