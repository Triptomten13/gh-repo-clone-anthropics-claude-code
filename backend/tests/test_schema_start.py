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


def _fail_on_nth_create_table(monkeypatch, n: int) -> None:
    """A crash part-way through a real migration (the in-memory dry run that computes early tables is left alone)."""
    from alembic.ddl.impl import DefaultImpl

    real, calls = DefaultImpl.create_table, {"n": 0}

    def flaky(self, tbl, *a, **k):
        if self.connection.engine.url.database not in (None, "", ":memory:"):
            calls["n"] += 1
            if calls["n"] == n:
                raise RuntimeError("power cut")
        return real(self, tbl, *a, **k)

    monkeypatch.setattr(DefaultImpl, "create_table", flaky)


def test_interrupted_first_start_leaves_nothing_behind_and_the_next_start_succeeds(blank, monkeypatch):
    _fail_on_nth_create_table(monkeypatch, 5)                 # dies inside the very first migration
    with pytest.raises(dbmod.SchemaError, match="Nothing was changed"):
        dbmod.migrate_to_head()
    assert set(inspect(dbmod.engine).get_table_names()) <= {"alembic_version"}   # one transaction: rolled back whole
    monkeypatch.undo()
    assert dbmod.migrate_to_head() == "upgraded" and _revision() == dbmod.head_revision()


def test_failed_upgrade_of_an_older_database_changes_nothing(blank, monkeypatch):
    _upgrade_to("0005")
    dbmod.init_db()                                          # damaged: early tables exist (they would be dropped first)
    before = set(inspect(dbmod.engine).get_table_names())
    _fail_on_nth_create_table(monkeypatch, 2)
    with pytest.raises(dbmod.SchemaError, match="from 0005"):
        dbmod.migrate_to_head()
    assert _revision() == "0005" and set(inspect(dbmod.engine).get_table_names()) == before   # the drops rolled back too


def test_several_processes_starting_at_once_on_a_new_sqlite_database(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    import os

    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp_path / 'race.db'}"}
    code = "from app import db; print(db.migrate_to_head())"   # each process: its own engine on the same new file
    procs = [subprocess.Popen([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1], env=env,  # noqa: S603
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(3)]
    outs = [p.communicate(timeout=300) for p in procs]
    assert all(p.returncode == 0 for p in procs), [e[-600:] for _, e in outs]
    assert sorted(o.strip().splitlines()[-1] for o, _ in outs) == ["current", "current", "upgraded"]


def test_cli_migrate_is_the_same_code_path_docker_and_restore_use(blank, capsys):
    from app import cli

    assert cli.main(["migrate"]) == 0 and "schema: upgraded" in capsys.readouterr().out
    assert cli.main(["migrate"]) == 0 and "schema: current" in capsys.readouterr().out
    with dbmod.engine.begin() as c:
        c.execute(text("DELETE FROM alembic_version"))
        c.execute(text("DROP TABLE agent_versions"))
    assert cli.main(["migrate"]) == 1 and "agent_versions" in capsys.readouterr().err   # refuses, says why


def test_no_start_path_runs_the_bare_alembic_cli_any_more():
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    for f in ("deploy/start.sh", "backend/Dockerfile", "scripts/restore.sh"):
        body = (root / f).read_text()
        assert "alembic upgrade head" not in body and "app.cli migrate" in body, f
