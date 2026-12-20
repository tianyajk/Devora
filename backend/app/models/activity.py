"""Issue、PR 与 CI 运行记录的数据模型。"""

from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKeyConstraint,
    Index,
    PrimaryKeyConstraint,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.db.base import Base


class ActivityMixin:
    """三种仓库活动记录共用的字段、约束与索引。"""

    @declared_attr.directive
    def __table_args__(cls) -> tuple[Any, ...]:
        table_name = cls.__tablename__
        return (
            PrimaryKeyConstraint("repo_id", "number", name=f"pk_{table_name}"),
            ForeignKeyConstraint(
                ["repo_id"],
                ["devflow.repositories.id"],
                ondelete="CASCADE",
                name=f"fk_{table_name}_repo_id",
            ),
            UniqueConstraint(
                "repo_id",
                "github_id",
                name=f"uq_{table_name}_repo_github_id",
            ),
            Index(
                f"ix_{table_name}_repo_updated_at",
                "repo_id",
                "updated_at",
            ),
        )

    repo_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    github_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(Text, nullable=False)
    author: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    # none_as_null=True 确保 Python None 存为 SQL NULL，而不是 JSON 'null'。
    meta: Mapped[dict[str, Any]] = mapped_column(JSONB(none_as_null=True), nullable=False)
    extra: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True), nullable=True)


class Issue(ActivityMixin, Base):
    """GitHub Issue 记录。"""

    __tablename__ = "issues"


class PullRequest(ActivityMixin, Base):
    """GitHub Pull Request 记录。"""

    __tablename__ = "pull_requests"


class WorkflowRun(ActivityMixin, Base):
    """GitHub Actions CI 运行记录，number 使用稳定的 run id。"""

    __tablename__ = "workflow_runs"
