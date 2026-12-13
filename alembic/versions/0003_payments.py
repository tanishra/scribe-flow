"""payments

Revision ID: 0003_payments
Revises: 0002_auth_unique
Create Date: 2026-12-13

"""

from typing import Sequence, Union

import sqlalchemy as sa
import sqlmodel
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003_payments"
down_revision: Union[str, None] = "0002_auth_unique"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _assert_no_duplicate_payments() -> None:
    rows = (
        op.get_bind()
        .execute(
            sa.text(
                'select "razorpay_payment_id" from "transaction" '
                'group by "razorpay_payment_id" having count(*) > 1'
            )
        )
        .fetchall()
    )
    if rows:
        raise RuntimeError(
            "Duplicate razorpay_payment_id values exist in transaction. "
            "Reconcile and remove duplicates before applying this migration."
        )


def upgrade() -> None:
    _assert_no_duplicate_payments()

    op.create_table(
        "payment_orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("plan", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column("currency", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("credits", sa.Integer(), nullable=False),
        sa.Column("provider_order_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("provider_payment_id", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("receipt", sqlmodel.sql.sqltypes.AutoString(), nullable=True),
        sa.Column("expires_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_payment_orders_user_id", "payment_orders", ["user_id"], unique=False
    )
    op.create_index(
        "ix_payment_orders_provider_order_id",
        "payment_orders",
        ["provider_order_id"],
        unique=True,
    )
    op.create_index(
        "ix_payment_orders_provider_payment_id",
        "payment_orders",
        ["provider_payment_id"],
        unique=False,
    )

    op.create_table(
        "payment_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider_event_id", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("event_type", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("payload_json", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("status", sqlmodel.sql.sqltypes.AutoString(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("processed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_payment_events_provider_event_id",
        "payment_events",
        ["provider_event_id"],
        unique=True,
    )

    op.create_index(
        "ix_transaction_razorpay_order_id",
        "transaction",
        ["razorpay_order_id"],
        unique=False,
    )
    op.create_index(
        "ix_transaction_razorpay_payment_id",
        "transaction",
        ["razorpay_payment_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_transaction_razorpay_payment_id", table_name="transaction")
    op.drop_index("ix_transaction_razorpay_order_id", table_name="transaction")

    op.drop_index("ix_payment_events_provider_event_id", table_name="payment_events")
    op.drop_table("payment_events")

    op.drop_index(
        "ix_payment_orders_provider_payment_id", table_name="payment_orders"
    )
    op.drop_index(
        "ix_payment_orders_provider_order_id", table_name="payment_orders"
    )
    op.drop_index("ix_payment_orders_user_id", table_name="payment_orders")
    op.drop_table("payment_orders")
