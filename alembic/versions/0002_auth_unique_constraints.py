"""auth unique constraints

Revision ID: 0002_auth_unique
Revises: ff8ac0de2814
Create Date: 2026-12-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002_auth_unique"
down_revision: Union[str, None] = "ff8ac0de2814"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _assert_no_duplicates(field: str) -> None:
    rows = (
        op.get_bind()
        .execute(
            sa.text(
                f'select "{field}" from "user" '
                f'where "{field}" is not null '
                f'group by "{field}" having count(*) > 1'
            )
        )
        .fetchall()
    )
    if rows:
        raise RuntimeError(
            f"Duplicate {field} values exist. Run scripts/dedupe_users.py --apply "
            "before applying this migration."
        )


def upgrade() -> None:
    _assert_no_duplicates("email")
    _assert_no_duplicates("google_id")

    op.drop_index("ix_user_email", table_name="user")
    op.drop_index("ix_user_google_id", table_name="user")
    op.create_index("ix_user_email", "user", ["email"], unique=True)
    op.create_index("ix_user_google_id", "user", ["google_id"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_user_google_id", table_name="user")
    op.drop_index("ix_user_email", table_name="user")
    op.create_index("ix_user_email", "user", ["email"], unique=False)
    op.create_index("ix_user_google_id", "user", ["google_id"], unique=False)
