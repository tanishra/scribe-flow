"""credit ledger and holds

Revision ID: 0009_credit_ledger
Revises: 0008_job_events
Create Date: 2026-12-14

"""

from datetime import datetime
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0009_credit_ledger"
down_revision: Union[str, None] = "0008_job_events"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "credit_ledger",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("ref_type", sa.String(), nullable=True),
        sa.Column("ref_id", sa.String(), nullable=True),
        sa.Column("idempotency_key", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "idempotency_key",
            name="uq_credit_ledger_idempotency",
        ),
    )
    op.create_index("ix_credit_ledger_user_id", "credit_ledger", ["user_id"])
    op.create_index("ix_credit_ledger_reason", "credit_ledger", ["reason"])
    op.create_index(
        "ix_credit_ledger_user_created",
        "credit_ledger",
        ["user_id", "created_at"],
    )

    op.create_table(
        "credit_holds",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("captured_at", sa.DateTime(), nullable=True),
        sa.Column("released_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("job_id", name="uq_credit_holds_job_id"),
    )
    op.create_index("ix_credit_holds_user_id", "credit_holds", ["user_id"])
    op.create_index("ix_credit_holds_status", "credit_holds", ["status"])
    op.create_index(
        "ix_credit_holds_user_status",
        "credit_holds",
        ["user_id", "status"],
    )

    bind = op.get_bind()
    now = datetime.utcnow()

    user_table = sa.Table("user", sa.MetaData(), autoload_with=bind)
    ledger_table = sa.Table("credit_ledger", sa.MetaData(), autoload_with=bind)
    users = bind.execute(
        sa.select(user_table.c.id, user_table.c.credits_left)
    ).mappings().all()
    for user in users:
        bind.execute(
            ledger_table.insert().values(
                user_id=user["id"],
                delta=user["credits_left"] or 0,
                reason="opening_balance",
                ref_type="migration",
                ref_id="0009",
                idempotency_key=f"opening:{user['id']}",
                created_at=now,
            )
        )

    holds_table = sa.Table("credit_holds", sa.MetaData(), autoload_with=bind)
    jobs_table = sa.Table("jobs", sa.MetaData(), autoload_with=bind)
    blogs_table = sa.Table("blog", sa.MetaData(), autoload_with=bind)

    job_status_to_hold = {
        "queued": "held",
        "running": "held",
        "succeeded": "captured",
        "failed": "released",
        "timed_out": "released",
        "cancelled": "released",
        "dead_letter": "released",
    }
    seen_jobs: set[str] = set()

    jobs = bind.execute(
        sa.select(
            jobs_table.c.job_id,
            jobs_table.c.user_id,
            jobs_table.c.status,
        )
    ).mappings().all()
    for job in jobs:
        hold_status = job_status_to_hold.get(job["status"])
        if not hold_status:
            continue
        seen_jobs.add(job["job_id"])
        bind.execute(
            holds_table.insert().values(
                user_id=job["user_id"],
                job_id=job["job_id"],
                amount=1,
                status=hold_status,
                created_at=now,
                updated_at=now,
                captured_at=now if hold_status == "captured" else None,
                released_at=now if hold_status == "released" else None,
            )
        )

    blog_status_to_hold = {
        "queued": "held",
        "processing": "held",
        "completed": "captured",
        "failed": "released",
        "abandoned": "released",
    }
    blogs = bind.execute(
        sa.select(
            blogs_table.c.job_id,
            blogs_table.c.user_id,
            blogs_table.c.status,
        )
    ).mappings().all()
    for blog in blogs:
        if blog["job_id"] in seen_jobs:
            continue
        hold_status = blog_status_to_hold.get(blog["status"])
        if not hold_status:
            continue
        bind.execute(
            holds_table.insert().values(
                user_id=blog["user_id"],
                job_id=blog["job_id"],
                amount=1,
                status=hold_status,
                created_at=now,
                updated_at=now,
                captured_at=now if hold_status == "captured" else None,
                released_at=now if hold_status == "released" else None,
            )
        )


def downgrade() -> None:
    op.drop_index("ix_credit_holds_user_status", table_name="credit_holds")
    op.drop_index("ix_credit_holds_status", table_name="credit_holds")
    op.drop_index("ix_credit_holds_user_id", table_name="credit_holds")
    op.drop_table("credit_holds")

    op.drop_index("ix_credit_ledger_user_created", table_name="credit_ledger")
    op.drop_index("ix_credit_ledger_reason", table_name="credit_ledger")
    op.drop_index("ix_credit_ledger_user_id", table_name="credit_ledger")
    op.drop_table("credit_ledger")
