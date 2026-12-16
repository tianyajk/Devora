from alembic import context

from app.db.connection import engine


def migrate() -> None:
    if context.is_offline_mode():
        context.configure(url=engine.url, literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()


migrate()
