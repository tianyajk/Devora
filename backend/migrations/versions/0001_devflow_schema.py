"""建立应用独立的命名空间，第一阶段没有业务表。"""

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None


def upgrade() -> None:
    op.execute(sa.schema.CreateSchema("devflow"))


def downgrade() -> None:
    op.execute(sa.schema.DropSchema("devflow"))
