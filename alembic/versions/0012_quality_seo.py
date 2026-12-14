"""blog quality, slug, and SEO metadata

Revision ID: 0012_quality_seo
Revises: 0011_security_cleanup
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0012_quality_seo"
down_revision: Union[str, None] = "0011_security_cleanup"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("blog", sa.Column("slug", sa.String(), nullable=True))
    op.add_column("blog", sa.Column("seo_json", sa.String(), nullable=True))
    op.add_column("blog", sa.Column("quality_json", sa.String(), nullable=True))
    op.create_index("ix_blog_slug", "blog", ["slug"])


def downgrade() -> None:
    op.drop_index("ix_blog_slug", table_name="blog")
    op.drop_column("blog", "quality_json")
    op.drop_column("blog", "seo_json")
    op.drop_column("blog", "slug")
