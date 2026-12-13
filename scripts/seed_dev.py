"""Create deterministic development data.

Usage:
    python scripts/seed_dev.py
"""

from __future__ import annotations

import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import select

from app.database import create_db_and_tables, get_session
from app.schemas.db_models import Blog, Transaction, User


def main() -> None:
    create_db_and_tables()

    job_id = str(uuid.uuid5(uuid.NAMESPACE_DNS, "authograph-demo-job"))

    with next(get_session()) as session:
        user = session.exec(select(User).where(User.email == "demo@example.com")).first()
        if not user:
            user = User(
                email="demo@example.com",
                full_name="Demo User",
                onboarding_completed=True,
                credits_left=3,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            print(f"Created user {user.email} (id={user.id})")
        else:
            print(f"User already exists: {user.email} (id={user.id})")

        blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
        if not blog:
            blog = Blog(
                job_id=job_id,
                user_id=user.id or 0,
                topic="A practical introduction to durable AI workflows",
                title="Durable AI Workflows: A Practical Introduction",
                tone="Professional",
                status="completed",
                plan_json="{}",
                evidence_json="[]",
                images_json="[]",
                thoughts_json="[]",
                intermediate_content="# Durable AI Workflows\n\nSeed content.",
                meta_description="A seed blog used for local development.",
                keywords="ai, workflows, reliability",
                updated_at=datetime.now(UTC).replace(tzinfo=None),
            )
            session.add(blog)
            session.commit()
            print(f"Created blog {blog.job_id}")
        else:
            print(f"Blog already exists: {blog.job_id}")

        txn = session.exec(
            select(Transaction).where(Transaction.razorpay_payment_id == "seed_payment_demo")
        ).first()
        if not txn:
            txn = Transaction(
                user_id=user.id or 0,
                plan="seed",
                amount=99900,
                credits_added=20,
                razorpay_order_id="seed_order_demo",
                razorpay_payment_id="seed_payment_demo",
            )
            session.add(txn)
            session.commit()
            print("Created seed transaction")
        else:
            print("Seed transaction already exists")

    print("Seed complete.")


if __name__ == "__main__":
    main()
