from __future__ import annotations

import contextlib
import functools
import logging
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import create_engine, event, func, inspect, select, table, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


def _make_engine(url: str):
    kwargs: dict = {"future": True}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
        if url in ("sqlite://", "sqlite:///:memory:"):
            from sqlalchemy.pool import StaticPool

            kwargs["poolclass"] = StaticPool
    eng = create_engine(url, **kwargs)
    if url.startswith("sqlite"):
        file_db = url not in ("sqlite://", "sqlite:///:memory:")

        @event.listens_for(eng, "connect")
        def _fk(dbapi_conn, _):  # pragma: no cover - trivial
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            if file_db:
                # measured: a long ingest held the write lock and other writers failed with "database is locked".
                # WAL lets readers proceed during a write; busy_timeout makes writers wait instead of failing at once.
                cur.execute("PRAGMA journal_mode=WAL")
                cur.execute("PRAGMA synchronous=NORMAL")
                cur.execute("PRAGMA busy_timeout=30000")
            cur.close()
    return eng


engine = _make_engine(get_settings().database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def configure(url: str) -> None:
    """Rebind the global engine (used by tests and CLI)."""
    global engine
    engine = _make_engine(url)
    SessionLocal.configure(bind=engine)


def init_db() -> None:
    """create_all: test fixtures and the demo reset only. Real starts use migrate_to_head()."""
    from . import models  # noqa: F401

    Base.metadata.create_all(engine)


# ------------------------------------------------------------------------------------------ schema on start
log = logging.getLogger(__name__)
_MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
_PG_LOCK = 7713001  # one migrator at a time when several servers start together (PostgreSQL)


class SchemaError(RuntimeError):
    """The database cannot be brought to the current schema safely; nothing was changed."""


def _alembic_config(conn=None):
    from alembic.config import Config

    cfg = Config()
    cfg.set_main_option("script_location", str(_MIGRATIONS))
    if conn is not None:
        cfg.attributes["connection"] = conn  # migrations/env.py uses the app's own connection (tests rebind the engine)
    return cfg


@functools.lru_cache(maxsize=1)
def head_revision() -> str:
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def _tables_at(revision: str) -> set[str]:
    """The tables the migrations have created by `revision` (computed on a throw-away in-memory database)."""
    from alembic import command

    scratch = create_engine("sqlite://")
    with scratch.begin() as c:
        command.upgrade(_alembic_config(c), revision)
        return set(inspect(c).get_table_names()) - {"alembic_version"}


@contextlib.contextmanager
def _migration_transaction():
    """One transaction around the whole migration, held exclusively.

    PostgreSQL: DDL is transactional; an advisory lock makes a second starting server wait. SQLite: DDL is transactional
    too, but the driver commits it statement by statement, so an interrupted first start left half a schema and a second
    process saw it mid-way. Here a dedicated connection turns the driver's own transaction handling off and opens
    BEGIN IMMEDIATE: the migration is all or nothing, and another process starting at the same moment waits (busy
    timeout) and then finds the database current."""
    url = engine.url
    if engine.dialect.name == "sqlite" and url.database not in (None, "", ":memory:"):
        from sqlalchemy.pool import NullPool

        eng = create_engine(url, poolclass=NullPool, connect_args={"check_same_thread": False, "timeout": 120})

        @event.listens_for(eng, "connect")
        def _connect(dbapi_conn, _):  # pragma: no cover - trivial
            dbapi_conn.isolation_level = None          # SQLAlchemy's pysqlite recipe: we emit BEGIN ourselves
            dbapi_conn.execute("PRAGMA foreign_keys=ON")
            dbapi_conn.execute("PRAGMA busy_timeout=120000")

        @event.listens_for(eng, "begin")
        def _begin(conn):  # pragma: no cover - trivial
            conn.exec_driver_sql("BEGIN IMMEDIATE")

        try:
            with eng.begin() as conn:
                yield conn
        finally:
            eng.dispose()
    else:
        with engine.begin() as conn:
            if conn.dialect.name == "postgresql":
                conn.execute(text(f"SELECT pg_advisory_xact_lock({_PG_LOCK})"))
            yield conn


def migrate_to_head() -> str:
    """Bring ANY database to the current schema before the app seeds and serves it — on every start, whatever started
    the app (scripts/dev.sh, make, Docker, Render, a plain uvicorn, the CLI). Returns what it did.

    * at head                          → nothing (a cached check, about a millisecond)
    * empty                            → full upgrade
    * at an older revision             → upgrade; tables an older create_all start made too early are dropped first,
                                         but only when they are EMPTY — a table holding rows stops the start instead
    * tables but no revision (create_all) → stamped at head when every table and column is present; otherwise stop
    Never guesses: anything it cannot do safely raises SchemaError and leaves the data as it was."""
    from alembic import command
    from alembic.runtime.migration import MigrationContext

    from . import models  # noqa: F401

    head = head_revision()
    with _migration_transaction() as conn:
        current = MigrationContext.configure(conn).get_current_revision()
        if current == head:
            return "current"
        insp = inspect(conn)
        tables = set(insp.get_table_names()) - {"alembic_version"}
        cfg = _alembic_config(conn)
        if current is None and tables:
            missing = [f"{t.name}.{c.name}" for t in Base.metadata.sorted_tables
                       for c in t.columns if t.name not in tables or c.name not in {x["name"] for x in insp.get_columns(t.name)}]
            if missing:
                raise SchemaError(f"the database has tables but no migration revision, and lacks {', '.join(missing[:6])}"
                                  f"{' …' if len(missing) > 6 else ''}. Nothing was changed: restore a backup "
                                  "(scripts/restore.sh) or stamp the right revision with `alembic stamp <rev>`.")
            command.stamp(cfg, "head")
            log.info("schema: complete schema without a revision — stamped %s", head)
            return "stamped"
        if current is not None:
            early = tables - _tables_at(current)  # made by an old create_all start on a database at an older revision
            holding = sorted(t for t in early if conn.scalar(select(func.count()).select_from(table(t))))
            if holding:
                raise SchemaError(f"tables {holding} exist ahead of revision {current} and hold rows. Nothing was changed: "
                                  "restore a backup (scripts/restore.sh) or migrate by hand.")
            for t in reversed(Base.metadata.sorted_tables):  # children before parents (PostgreSQL foreign keys)
                if t.name in early:
                    t.drop(conn)
            if early:
                log.warning("schema: dropped %d empty table(s) created ahead of revision %s", len(early), current)
        try:
            command.upgrade(cfg, "head")
        except Exception as e:  # the transaction rolls back: the database is exactly as it was before this start
            raise SchemaError(f"migrating from {current or 'an empty database'} to {head} failed: {e}. Nothing was changed "
                              "(the migration runs as one transaction). Restore a backup (scripts/restore.sh) or "
                              "migrate by hand.") from e
        log.info("schema: upgraded %s → %s", current or "empty", head)
        return "upgraded"


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
