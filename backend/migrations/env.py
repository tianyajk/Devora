from alembic import context

from app import models  # 导入模型，将表注册到 Base.metadata
from app.db.base import Base
from app.db.connection import engine


def include_name(name, type_, parent_names):
    # 只比较应用自己的命名空间，避免把其他 schema 中的表识别为待删除对象。
    if type_ == "schema":
        return name == Base.metadata.schema
    return True


def migrate() -> None:
    options = {
        "target_metadata": Base.metadata,
        "version_table_schema": "public",
        "include_schemas": True,
        "include_name": include_name,
    }
    if context.is_offline_mode():
        context.configure(url=engine.url, literal_binds=True, **options)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection, **options)
            with context.begin_transaction():
                context.run_migrations()


migrate()
