"""按仓库、类型和条目保存每次成功分析，不存提示词或原始日志。"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "analyses",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column(
            "repo_id",
            sa.BigInteger(),
            sa.ForeignKey("devflow.repositories.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.Text(), nullable=False),
        sa.Column("number", sa.BigInteger(), nullable=False),
        sa.Column("source_hash", sa.Text(), nullable=False),
        sa.Column("result", JSONB(), nullable=False),
        sa.Column("warnings", JSONB(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("total_tokens", sa.Integer()),
        sa.Column("elapsed_ms", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        schema="devflow",
    )
    op.create_index(
        "ix_analyses_target", "analyses", ["repo_id", "kind", "number", "id"], schema="devflow"
    )


def downgrade() -> None:
    op.drop_table("analyses", schema="devflow")
