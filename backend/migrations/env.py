from alembic import context

from app import models  # noqa: F401
from app.config import get_settings
from app.db import Base, _make_engine

target_metadata = Base.metadata


def _run(conn) -> None:
    context.configure(connection=conn, target_metadata=target_metadata, render_as_batch=conn.dialect.name == "sqlite")
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    url = get_settings().database_url
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True, render_as_batch=url.startswith("sqlite"))
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    conn = context.config.attributes.get("connection")
    if conn is not None:  # app.db.migrate_to_head(): migrate the app's OWN engine (tests and the CLI rebind it)
        _run(conn)
        return
    with _make_engine(get_settings().database_url).connect() as conn:  # the `alembic` command line
        _run(conn)


run_offline() if context.is_offline_mode() else run_online()
