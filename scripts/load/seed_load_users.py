"""Create load-test users, credits, and access tokens.

The output file contains live bearer tokens. Keep it out of git and delete it
after the load test.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from uuid import uuid4

from sqlmodel import Session

from app.database import engine
from app.schemas.db_models import User
from app.services import session_service
from app.services.credit_service import credit_service


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--users", type=int, default=10)
    parser.add_argument("--credits", type=int, default=200)
    parser.add_argument("--output", default="load_tokens.json")
    args = parser.parse_args()

    tokens: list[dict[str, object]] = []
    with Session(engine) as session:
        for index in range(args.users):
            user = User(
                email=f"load-{uuid4().hex}@example.com",
                credits_left=0,
                onboarding_completed=True,
            )
            session.add(user)
            session.commit()
            session.refresh(user)
            credit_service.ensure_account(session, user.id or 0, commit=False)
            credit_service.adjust(
                session,
                user.id or 0,
                args.credits,
                actor_id=user.id or 0,
                reason="load test credits",
                commit=False,
            )
            auth_session, _refresh = session_service.create_session(
                session,
                user.id or 0,
                commit=False,
            )
            token = session_service.issue_access_token(
                user.id or 0,
                auth_session.id,
            )
            session.commit()
            tokens.append({"user_id": user.id, "token": token, "index": index})

    Path(args.output).write_text(json.dumps(tokens, indent=2))
    print(f"Wrote {len(tokens)} load-test tokens to {args.output}")


if __name__ == "__main__":
    main()
