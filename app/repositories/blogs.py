"""Blog aggregate repository."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Optional

from sqlalchemy import func
from sqlmodel import select

from ..schemas.db_models import Blog, User
from .base import Repository


class BlogRepository(Repository):
    def get(self, job_id: str, *, for_update: bool = False) -> Blog | None:
        statement = select(Blog).where(Blog.job_id == job_id)
        if for_update:
            statement = statement.with_for_update()
        return self.session.exec(statement).first()

    def add(self, blog: Blog) -> Blog:
        self.session.add(blog)
        return blog

    def delete(self, blog: Blog) -> None:
        self.session.delete(blog)

    def list_for_user(
        self,
        user_id: int,
        *,
        limit: Optional[int] = None,
        offset: int = 0,
    ) -> list[Blog]:
        statement = (
            select(Blog)
            .where(Blog.user_id == user_id)
            .order_by(Blog.created_at.desc())
            .offset(offset)
        )
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.exec(statement).all())

    def list_all(self, *, limit: Optional[int] = None) -> list[Blog]:
        statement = select(Blog)
        if limit is not None:
            statement = statement.limit(limit)
        return list(self.session.exec(statement).all())

    def list_recent_completed(
        self,
        *,
        limit: int = 10,
        since: Optional[datetime] = None,
    ) -> list[Blog]:
        statement = select(Blog).where(Blog.status == "completed")
        if since is not None:
            statement = statement.where(Blog.created_at >= since)
        return list(
            self.session.exec(
                statement.order_by(Blog.created_at.desc()).limit(limit)
            ).all()
        )

    def list_old_drafts(
        self,
        cutoff: datetime,
        statuses: tuple[str, ...] = ("failed", "abandoned"),
    ) -> list[Blog]:
        return list(
            self.session.exec(
                select(Blog).where(
                    Blog.updated_at < cutoff,
                    Blog.status.in_(statuses),
                )
            ).all()
        )

    def list_with_users(self) -> list[tuple[Blog, str | None, str | None]]:
        rows = self.session.exec(
            select(Blog, User.full_name, User.email)
            .join(User, Blog.user_id == User.id)
            .order_by(Blog.created_at.desc())
        ).all()
        return [(blog, name, email) for blog, name, email in rows]

    def count(self) -> int:
        return int(self.session.exec(select(func.count(Blog.id))).one() or 0)

    def count_by_status(self, status: str) -> int:
        return int(
            self.session.exec(
                select(func.count(Blog.id)).where(Blog.status == status)
            ).one()
            or 0
        )

    def count_published(self, field: str) -> int:
        column = getattr(Blog, field)
        return int(
            self.session.exec(
                select(func.count(Blog.id)).where(column.is_not(None))
            ).one()
            or 0
        )

    def job_ids(self) -> set[str]:
        return set(self.session.exec(select(Blog.job_id)).all())

    def snapshot(self) -> list[dict[str, Any]]:
        return [
            {
                "job_id": blog.job_id,
                "user_id": blog.user_id,
                "status": blog.status,
            }
            for blog in self.list_all()
        ]
