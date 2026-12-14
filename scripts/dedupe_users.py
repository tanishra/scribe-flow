"""Report or merge duplicate users before adding unique constraints.

Run this before applying the ``0002_auth_unique`` migration if the database
already has duplicate emails or Google IDs.

Usage:
    python scripts/dedupe_users.py           # dry run
    python scripts/dedupe_users.py --apply   # merge duplicates
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, inspect, text
from sqlmodel import select

from app.database import get_session
from app.schemas.db_models import User

MERGE_FIELDS = (
    "full_name",
    "gender",
    "profession",
    "source",
    "bio",
    "profile_image",
    "google_id",
)

# These columns existed before the Week 5 vault migration. They are copied with
# raw SQL so this pre-Week-1 script still works against the old schema without
# the current ORM model exposing secret fields.
LEGACY_CREDENTIAL_FIELDS = (
    "devto_api_key",
    "hashnode_api_key",
    "hashnode_publication_id",
    "medium_token",
    "linkedin_access_token",
    "linkedin_urn",
)


def _merge_legacy_credentials(session, keeper_id: int, duplicate_id: int) -> None:
    bind = session.connection()
    columns = {column["name"] for column in inspect(bind).get_columns("user")}
    for column in LEGACY_CREDENTIAL_FIELDS:
        if column not in columns:
            continue
        bind.execute(
            text(
                f'UPDATE "user" SET {column} = COALESCE('  # nosec B608
                f'{column}, (SELECT {column} FROM "user" WHERE id = :duplicate)) '
                "WHERE id = :keeper"
            ),
            {"duplicate": duplicate_id, "keeper": keeper_id},
        )


def _duplicate_values(session, field: str) -> list[str]:
    column = getattr(User, field)
    return list(
        session.exec(
            select(column)
            .where(column.is_not(None))
            .group_by(column)
            .having(func.count(User.id) > 1)
        ).all()
    )


def _move_owned_rows(
    session,
    keeper_id: int,
    duplicate_id: int,
    table: str,
) -> None:
    bind = session.connection()
    if table not in inspect(bind).get_table_names():
        return
    bind.execute(
        text(  # nosec B608 - table names come from a fixed allowlist
            f'UPDATE "{table}" SET user_id = :keeper '  # nosec B608
            "WHERE user_id = :duplicate"
        ),
        {"keeper": keeper_id, "duplicate": duplicate_id},
    )


def _merge_users(session, keeper: User, duplicate: User) -> None:
    keeper_id = keeper.id or 0
    duplicate_id = duplicate.id or 0
    _move_owned_rows(session, keeper_id, duplicate_id, "blog")
    _move_owned_rows(session, keeper_id, duplicate_id, "transaction")

    keeper.credits_left += duplicate.credits_left
    keeper.is_admin = keeper.is_admin or duplicate.is_admin
    keeper.is_active = keeper.is_active or duplicate.is_active
    keeper.is_premium = keeper.is_premium or duplicate.is_premium
    keeper.onboarding_completed = keeper.onboarding_completed or duplicate.onboarding_completed

    for field in MERGE_FIELDS:
        if not getattr(keeper, field) and getattr(duplicate, field):
            setattr(keeper, field, getattr(duplicate, field))

    _merge_legacy_credentials(session, keeper_id, duplicate_id)
    session.add(keeper)
    session.delete(duplicate)


def _process_field(session, field: str, apply: bool) -> int:
    duplicates = _duplicate_values(session, field)
    if not duplicates:
        return 0

    print(f"\nDuplicate {field} values: {len(duplicates)}")
    for value in duplicates:
        column = getattr(User, field)
        users = list(
            session.exec(select(User).where(column == value).order_by(User.id)).all()
        )
        keeper, duplicates_to_merge = users[0], users[1:]
        print(
            f"  {field}={value!r}: keep id={keeper.id}, "
            f"merge ids={[user.id for user in duplicates_to_merge]}"
        )
        if apply:
            for duplicate in duplicates_to_merge:
                _merge_users(session, keeper, duplicate)
    return len(duplicates)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Merge duplicates instead of only reporting them.",
    )
    args = parser.parse_args()

    with next(get_session()) as session:
        email_groups = _process_field(session, "email", args.apply)
        google_groups = _process_field(session, "google_id", args.apply)
        if args.apply and (email_groups or google_groups):
            session.commit()
            print("\nMerged duplicates and committed.")
        elif not email_groups and not google_groups:
            print("No duplicate users found.")
        else:
            print("\nDry run only. Re-run with --apply to merge.")


if __name__ == "__main__":
    main()
