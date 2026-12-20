from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    pool_timeout=2,
    connect_args={
        "connect_timeout": 2,
        # 用户名与业务 schema 同名时，仍让 Alembic 按 devflow.表名识别业务表。
        "options": "-c statement_timeout=2000 -c search_path=public",
    },
)


def database_online() -> bool:
    try:
        with engine.connect() as connection:
            return connection.scalar(text("SELECT 1")) == 1
    except SQLAlchemyError:
        return False
