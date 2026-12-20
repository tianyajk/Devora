"""创建 Issue、PR 与 CI 运行记录表。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"

SCHEMA = "devflow"
TABLE_NAMES = ("issues", "pull_requests", "workflow_runs")


def _create_activity_table(table_name: str) -> None:
    op.create_table(
        table_name,
        sa.Column("repo_id", sa.BigInteger(), nullable=False),
        sa.Column("github_id", sa.BigInteger(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("author", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=True),
        sa.Column("meta", postgresql.JSONB(none_as_null=True), nullable=False),
        sa.Column("extra", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.PrimaryKeyConstraint("repo_id", "number", name=f"pk_{table_name}"),
        sa.ForeignKeyConstraint(
            ["repo_id"],
            [f"{SCHEMA}.repositories.id"],
            ondelete="CASCADE",
            name=f"fk_{table_name}_repo_id",
        ),
        sa.UniqueConstraint(
            "repo_id",
            "github_id",
            name=f"uq_{table_name}_repo_github_id",
        ),
        schema=SCHEMA,
    )
    op.create_index(
        f"ix_{table_name}_repo_updated_at",
        table_name,
        ["repo_id", "updated_at"],
        unique=False,
        schema=SCHEMA,
    )


def upgrade() -> None:
    for table_name in TABLE_NAMES:
        _create_activity_table(table_name)


def downgrade() -> None:
    for table_name in reversed(TABLE_NAMES):
        op.drop_index(
            f"ix_{table_name}_repo_updated_at",
            table_name=table_name,
            schema=SCHEMA,
        )
        op.drop_table(table_name, schema=SCHEMA)
