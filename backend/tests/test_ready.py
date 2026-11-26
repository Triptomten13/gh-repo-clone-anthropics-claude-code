"""The 65 original agents come pre-installed and ready: installation checks on every start, documented abilities that a
person can run from the profile through the normal governed path, where the persona specialists take part, and an honest
track record built only from stored tasks (blocked kept apart; "practised" needs real volume; nothing is ever measured
by hand)."""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import select

from app.agents.catalog import build_orchestrator
from app.models import Agent, Product, Supplier, Task
from app.personnel import personnel_data as P
from app.personnel import registry as R
from app.personnel.abilities_data import ABILITIES


def _db(fresh_db):
    return fresh_db.SessionLocal()


def test_abilities_match_the_code_exactly(fresh_db):
    orch = build_orchestrator()
    for agent_id, rows in ABILITIES.items():
        assert agent_id in P.IDENTITIES, agent_id
        for r in rows:
            assert orch.routes.get(r["task_type"]) == agent_id, (agent_id, r["task_type"])   # documented → really routed
            assert r["run"]["kind"] in {"none", "product", "supplier", "keywords", "amount", "link"}
            assert r["without_model"] in {"works", "partial", "blocked"}
    for task_type, owner in orch.routes.items():                                           # routed → documented
        if owner in P.IDENTITIES:
            assert task_type in {r["task_type"] for r in ABILITIES.get(owner, [])}, (owner, task_type)


def test_every_original_is_installed_and_ready_after_a_start(fresh_db):
    db = _db(fresh_db)
    originals = list(db.scalars(select(Agent).where(Agent.id.in_(list(P.IDENTITIES)))))
    assert len(originals) == 65
    for a in originals:
        install = (a.onboarding or {}).get("install") or {}
        assert install.get("ready") and install.get("active"), (a.id, install)
        assert all(c["status"] == "pass" for c in install["tests"]["results"]), (a.id, install["tests"]["results"])
        assert install["installed_at"]
    # a second start rewrites nothing (the record is stored only when the checks change)
    n = R.seed(db)
    db.commit()
    assert "installed" not in n
    db.close()


def test_run_test_on_an_original_checks_the_install_and_no_longer_fails_falsely(client):
    t = client.post("/api/personnel/agents/model_hunter/test").json()
    assert t["failed"] == 0 and t["passed"] == t["total"] and t["basis"].startswith("installation check")
    assert {r["id"] for r in t["results"]} >= {"i_registered", "i_report", "i_work"}


def test_persona_specialists_say_where_they_take_part():
    assert R.participation("p_the_architect")["seats"][0]["session"] == "Structured discussion"
    assert any(s["session"] == "Field brand factory" for s in R.participation("p_edc_designer")["seats"])
    named = R.participation("p_logo_designer")
    assert not named["seats"] and "named as a member" in named["text"]
    assert "G-sus Chamber" in R.participation("gsus")["text"]
    assert any(s["session"] == "Creative council" for s in R.participation("cfo")["seats"])   # the_accountant persona


def test_field_brand_factory_list_matches_the_field_page():
    from app.flare import personas

    page = (Path(__file__).resolve().parents[2] / "frontend/app/(shell)/field/page.tsx").read_text()
    m = re.search(r"const FIELD_COMPETITORS = \[([^\]]*)\]", page)
    assert m and [x.strip().strip('"') for x in m.group(1).split(",")] == personas.FIELD_COMPETITORS


def test_profile_lists_abilities_and_runs_them_through_the_governed_path(client):
    p = client.get("/api/personnel/ceo").json()
    review = next(a for a in p["abilities"] if a["task_type"] == "ceo.weekly_review")
    assert review["run"] == {"kind": "none"} and review["without_model"] == "works" and review["runs"] == 0
    r = client.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "ceo.weekly_review"})
    assert r.status_code == 200, r.text
    from app import db as dbmod

    s = dbmod.SessionLocal()
    task = s.get(Task, r.json()["task_id"])
    assert task.agent_id == "ceo" and task.requested_by == "user:admin@example.com"
    s.close()
    again = client.get("/api/personnel/ceo").json()
    assert next(a for a in again["abilities"] if a["task_type"] == "ceo.weekly_review")["runs"] == 1
    # inputs are checked; abilities started elsewhere point there; unknown abilities are refused
    assert client.post("/api/personnel/agents/cfo/abilities/run", json={"task_type": "cfo.economics"}).status_code == 422
    link = client.post("/api/personnel/agents/experiments/abilities/run", json={"task_type": "experiment.evaluate"})
    assert link.status_code == 409 and link.json()["detail"]["redirect"] == "/experiments"
    assert client.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "cfo.economics"}).status_code == 404


def test_product_and_supplier_inputs(client):
    client.post("/api/demo")
    from app import db as dbmod

    s = dbmod.SessionLocal()
    pid = s.scalars(select(Product.id)).first()
    sid = s.scalars(select(Supplier.id)).first()
    s.close()
    r = client.post("/api/personnel/agents/cfo/abilities/run", json={"task_type": "cfo.economics", "product_id": pid})
    assert r.status_code == 200, r.text
    r = client.post("/api/personnel/agents/supplier_intel/abilities/run", json={"task_type": "supplier.evaluate", "supplier_id": sid})
    assert r.status_code == 200, r.text
    assert client.post("/api/personnel/agents/supplier_intel/abilities/run", json={"task_type": "supplier.evaluate"}).status_code == 422


def test_viewers_cannot_run_abilities(client):
    from fastapi.testclient import TestClient

    from app.main import app

    client.post("/api/auth/users", json={"email": "look@example.com", "password": "correct-horse-battery", "role": "viewer"})
    v = TestClient(app)
    v.headers["Authorization"] = "Bearer " + v.post("/api/auth/login", json={"email": "look@example.com",
                                                                             "password": "correct-horse-battery"}).json()["token"]
    assert v.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "ceo.weekly_review"}).status_code == 403


def _task(db, agent_id, ttype, status, when, key):
    db.add(Task(type=ttype, agent_id=agent_id, status=status, payload={}, dedupe_key=key, created_at=when, started_at=when,
                finished_at=when + timedelta(seconds=3), attempts=1))


def test_track_record_is_measured_keeps_blocked_apart_and_practised_needs_volume(fresh_db):
    db = _db(fresh_db)
    now = datetime.now(UTC)
    cfo = db.get(Agent, "cfo")
    assert any(k["name"] == "Unit economics" for k in cfo.skills)
    for i in range(6):
        _task(db, "cfo", "cfo.economics", "succeeded", now - timedelta(days=1), f"a{i}")
    for i in range(3):
        _task(db, "cfo", "cfo.economics", "blocked", now - timedelta(days=1), f"b{i}")
    _task(db, "cfo", "cfo.economics", "failed", now - timedelta(days=8), "f0")
    db.commit()
    tr = R.track_record(db, cfo)
    assert tr["totals"]["succeeded"] == 6 and tr["totals"]["failed"] == 1 and tr["totals"]["blocked"] == 3
    assert tr["totals"]["success_rate"] == round(6 / 7, 3)                       # blocked is not in the denominator
    assert sum(w["succeeded"] for w in tr["weeks"]) == 6
    assert tr["practised"] == []                                                 # 7 finished runs: not enough yet
    for i in range(4):
        _task(db, "cfo", "cfo.economics", "succeeded", now - timedelta(days=3), f"c{i}")
    db.commit()
    practised = R.track_record(db, cfo)["practised"]
    assert {p["skill"] for p in practised} >= {"Unit economics", "Pricing"} and practised[0]["runs"] == 11
    assert all(k["basis"] == "assigned" for k in db.get(Agent, "cfo").skills)    # practised never rewrites the skill
    db.close()


def test_skill_basis_cannot_be_set_by_hand(client):
    r = client.patch("/api/personnel/agents/cfo", json={"changes": {"skills": [{"name": "Pricing", "level": "Expert", "basis": "measured"}]}})
    assert r.status_code == 200, r.text
    assert r.json()["tools"]["skills"] == [{"name": "Pricing", "level": "Expert", "basis": "assigned", "ai_generated": False}]


def test_self_evaluation_needs_a_sample_and_ignores_blocked(fresh_db):
    from app.agents.base import AgentContext

    db = _db(fresh_db)
    now = datetime.now(UTC)
    _task(db, "advertising", "ads.plan", "failed", now, "x1")                      # one failure: no proposal
    for i in range(6):
        _task(db, "content", "content.generate", "blocked", now, f"y{i}")         # blocked only: no proposal
    for i in range(3):
        _task(db, "risk", "risk.assess", "failed", now, f"z{i}")
    for i in range(3):
        _task(db, "risk", "risk.assess", "succeeded", now, f"w{i}")                # 6 finished, 50% failed: proposal
    db.commit()
    orch = build_orchestrator()
    t = Task(type="system.self_evaluate", agent_id="self_improvement", payload={}, dedupe_key="se")
    db.add(t)
    db.flush()
    out = orch.agents["self_improvement"].handle(AgentContext(db, t, db.get(Agent, "self_improvement"), orch), t)
    props = out.result["proposals"]
    assert any("'risk'" in p for p in props)
    assert not any("'advertising'" in p or "'content'" in p for p in props)
    db.close()


def test_interrupted_tasks_are_counted_as_failed(fresh_db):
    db = _db(fresh_db)
    before = db.get(Agent, "ceo").tasks_failed
    db.add(Task(type="ceo.weekly_review", agent_id="ceo", status="running", payload={}, dedupe_key="int", attempts=3, max_attempts=3))
    db.commit()
    build_orchestrator().recover_interrupted(db)
    db.expire_all()
    assert db.get(Agent, "ceo").tasks_failed == before + 1
    db.close()


def test_hq_departments_list_the_same_agents_as_the_personnel_register(client):
    from app.api.core_routes import DEPARTMENTS as HQ

    mapped = [k for spec in HQ.values() for k in spec["departments"]]
    assert sorted(mapped) == sorted(d["key"] for d in P.DEPARTMENTS)              # all 15, each in exactly one HQ division
    depts = client.get("/api/hq/departments").json()
    seen = [a["id"] for d in depts for a in d["agents"]]
    assert len(seen) == len(set(seen)) and set(P.IDENTITIES) <= set(seen)          # every original appears once
    people = client.get("/api/personnel").json()["agents"]
    by_dept = {}
    for a in people:
        if a["lifecycle"] != "ARCHIVED":
            by_dept.setdefault((a["department"] or {}).get("key", ""), set()).add(a["id"])
    for d in depts:
        keys = HQ[d["id"]]["departments"] if d["id"] in HQ else [p["key"] for p in d["personnel_departments"]]   # "other"
        assert {a["id"] for a in d["agents"]} == set().union(*(by_dept.get(k, set()) for k in keys)), d["id"]
        assert {p["key"] for p in d["personnel_departments"]} == set(keys)
    assert set(by_dept) <= {p["key"] for d in depts for p in d["personnel_departments"]}       # nobody is left out
    archive = next(d for d in depts if d["id"] == "archive")["metrics"]
    assert not any(k.startswith("canon") for k in archive)                          # Archivum is gone from the app (D-027)


def test_running_the_same_ability_again_reuses_the_task_unless_asked_to_rerun(client):
    first = client.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "ceo.weekly_review"}).json()
    assert first["reused"] is False
    second = client.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "ceo.weekly_review"}).json()
    assert second["reused"] is True and second["task_id"] == first["task_id"]        # side effects are not repeated
    third = client.post("/api/personnel/agents/ceo/abilities/run", json={"task_type": "ceo.weekly_review", "rerun": True}).json()
    assert third["reused"] is False and third["task_id"] > first["task_id"]
    from app import db as dbmod
    from app.models import AuditLog

    s = dbmod.SessionLocal()
    rows = s.scalars(select(AuditLog).where(AuditLog.action == "personnel.ability_run").order_by(AuditLog.id)).all()
    assert [(r.details or {}).get("rerun") for r in rows][-3:] == [False, False, True]
    s.close()


def test_install_status_on_the_profile_is_live_and_install_checks_award_no_capability_badge(client):
    assert client.post("/api/personnel/agents/cfo/lifecycle", json={"action": "pause"}).status_code == 200
    refused = client.post("/api/personnel/agents/cfo/abilities/run", json={"task_type": "cfo.economics", "product_id": 1})
    assert refused.status_code == 409 and "resume it" in refused.json()["detail"]   # not queued just to be blocked
    install = client.get("/api/personnel/cfo").json()["results"]["onboarding"]["install"]
    assert install["ready"] is True and install["active"] is False and install["installed_at"]   # a pause is not a fault
    assert next(c for c in install["tests"]["results"] if c["id"] == "i_status")["status"] != "pass"
    client.post("/api/personnel/agents/cfo/lifecycle", json={"action": "resume"})
    assert client.get("/api/personnel/cfo").json()["results"]["onboarding"]["install"]["active"] is True
    assert client.post("/api/personnel/agents/model_hunter/test").json()["failed"] == 0
    badges = client.get("/api/personnel/model_hunter").json()["achievements"]
    assert "Installed and ready" in badges and "Onboarding capability checks passed" not in badges


def test_ability_counts_keep_blocked_and_unfinished_apart(fresh_db):
    db = _db(fresh_db)
    now = datetime.now(UTC)
    for i in range(3):
        _task(db, "content", "content.generate", "blocked", now, f"bl{i}")      # no model: never ran
    db.add(Task(type="content.generate", agent_id="content", status="queued", payload={}, dedupe_key="q1"))
    _task(db, "content", "content.generate", "succeeded", now, "ok1")
    db.commit()
    row = next(x for x in R.abilities_view(db, db.get(Agent, "content")) if x["task_type"] == "content.generate")
    assert (row["runs"], row["succeeded"], row["failed"], row["blocked"], row["in_progress"]) == (1, 1, 0, 3, 1)
    db.close()


def test_track_record_duration_weeks_and_practised_are_measured_fairly(fresh_db):
    db = _db(fresh_db)
    now = datetime.now(UTC)
    fe = db.get(Agent, "flare_engine")
    fe.skills = [{"name": "Ideation", "level": "Unverified", "basis": "assigned", "ai_generated": False}]
    for i, ttype in enumerate(["flare.directions", "flare.mutate", "flare.sideways"] * 3):   # 9 runs, 3 task types, 1 skill
        _task(db, "flare_engine", ttype, "succeeded", now - timedelta(days=i % 2), f"fe{i}")
    _task(db, "flare_engine", "flare.directions", "blocked", now, "blk")                      # 3 s "duration", never ran
    t = Task(type="flare.mutate", agent_id="flare_engine", status="failed", payload={}, dedupe_key="int", attempts=3,
             error="interrupted by restart (no attempts left)", created_at=now, started_at=now - timedelta(hours=14),
             finished_at=now)
    db.add(t)
    db.commit()
    tr = R.track_record(db, fe)
    assert tr["totals"]["median_seconds"] == 3.0                    # finished work only: not blocked, not restart downtime
    assert [p["skill"] for p in tr["practised"]] == ["Ideation"]   # one skill, all its task types together (9 + 1 failed)
    assert tr["practised"][0]["runs"] == 10 and sorted(tr["practised"][0]["task_types"]) == sorted(
        ["flare.directions", "flare.mutate", "flare.sideways"])
    since = datetime.fromisoformat(str(tr["since"]))
    assert len(tr["weeks"]) == 12 and since.weekday() == 0 and (since.hour, since.minute) == (0, 0)   # whole ISO weeks
    db.close()


def test_times_are_utc_whatever_the_database_time_zone():
    from datetime import timezone

    stockholm = datetime(2026, 11, 23, 0, 30, tzinfo=timezone(timedelta(hours=1)))   # Monday 00:30 CET = Sunday 23:30 UTC
    assert R._aware(stockholm).isocalendar()[1] == 47 and R._aware(stockholm).tzinfo == UTC


def test_hq_shows_agents_in_departments_created_later_and_current_names(client):
    assert client.post("/api/departments", json={"key": "field_research", "name": "Field Research"}).status_code == 200
    r = client.patch("/api/personnel/agents/research", json={"changes": {"department_key": "field_research"}})
    assert r.status_code == 200, r.text
    assert client.patch("/api/departments/knowledge_archive", json={"name": "The Vault"}).status_code == 200
    depts = {d["id"]: d for d in client.get("/api/hq/departments").json()}
    assert "research" in {a["id"] for a in depts["other"]["agents"]}
    assert {"key": "field_research", "name": "Field Research"} in depts["other"]["personnel_departments"]
    assert depts["archive"]["personnel_departments"] == [{"key": "knowledge_archive", "name": "The Vault"}]
    seen = [a["id"] for d in depts.values() for a in d["agents"]]
    assert len(seen) == len(set(seen))
    assert client.get("/api/hq/departments/other").status_code == 200


def test_self_evaluation_reports_cost_for_the_same_window(fresh_db):
    from app.agents.base import AgentContext

    db = _db(fresh_db)
    db.get(Agent, "risk").cost_total_usd = 40.0                                      # spent long ago
    _task(db, "risk", "risk.assess", "succeeded", datetime.now(UTC), "c1")
    db.commit()
    t = Task(type="system.self_evaluate", agent_id="self_improvement", payload={}, dedupe_key="se2")
    db.add(t)
    db.flush()
    orch = build_orchestrator()
    out = orch.agents["self_improvement"].handle(AgentContext(db, t, db.get(Agent, "self_improvement"), orch), t)
    row = next(p for p in out.result["agent_performance"] if p["agent"] == "risk")
    assert row["cost_usd_30d"] == 0.0 and row["cost_usd_lifetime"] == 40.0
    db.close()
