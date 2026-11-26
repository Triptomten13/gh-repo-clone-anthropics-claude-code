"""Every start brings the database to the current schema before seeding — whatever started the app — and the 65 original
agents are then installed and ready. Covers the states a real install can be in, including the incident where an old
start path ran create_all on a database at revision 0005 and left it unable to start or migrate."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select, text

from app import db as dbmod
from app.personnel import personnel_data as P


@pytest.fixture()
def blank(tmp_path):
    dbmod.configure(f"sqlite:///{tmp_path / 'start.db'}")
    yield dbmod


def _revision():
    with dbmod.engine.connect() as c:
        return c.scalar(text("SELECT version_num FROM alembic_version"))


def _upgrade_to(rev: str) -> None:
    from alembic import command

    with dbmod.engine.begin() as c:
        command.upgrade(dbmod._alembic_config(c), rev)


def _start_app_and_count_originals() -> int:
    from app.main import app
    from app.models import Agent

    with TestClient(app):  # runs the real lifespan: migrate_to_head → sync_agents → personnel seed
        pass
    s = dbmod.SessionLocal()
    try:
        return s.scalar(select(func.count(Agent.id)).where(Agent.id.in_(list(P.IDENTITIES)), Agent.persona_name != "",
                                                           Agent.lifecycle == "ACTIVE"))
    finally:
        s.close()


def test_empty_database_is_created_by_migrations_and_the_65_are_installed(blank):
    assert dbmod.migrate_to_head() == "upgraded"
    assert _revision() == dbmod.head_revision()
    assert dbmod.migrate_to_head() == "current"          # the normal start: a no-op
    assert _start_app_and_count_originals() == 65


def test_old_revision_is_upgraded_on_start(blank):
    _upgrade_to("0005")
    assert _revision() == "0005"
    assert _start_app_and_count_originals() == 65          # the app migrated it itself — no manual alembic step
    assert _revision() == dbmod.head_revision()


def test_database_damaged_by_the_old_create_all_start_is_repaired(blank):
    _upgrade_to("0005")
    dbmod.init_db()                                        # what the old start did: later tables created, columns not
    assert "species" in inspect(dbmod.engine).get_table_names() and _revision() == "0005"
    assert dbmod.migrate_to_head() == "upgraded"           # empty early tables dropped, then a clean upgrade
    assert _revision() == dbmod.head_revision()
    assert _start_app_and_count_originals() == 65


def test_damaged_database_holding_data_is_never_touched(blank):
    _upgrade_to("0005")
    dbmod.init_db()
    with dbmod.engine.begin() as c:                        # someone already wrote into a table made too early
        c.execute(text("INSERT INTO departments (key, name, description, divisions) VALUES ('x', 'X', '', '[]')"))
    with pytest.raises(dbmod.SchemaError, match="hold rows"):
        dbmod.migrate_to_head()
    assert _revision() == "0005"
    with dbmod.engine.connect() as c:
        assert c.scalar(text("SELECT count(*) FROM departments")) == 1


def test_complete_create_all_database_is_stamped(blank):
    dbmod.init_db()                                        # e.g. made by an older dev start; no revision recorded
    assert dbmod.migrate_to_head() == "stamped"
    assert _revision() == dbmod.head_revision()
    assert _start_app_and_count_originals() == 65


def test_incomplete_create_all_database_stops_the_start_and_says_why(blank):
    dbmod.init_db()
    with dbmod.engine.begin() as c:
        c.execute(text("DROP TABLE agent_versions"))
    with pytest.raises(dbmod.SchemaError, match="agent_versions"):
        dbmod.migrate_to_head()
    assert "alembic_version" not in inspect(dbmod.engine).get_table_names()   # nothing stamped, nothing guessed
