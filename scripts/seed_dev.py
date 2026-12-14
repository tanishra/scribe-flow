"""Create deterministic local demo data for screenshots and manual testing.

Usage:
    python scripts/seed_dev.py
"""

from __future__ import annotations

import json
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlmodel import select

from app.database import create_db_and_tables, get_session
from app.schemas.db_models import (
    Blog,
    CreditHold,
    PaymentOrder,
    Transaction,
    User,
)
from app.services import storage_service
from app.services.credit_service import credit_service

PRIMARY_JOB = str(uuid.uuid5(uuid.NAMESPACE_DNS, "authograph-demo-job"))
SECOND_JOB = str(uuid.uuid5(uuid.NAMESPACE_DNS, "authograph-demo-outbox"))

PRIMARY_CONTENT = """# Durable AI Workflows: A Practical Introduction

Modern AI products are not judged by a single impressive demo. They are judged by what happens when a worker restarts, a provider rate-limits, a user retries a request, or a payment webhook arrives twice. This article walks through the reliability layer behind a production-style content pipeline.

## Start with durable work, not background tasks

A background task lives inside one process. If that process crashes, the work disappears. A durable job is written to the database first, then placed on a queue. The worker claims it with a heartbeat and a timeout, and a reaper recovers jobs whose worker goes silent.

```text
API -> jobs table -> Redis/Arq -> worker -> events table -> SSE
```

That gives the system three useful properties:

- The API can accept work without blocking on an LLM.
- A worker can resume after a deploy or crash.
- Any API instance can stream progress from the shared event log.

## Make every paid or publishable action idempotent

A user clicking twice should not create two jobs or two posts. An idempotency key is a stable fingerprint of the intent, such as the user, platform, and content version. The first request inserts a row with a unique key. Later requests return the existing result instead of calling the provider again.

This matters even more when a network timeout is ambiguous. The server may not know whether the provider accepted the request. Persisting an outbox row and a content version lets the retry path make a safe decision instead of blindly repeating an expensive call.

## Keep money in an append-only ledger

A mutable credit counter is easy to start with and painful to audit. A ledger records every hold, capture, release, grant, and adjustment with an idempotency key. The visible balance is a read model. Reconciliation compares the cache, the ledger, jobs, holds, and payment transactions.

> If a balance cannot be reconstructed from history, it is not a production balance.

## Observe the system end to end

Structured logs connect a request to a job and a user. OpenTelemetry traces cross the API, queue, worker, and database. Prometheus metrics turn SLOs into alerts, not just dashboards.

| Signal | Question it answers |
|---|---|
| Logs | What happened for this request or job? |
| Traces | Where did the time go across services? |
| Metrics | Is the system healthy right now? |
| Evals | Is the generated content still good? |

## Ship with guardrails

Security and quality belong in the same pipeline as features. Validate ownership on every content route, sanitize rendered HTML, encrypt provider credentials, gate publishing on moderation and citations, and run automated evals before changing prompts.

The result is not just a demo that can write a blog. It is a content system that can survive real users, real retries, and real failures.
"""

SECOND_CONTENT = """# Designing an Idempotent Publishing Outbox

Publishing to an external platform is a distributed write. The platform may succeed while the response is lost. An outbox row with a unique idempotency key, retry backoff, dead-letter state, and an explicit retry endpoint keeps that write observable and safe.

## What the outbox stores

- the owner, job, platform, and content version
- the external URL and provider response
- attempts, last error, and next attempt time
- a lock so two workers cannot publish the same version

## The retry loop

A failed publish moves to `retrying` with exponential backoff. Once attempts are exhausted it moves to `dead_letter`, where the user can inspect the error and retry explicitly. Scheduled publishing uses the same row and the same worker path.

This pattern is portable: the same idea works for emails, webhooks, exports, and payment reconciliation.
"""


def _upsert_blog(session, user: User, job_id: str, topic: str, title: str, content: str, slug: str) -> None:
    storage_service.write_blog(user.id or 0, job_id, content)
    blog = session.exec(select(Blog).where(Blog.job_id == job_id)).first()
    now = datetime.now(UTC).replace(tzinfo=None)
    seo = {
        "meta_description": f"A practical guide to {topic.lower()}.",
        "keywords": "ai, reliability, architecture",
        "slug": slug,
        "schema_markup": {
            "@context": "https://schema.org",
            "@type": "Article",
            "headline": title,
            "author": {"@type": "Person", "name": "Demo Author"},
        },
    }
    quality = {
        "mode": "closed_book",
        "originality": 0.0,
        "word_count": len(content.split()),
    }
    if not blog:
        blog = Blog(
            job_id=job_id,
            user_id=user.id or 0,
            topic=topic,
            title=title,
            tone="Professional",
            status="completed",
            plan_json="{}",
            evidence_json="[]",
            images_json="[]",
            thoughts_json="[]",
            intermediate_content=content,
            meta_description=seo["meta_description"],
            keywords=seo["keywords"],
            slug=slug,
            seo_json=json.dumps(seo),
            quality_json=json.dumps(quality),
            updated_at=now,
        )
        session.add(blog)
    else:
        blog.title = title
        blog.status = "completed"
        blog.intermediate_content = content
        blog.meta_description = seo["meta_description"]
        blog.keywords = seo["keywords"]
        blog.slug = slug
        blog.seo_json = json.dumps(seo)
        blog.quality_json = json.dumps(quality)
        blog.updated_at = now
        session.add(blog)
    session.commit()

    hold = session.exec(select(CreditHold).where(CreditHold.job_id == job_id)).first()
    if not hold:
        session.add(
            CreditHold(
                user_id=user.id or 0,
                job_id=job_id,
                amount=1,
                status="captured",
                captured_at=now,
            )
        )
        session.commit()
    elif hold.status != "captured":
        hold.status = "captured"
        hold.captured_at = now
        session.add(hold)
        session.commit()


def main() -> None:
    create_db_and_tables()

    with next(get_session()) as session:
        user = session.exec(select(User).where(User.email == "demo@example.com")).first()
        if not user:
            user = User(
                email="demo@example.com",
                full_name="Demo Author",
                profession="Product Engineer",
                onboarding_completed=True,
                credits_left=3,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            print(f"Created user {user.email} (id={user.id})")
        else:
            user.full_name = user.full_name or "Demo Author"
            user.onboarding_completed = True
            session.add(user)
            session.commit()
            print(f"User already exists: {user.email} (id={user.id})")

        credit_service.ensure_account(session, user.id or 0, commit=True)

        _upsert_blog(
            session,
            user,
            PRIMARY_JOB,
            "A practical introduction to durable AI workflows",
            "Durable AI Workflows: A Practical Introduction",
            PRIMARY_CONTENT,
            "durable-ai-workflows",
        )
        _upsert_blog(
            session,
            user,
            SECOND_JOB,
            "Designing an idempotent publishing outbox",
            "Designing an Idempotent Publishing Outbox",
            SECOND_CONTENT,
            "idempotent-publishing-outbox",
        )

        order = session.exec(
            select(PaymentOrder).where(
                PaymentOrder.provider_order_id == "seed_order_demo"
            )
        ).first()
        if not order:
            session.add(
                PaymentOrder(
                    user_id=user.id or 0,
                    plan="seed",
                    amount=99900,
                    currency="INR",
                    credits=20,
                    provider_order_id="seed_order_demo",
                    provider_payment_id="seed_payment_demo",
                    status="paid",
                    receipt="seed_receipt_demo",
                )
            )
            session.commit()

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
            credit_service.grant(
                session,
                user.id or 0,
                20,
                reason="payment",
                ref_type="payment_order",
                ref_id="seed_order_demo",
                idempotency_key="payment:seed_payment_demo",
                commit=False,
            )
            session.add(txn)
            session.commit()
            print("Created seed transaction")
        else:
            print("Seed transaction already exists")

    print("Seed complete.")


if __name__ == "__main__":
    main()
