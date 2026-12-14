"""usage events and eval runs

Revision ID: 0013_usage_evals
Revises: 0012_quality_seo
Create Date: 2026-12-14

"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

revision: str = "0013_usage_evals"
down_revision: Union[str, None] = "0012_quality_seo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "usage_events",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("job_id", sa.String(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("operation", sa.String(), nullable=False),
        sa.Column("plan", sa.String(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=False),
        sa.Column("output_tokens", sa.Integer(), nullable=False),
        sa.Column("image_count", sa.Integer(), nullable=False),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=False),
        sa.Column("variant", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_usage_events_job_id", "usage_events", ["job_id"])
    op.create_index("ix_usage_events_user_id", "usage_events", ["user_id"])
    op.create_index("ix_usage_events_variant", "usage_events", ["variant"])
    op.create_index("ix_usage_events_plan", "usage_events", ["plan"])
    op.create_index(
        "ix_usage_events_user_created",
        "usage_events",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_usage_events_job_operation",
        "usage_events",
        ["job_id", "operation"],
    )

    op.create_table(
        "eval_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_id", sa.String(), nullable=False),
        sa.Column("topic_id", sa.String(), nullable=False),
        sa.Column("mode", sa.String(), nullable=False),
        sa.Column("prompt_version", sa.String(), nullable=False),
        sa.Column("model", sa.String(), nullable=False),
        sa.Column("variant", sa.String(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("metrics_json", sa.String(), nullable=False),
        sa.Column("judge_score", sa.Float(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("cost_usd", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_eval_runs_run_id", "eval_runs", ["run_id"])
    op.create_index("ix_eval_runs_topic_id", "eval_runs", ["topic_id"])
    op.create_index("ix_eval_runs_run_topic", "eval_runs", ["run_id", "topic_id"])
    op.create_index("ix_eval_runs_created", "eval_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_eval_runs_created", table_name="eval_runs")
    op.drop_index("ix_eval_runs_run_topic", table_name="eval_runs")
    op.drop_index("ix_eval_runs_topic_id", table_name="eval_runs")
    op.drop_index("ix_eval_runs_run_id", table_name="eval_runs")
    op.drop_table("eval_runs")

    op.drop_index("ix_usage_events_job_operation", table_name="usage_events")
    op.drop_index("ix_usage_events_user_created", table_name="usage_events")
    op.drop_index("ix_usage_events_plan", table_name="usage_events")
    op.drop_index("ix_usage_events_variant", table_name="usage_events")
    op.drop_index("ix_usage_events_user_id", table_name="usage_events")
    op.drop_index("ix_usage_events_job_id", table_name="usage_events")
    op.drop_table("usage_events")
