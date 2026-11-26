"""The shared personnel register: seeding, cards, profiles, hierarchy and search.

One register for every agent, whatever its race. Departments are functional. Nothing here grants a permission: the
profile *reports* `permission_level`, Tool Gateway grants and budgets — it never derives them from race, rank, title,
personality or relationships.
"""
from __future__ import annotations

import re
import statistics
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ..models import (Agent, AgentRelationship, AgentVersion, Department, LLMCall, Species, Specialization, Task, ToolGrant)
from ..security import permissions
from . import bestiary_data as B
from . import personnel_data as P

OBSERVED_WINDOW = timedelta(days=7)
ACTIVE_TASK = ("queued", "running", "waiting_approval")


def _now() -> datetime:
    return datetime.now(UTC)


def excerpt(text: str, limit: int = 320) -> str:
    """Whole sentences up to `limit` characters; never cut mid-word."""
    text = (text or "").strip()
    if len(text) <= limit:
        return text
    cut = text[:limit]
    end = max(cut.rfind(". "), cut.rfind("; "))
    return (cut[:end + 1] if end > limit // 3 else cut[:cut.rfind(" ")].rstrip(",;:") + " …").strip()


def _aware(dt: datetime | None) -> datetime | None:
    """UTC, always: SQLite returns naive UTC, PostgreSQL returns timestamptz in the server's own time zone."""
    if dt is None:
        return None
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


# ------------------------------------------------------------------------------------------------- seeding
ORIGINAL_STATES = ("ACTIVE", "PAUSED", "DISABLED")  # what an original (code) agent can legitimately be in


def is_original(agent_id: str) -> bool:
    """One of the 65 agents this release ships with (identity in personnel_data.IDENTITIES)."""
    return agent_id in P.IDENTITIES


def apply_original(db: Session, a: Agent) -> None:
    """Give an original agent its shipped identity (name, race, specializations, role, rank, department, supervisor,
    personality, purpose, mission, skills). Never touches permission_level, budgets, counters or grants."""
    ident = P.IDENTITIES[a.id]
    (a.persona_name, a.species_key, a.specializations, a.title, a.rank, a.department_key, a.supervisor_id,
     a.traits, a.communication_style, a.purpose) = (ident[0], ident[1], list(ident[2]), ident[3], ident[4], ident[5],
                                                     ident[6], list(ident[7]), list(ident[8]), ident[9])
    a.alt_names, a.personality, a.tool_suggestions = [], "", []
    a.languages = ["English", "Swedish"]
    a.mission = {"primary": [a.description] if a.description else [], "not_to_do": list(_DEFAULT_LIMITS)}
    comp = {sp.key: sp.competencies or [] for sp in db.scalars(select(Specialization).where(Specialization.key.in_(list(ident[2]))))}
    names = list(dict.fromkeys(c for k in ident[2] for c in comp.get(k, [])))[:6]
    a.skills = [{"name": c, "level": "Unverified", "basis": "assigned", "ai_generated": False} for c in names]
    a.custom, a.source = False, "CODE"
    a.created_at = a.created_at or _now()
    a.updated_at = _now()


def _identity_broken(a: Agent, species: set[str], depts: set[str], ids: set[str]) -> str:
    """Why an original agent's identity cannot stand (empty = it is fine, even if a person edited it)."""
    if not a.persona_name:
        return "no name"
    if a.species_key not in species:
        return "unknown race"
    if not a.specializations:
        return "no specialization"
    if a.department_key not in depts:
        return "unknown department"
    if a.id != "gsus" and a.supervisor_id not in ids:
        return "no supervisor"
    return ""


def seed(db: Session) -> dict[str, int]:
    """Runs on EVERY start (sync_agents). Inserts missing Bestiary entries, specializations and departments, and
    guarantees the 65 original agents: each exists (sync_agents creates missing rows) with a valid identity — an empty,
    broken or impossible one is restored to the original. A person's valid edits and pauses are kept; custom agents are
    untouched (they come on top). Idempotent."""
    n = {"species": 0, "specializations": 0, "departments": 0, "identities": 0, "restored": 0, "relationships": 0}
    have = set(db.scalars(select(Species.key)))
    for s in B.SPECIES:
        if s["key"] not in have:
            db.add(Species(**s, user_created=False, created_by="system", updated_at=_now()))
            n["species"] += 1
    have = set(db.scalars(select(Specialization.key)))
    for s in P.SPECIALIZATIONS:
        if s["key"] not in have:
            db.add(Specialization(**s, user_created=False))
            n["specializations"] += 1
    have = set(db.scalars(select(Department.key)))
    leads = {d: aid for aid, ident in P.IDENTITIES.items() for d in [ident[5]] if ident[4] == "Department Lead"}
    for d in P.DEPARTMENTS:
        if d["key"] not in have:
            db.add(Department(**d, manager_id=leads.get(d["key"])))
            n["departments"] += 1
    db.flush()
    species, depts = set(db.scalars(select(Species.key))), set(db.scalars(select(Department.key)))
    ids = set(db.scalars(select(Agent.id).where(Agent.lifecycle != "ARCHIVED")))
    div_dept = {div: d["key"] for d in P.DEPARTMENTS for div in d["divisions"]}
    for a in db.scalars(select(Agent)):
        if is_original(a.id):
            fresh = not a.persona_name
            if fresh or _identity_broken(a, species, depts, ids):
                apply_original(db, a)
                n["identities" if fresh else "restored"] += 1
            if a.lifecycle not in ORIGINAL_STATES:  # an original can be paused or disabled, never drafted or archived
                a.lifecycle, a.status = "ACTIVE", "active"
                n["restored"] += 1
        elif not a.persona_name and not a.custom:  # an agent this release has no identity for: honest defaults, no race
            a.persona_name, a.title = a.name, a.name
            a.department_key = div_dept.get(a.division, "")
            a.supervisor_id = None if a.id == "gsus" else "gsus"
            a.purpose = a.description
            a.created_at = a.created_at or _now()
            a.updated_at = _now()
            n["identities"] += 1
    # every original carries an install record: readiness checks run on each start, stored only when they change
    for a in db.scalars(select(Agent).where(Agent.id.in_(list(P.IDENTITIES)))):
        ob = dict(a.onboarding or {})
        old = ob.get("install") or {}
        new = install_record(db, a, species, depts)
        same = (old.get("ready"), old.get("active"), (old.get("tests") or {}).get("results")) == \
            (new["ready"], new["active"], new["tests"]["results"])
        if not same:
            new["installed_at"] = old.get("installed_at") or new["checked_at"]
            ob["install"] = new
            a.onboarding = ob
            n["installed"] = n.get("installed", 0) + 1
    # originals seeded before skills existed, never edited since: fill their assigned (Unverified) skills
    comp = {sp.key: sp.competencies or [] for sp in db.scalars(select(Specialization))}
    for a in db.scalars(select(Agent).where(Agent.source == "CODE", Agent.version == 1)):
        if not a.skills and is_original(a.id):
            names = list(dict.fromkeys(c for k in a.specializations or [] for c in comp.get(k, [])))[:6]
            a.skills = [{"name": c, "level": "Unverified", "basis": "assigned", "ai_generated": False} for c in names]
    if not db.scalar(select(func.count(AgentRelationship.id))):
        ids = set(db.scalars(select(Agent.id)))
        for src, dst, kind, desc in P.RELATIONSHIPS:
            if src in ids and dst in ids:
                db.add(AgentRelationship(source_agent_id=src, target_agent_id=dst, relationship_type=kind, description=desc))
                n["relationships"] += 1
    db.flush()
    return n


_DEFAULT_LIMITS = ("Grant itself permissions or tool access", "Act outside the scope G-SUS delegates",
                   "Override the human owner, governance, budgets, approvals or the kill switch")


# ------------------------------------------------------------------------------------------------- ready to work
def _orchestrator():
    from ..agents.orchestrator import orchestrator

    return orchestrator


def readiness_checks(db: Session, a: Agent, species: set[str] | None = None, depts: set[str] | None = None) -> list[dict[str, Any]]:
    """Installation checks for one of the 65 originals: is it complete, registered and able to start work?
    (Behavioural checks are for created agents: an original's behaviour is code, verified by the automated tests.)"""
    from .abilities_data import ABILITIES

    species = species if species is not None else set(db.scalars(select(Species.key)))
    depts = depts if depts is not None else set(db.scalars(select(Department.key)))
    orch = _orchestrator()
    routed = sorted(t for t, owner in orch.routes.items() if owner == a.id)
    part = participation(a.id)
    seats = part["seats"]
    chain = [c["id"] for c in chain_of_command(db, a)]
    limits = (a.mission or {}).get("not_to_do") or []
    rows = [
        ("i_identity", "Identity complete (name, race, specialization)", bool(a.persona_name and a.species_key in species
                                                                              and a.specializations),
         f"{a.persona_name} · {a.species_key} · {', '.join(a.specializations or [])}"),
        ("i_department", "Placed in a department", a.department_key in depts, a.department_key or "none"),
        ("i_report", "Reports to G-SUS", a.id == "gsus" or "gsus" in chain, " → ".join(chain) or "top of the chain"),
        ("i_registered", "Registered with the orchestrator", a.id in orch.agents, "registered" if a.id in orch.agents else "missing"),
        ("i_work", "Has work it can do", bool(routed or part["personas"] or a.id == "gsus"),
         (f"{len(routed)} task type(s)" if routed else "") + (" · " if routed and seats else "")
         + (f"{len(seats)} default seat(s)" if seats else "") or ("plans and delegates in the G-sus Chamber" if a.id == "gsus"
                                                                   else "takes part when named in a session")),
        ("i_catalogue", "Abilities documented", not routed or set(routed) <= {x["task_type"] for x in ABILITIES.get(a.id, [])},
         f"{len(ABILITIES.get(a.id, []))} documented"),
        ("i_limits", "Limits recorded", all(x in limits for x in _DEFAULT_LIMITS), f"{len(limits)} limit(s)"),
        ("i_status", "Active", a.lifecycle in ("ACTIVE",) and a.status == "active",
         f"{a.lifecycle} / {a.status}" + (" — paused by a person" if a.lifecycle in ("PAUSED", "DISABLED") else "")),
    ]
    return [{"id": i, "name": n, "kind": "install", "status": "pass" if ok else "fail", "detail": d} for i, n, ok, d in rows]


def install_record(db: Session, a: Agent, species: set[str] | None = None, depts: set[str] | None = None) -> dict[str, Any]:
    checks = readiness_checks(db, a, species, depts)
    passed = sum(c["status"] == "pass" for c in checks)
    # a person's pause is a decision, not a fault: "ready" means installed correctly; "active" says whether it works now
    ready = all(c["status"] == "pass" for c in checks if c["id"] != "i_status")
    return {"ready": ready, "active": a.lifecycle == "ACTIVE" and a.status == "active", "checked_at": _now().isoformat(),
            "tests": {"total": len(checks), "passed": passed, "failed": len(checks) - passed, "skipped": 0, "results": checks,
                      "model": "", "ran_at": _now().isoformat(), "basis": "installation check (not verified function, not measured "
                      "performance)", "note": "Run on every start. An original's behaviour is code, covered by the automated tests."}}


def _onboarding_now(db: Session, a: Agent) -> dict[str, Any]:
    """The stored onboarding, with an original's install checks re-run now: a pause or edit since the last start shows
    immediately instead of the start-time snapshot (installed_at is kept from the record)."""
    ob = dict(a.onboarding or {})
    if is_original(a.id):
        live = install_record(db, a)
        live["installed_at"] = (ob.get("install") or {}).get("installed_at") or live["checked_at"]
        ob["install"] = live
    return ob


_SESSIONS = {  # how a person starts each kind of session the persona specialists sit in
    "council": ("Creative council", "/chamber", "Ask G-SUS “Convene a council on <product>”"),
    "panel": ("Review panel (and judging competitions)", "/flare/brands", "Brand Laboratory → Review panel"),
    "competition": ("Creative competition", "/flare/brands", "Brand Laboratory → Creative competition (5 creatives)"),
    "discussion": ("Structured discussion", "/flare/brands", "Brand Laboratory → Agent discussion"),
    "field": ("Field brand factory", "/field", "Field Operations → Run brand factory"),
}


def participation(agent_id: str) -> dict[str, Any]:
    """Where an agent takes part through its personality (council, panel, competition, discussion seats)."""
    from ..flare import personas

    mine = {p["id"] for p in personas.SEED if p.get("agent_id") == agent_id}
    member = {"council": personas.DEFAULT_COUNCIL, "panel": personas.DEFAULT_PANEL, "competition": personas.DEFAULT_COMPETITORS,
              "discussion": [pid for pid, _ in personas.DISCUSSION_SEATS], "field": personas.FIELD_COMPETITORS}
    seats = [{"session": _SESSIONS[k][0], "href": _SESSIONS[k][1], "how": _SESSIONS[k][2]} for k, ids in member.items() if mine & set(ids)]
    if agent_id == "gsus":
        text = "Plans and delegates every objective you give in the G-sus Chamber, then checks the results before answering."
    elif seats:
        text = "Sits by default in the sessions below, judging and arguing through its personality."
    elif mine:
        text = "Joins a panel, council or competition when it is named as a member (Agent Registry → Dispatch a task)."
    else:
        text = ""
    return {"personas": sorted(mine), "seats": seats, "text": text}


def abilities_view(db: Session, a: Agent) -> list[dict[str, Any]]:
    """The agent's documented abilities with how often each has actually run (from the tasks table)."""
    from .abilities_data import ABILITIES

    rows = ABILITIES.get(a.id, [])
    if a.custom:
        from .runtime import task_type

        rows = [{"task_type": task_type(a.id), "label": "Free-text mission", "does": "Works on any objective within its mission "
                 "and reports facts and assumptions apart.", "run": {"kind": "mission"}, "without_model": "blocked",
                 "needs_network": False, "side_effects": "read-only unless it is granted tools"}]
    if not rows:
        return []
    stats: dict[str, dict[str, Any]] = {}
    for ttype, status, n, last in db.execute(select(Task.type, Task.status, func.count(Task.id), func.max(Task.created_at))
                                             .where(Task.agent_id == a.id).group_by(Task.type, Task.status)).all():
        st = stats.setdefault(ttype, {"succeeded": 0, "failed": 0, "blocked": 0, "in_progress": 0, "last_run": None})
        k = status if status in ("succeeded", "failed", "blocked") else ("in_progress" if status in ("queued", "running") else None)
        if k:
            st[k] += n
        last = _aware(last)
        st["last_run"] = max(filter(None, (st["last_run"], last)), default=None)
    out = []
    for r in rows:
        st = stats.get(r["task_type"], {"succeeded": 0, "failed": 0, "blocked": 0, "in_progress": 0, "last_run": None})
        # "runs" = finished work (succeeded + failed); blocked (no model, kill switch, budget) is shown apart, never as failed
        out.append(r | st | {"runs": st["succeeded"] + st["failed"]})
    return out


# Which competency a task type actually exercises (names as in the specialization catalogue). A skill is shown as
# "practised" only with real volume behind it; it is never turned into "measured" or "Expert" by this.
TASK_COMPETENCY: dict[str, list[str]] = {
    "cfo.economics": ["Unit economics", "Pricing"], "finance.capital_allocation": ["Budgeting"],
    "risk.assess": ["Risk assessment", "Regulation"], "supplier.evaluate": ["Due diligence", "Sourcing"],
    "trend.analyze": ["Trend analysis"], "research.collect": ["Market research"], "brand.generate": ["Branding", "Naming"],
    "content.generate": ["Writing"], "ads.plan": ["Campaign planning", "Media metrics"],
    "store.draft_listing": ["Catalogue management", "E-commerce"], "experiment.evaluate": ["Statistics", "Experimental design"],
    "perf.analyze": ["Telemetry", "Root-cause analysis"], "decision.review": ["Critical thinking", "Evidence assessment", "Bias detection"],
    "model.discover": ["Model metadata analysis", "Licence screening", "Hardware fit"],
    "model.championship": ["Benchmark design", "Reproducibility"], "creative.tournament": ["Critique", "Synthesis"],
    "flare.directions": ["Ideation"], "flare.mutate": ["Ideation"], "flare.sideways": ["Ideation"],
    "ceo.evaluate_product": ["Decision-making", "Portfolio management"], "ceo.weekly_review": ["Portfolio management", "Prioritisation"],
    "ceo.evaluate_pipeline": ["Prioritisation"],
}
PRACTISED_MIN_RUNS, PRACTISED_MIN_DAYS = 10, 2


def track_record(db: Session, a: Agent, weeks: int = 12) -> dict[str, Any]:
    """Measured work over time, from stored tasks only (never seeded, never estimated). Blocked is kept apart."""
    today = _now().date()
    first_monday = today - timedelta(days=today.weekday(), weeks=weeks - 1)   # whole ISO weeks: no partial first bar
    since = datetime(first_monday.year, first_monday.month, first_monday.day, tzinfo=UTC)
    tasks = list(db.execute(select(Task.type, Task.status, Task.attempts, Task.started_at, Task.finished_at, Task.created_at,
                                   Task.tokens_used, Task.cost_usd, Task.error, Task.dedupe_key)
                            .where(Task.agent_id == a.id, Task.created_at >= since).order_by(Task.created_at)).all())
    by_week: dict[str, dict[str, int]] = {}
    by_type: dict[str, dict[str, Any]] = {}
    durations, retries, tokens, cost, errors = [], 0, 0, 0.0, []
    for t in tasks:
        created = _aware(t.created_at)
        y, w, _ = created.isocalendar()
        bucket = by_week.setdefault(f"{y}-W{w:02d}", {"succeeded": 0, "failed": 0, "blocked": 0, "other": 0})
        key = t.status if t.status in ("succeeded", "failed", "blocked") else "other"
        bucket[key] += 1
        bt = by_type.setdefault(t.type, {"type": t.type, "runs": 0, "succeeded": 0, "failed": 0, "blocked": 0, "last": None, "days": set(),
                                         "keys": set()})
        bt["runs"] += 1
        if key != "other":
            bt[key] += 1
        bt["last"] = created
        if key in ("succeeded", "failed"):
            bt["days"].add(created.date())
            bt["keys"].add(t.dedupe_key)
        # duration of work actually done: not blocked (never ran), not a task whose end was set by a restart
        if key in ("succeeded", "failed") and t.started_at and t.finished_at and not (t.error or "").startswith("interrupted"):
            durations.append((_aware(t.finished_at) - _aware(t.started_at)).total_seconds())
        retries += (t.attempts or 0) > 1
        tokens += t.tokens_used or 0
        cost += t.cost_usd or 0.0
        if key == "failed" and t.error:
            errors.append({"type": t.type, "at": created, "error": (t.error or "").splitlines()[0][:200]})
    succeeded = sum(b["succeeded"] for b in by_week.values())
    failed = sum(b["failed"] for b in by_week.values())
    # a skill is practised by all the task types that exercise it together (e.g. three Flare modes → one "Ideation")
    skills = {k.get("name", "").lower(): k.get("name", "") for k in a.skills or []}
    per_skill: dict[str, dict[str, Any]] = {}
    for t, bt in by_type.items():
        for comp in TASK_COMPETENCY.get(t, []):
            if comp.lower() in skills:
                ps = per_skill.setdefault(comp.lower(), {"skill": skills[comp.lower()], "task_types": [], "runs": 0, "succeeded": 0,
                                                         "days": set(), "keys": set()})
                ps["task_types"].append(t)
                ps["runs"] += bt["succeeded"] + bt["failed"]
                ps["succeeded"] += bt["succeeded"]
                ps["days"] |= bt["days"]
                ps["keys"] |= bt["keys"]
    practised = sorted(({**ps, "days": len(ps["days"]), "keys": None} for ps in per_skill.values()
                        if ps["runs"] >= PRACTISED_MIN_RUNS and len(ps["days"]) >= PRACTISED_MIN_DAYS and len(ps["keys"]) >= 2),
                       key=lambda p: -p["runs"])
    for p in practised:
        del p["keys"]
    week_keys = []
    for i in range(weeks):
        y, w, _ = (first_monday + timedelta(weeks=i)).isocalendar()
        week_keys.append(f"{y}-W{w:02d}")
    return {"as_of": _now(), "weeks": [{"week": k, **by_week.get(k, {"succeeded": 0, "failed": 0, "blocked": 0, "other": 0})}
                                        for k in week_keys],
            "totals": {"tasks": len(tasks), "succeeded": succeeded, "failed": failed,
                       "blocked": sum(b["blocked"] for b in by_week.values()),
                       "success_rate": round(succeeded / (succeeded + failed), 3) if succeeded + failed else None,
                       "median_seconds": round(statistics.median(durations), 1) if durations else None,
                       "retry_share": round(retries / len(tasks), 3) if tasks else None, "tokens": tokens, "cost_usd": round(cost, 4)},
            "by_type": [{k: v for k, v in bt.items() if k not in ("days", "keys")} for bt in by_type.values()],
            "recent_errors": errors[-3:][::-1], "practised": practised,
            "since": since,
            "note": f"Last {weeks} weeks (whole weeks, UTC), from stored tasks only. Agents do not change their own behaviour from experience: this "
                    "is their measured record. A skill shows as practised after "
                    f"{PRACTISED_MIN_RUNS}+ finished runs on {PRACTISED_MIN_DAYS}+ days; it never becomes verified by volume alone."}


# ------------------------------------------------------------------------------------------------- lookups
class Lookups:
    """Species / specialization / department names in one query each (cards are built in bulk)."""

    def __init__(self, db: Session) -> None:
        self.species = {s.key: s for s in db.scalars(select(Species))}
        self.specs = {s.key: s for s in db.scalars(select(Specialization))}
        self.depts = {d.key: d for d in db.scalars(select(Department))}
        self.names = dict(db.execute(select(Agent.id, Agent.persona_name)).all())

    def species_ref(self, key: str) -> dict[str, Any] | None:
        s = self.species.get(key)
        if s is None:
            return {"key": key, "name": key, "category": "custom", "known": False} if key else None
        return {"key": s.key, "name": s.name, "category": s.category, "user_created": s.user_created, "known": True}

    def spec_refs(self, keys: list[str]) -> list[dict[str, Any]]:
        return [{"key": k, "name": self.specs[k].name if k in self.specs else k, "custom": k not in self.specs} for k in keys or []]

    def dept_ref(self, key: str) -> dict[str, Any] | None:
        d = self.depts.get(key)
        return {"key": d.key, "name": d.name} if d else ({"key": key, "name": key} if key else None)


def observation(a: Agent) -> dict[str, Any]:
    """Whether G-SUS can actually see this agent working — reported openly, never assumed."""
    last = _aware(a.last_active_at)
    if a.lifecycle not in ("ACTIVE",):
        return {"state": "not_active", "note": f"Lifecycle {a.lifecycle}: not accepting missions.", "last_active_at": last}
    if a.status != "active":
        return {"state": "suspended", "note": "Suspended by an administrator.", "last_active_at": last}
    if last is None:
        return {"state": "never_observed", "note": "No task has run yet — nothing to observe.", "last_active_at": None}
    if _now() - last > OBSERVED_WINDOW:
        return {"state": "offline", "note": f"No activity for {(_now() - last).days} days — reported as not currently observed.",
                "last_active_at": last}
    return {"state": "observed", "note": P.TRACE_WARNING, "last_active_at": last}


def achievements(a: Agent, onboarding: dict[str, Any] | None = None) -> list[str]:
    """Computed from recorded outcomes only — nothing is awarded that the logs do not show."""
    out = []
    ok = a.tasks_succeeded or 0
    # "tasks", not "missions": the counters also count sub-steps such as a seat in a council
    for n, label in ((1, "First task completed"), (10, "10 tasks completed"), (100, "100 tasks completed")):
        if ok >= n:
            out.append(label)
    if ok >= 10 and not (a.tasks_failed or 0):
        out.append("No failed tasks (10+)")
    tests = (onboarding or {}).get("tests") or {}
    capability = not str(tests.get("basis", "")).startswith("installation check")   # "Run test" on an original checks the install
    if capability and tests.get("passed") and tests.get("passed") == tests.get("total"):
        out.append("Onboarding capability checks passed")
    install = (onboarding or {}).get("install") or {}
    if install.get("ready"):
        out.append("Installed and ready")
    return out


def card(a: Agent, lk: Lookups, latest: dict[int | str, Any] | None = None) -> dict[str, Any]:
    sp = lk.species_ref(a.species_key)
    specs = lk.spec_refs(a.specializations or [])
    display = " · ".join(x for x in [a.persona_name or a.name, sp["name"] if sp else "Unassigned species",
                                     specs[0]["name"] if specs else (a.title or a.name)] if x)
    return {"id": a.id, "persona_name": a.persona_name or a.name, "role_name": a.name, "title": a.title or a.name,
            "display": display, "species": sp, "specializations": specs, "department": lk.dept_ref(a.department_key),
            "rank": a.rank, "lifecycle": a.lifecycle, "status": a.status, "custom": a.custom, "source": a.source,
            "supervisor": {"id": a.supervisor_id, "name": lk.names.get(a.supervisor_id) or a.supervisor_id} if a.supervisor_id else None,
            "description": a.description, "purpose": a.purpose, "traits": a.traits or [],
            "skills": a.skills or [], "latest_mission": (latest or {}).get(a.id), "achievements": achievements(a, a.onboarding),
            "observation": observation(a), "permission_level": a.permission_level,
            "performance": {"succeeded": a.tasks_succeeded, "failed": a.tasks_failed, "blocked": a.tasks_blocked,
                            "last_active_at": _aware(a.last_active_at)}}


def latest_missions(db: Session, ids: list[str] | None = None) -> dict[str, dict[str, Any]]:
    q = select(Task.agent_id, func.max(Task.id)).group_by(Task.agent_id)
    if ids is not None:
        q = q.where(Task.agent_id.in_(ids))
    last = dict(db.execute(q).all())
    out: dict[str, dict[str, Any]] = {}
    if last:
        for t in db.scalars(select(Task).where(Task.id.in_(list(last.values())))):
            out[t.agent_id] = {"id": t.id, "type": t.type, "status": t.status, "created_at": _aware(t.created_at)}
    return out


# ------------------------------------------------------------------------------------------------- listing
SORTS = {"name": lambda c: (c["persona_name"] or "").lower(),
         "rank": lambda c: (_RANK_ORDER.get(c["rank"], 99), (c["persona_name"] or "").lower()),
         "performance": lambda c: (-(c["performance"]["succeeded"] or 0), (c["persona_name"] or "").lower()),
         "activity": lambda c: (-(c["performance"]["last_active_at"].timestamp() if c["performance"]["last_active_at"] else 0),
                                (c["persona_name"] or "").lower())}
_RANK_ORDER = {"Custom": 0, "Council Member": 1, "Department Lead": 2, "Advisor": 3, "Team Lead": 4, "Senior Specialist": 5,
               "Specialist": 6, "Junior Agent": 7}


def list_cards(db: Session, *, q: str = "", department: str = "", specialization: str = "", species: str = "",
               status: str = "", sort: str = "name", include_archived: bool = False) -> list[dict[str, Any]]:
    """Everyone in one register — filters narrow it; nothing groups agents by race."""
    stmt = select(Agent)
    if not include_archived and status != "ARCHIVED":
        stmt = stmt.where(Agent.lifecycle != "ARCHIVED")
    if department:
        stmt = stmt.where(Agent.department_key == department)
    if species:
        stmt = stmt.where(Agent.species_key == species)
    if status:
        stmt = stmt.where(or_(Agent.lifecycle == status.upper(), Agent.status == status.lower()))
    if q:
        like = f"%{q.lower()}%"
        stmt = stmt.where(or_(func.lower(Agent.persona_name).like(like), func.lower(Agent.name).like(like),
                              func.lower(Agent.title).like(like)))
    agents = list(db.scalars(stmt))
    if specialization:  # JSON list column: filtered in Python (portable — no JSON equality in SQL)
        agents = [a for a in agents if specialization in (a.specializations or [])]
    lk = Lookups(db)
    latest = latest_missions(db, [a.id for a in agents])
    cards = [card(a, lk, latest) for a in agents]
    return sorted(cards, key=SORTS.get(sort, SORTS["name"]))


def facets(db: Session) -> dict[str, Any]:
    lk = Lookups(db)
    rows = list(db.scalars(select(Agent).where(Agent.lifecycle != "ARCHIVED")))
    count = lambda xs: {k: xs.count(k) for k in sorted(set(xs))}  # noqa: E731
    return {"departments": [{"key": d.key, "name": d.name, "count": sum(1 for a in rows if a.department_key == d.key),
                             "manager_id": d.manager_id} for d in lk.depts.values()],
            "species": [{"key": k, "name": (lk.species[k].name if k in lk.species else k), "count": v}
                        for k, v in count([a.species_key for a in rows if a.species_key]).items()],
            "specializations": [{"key": k, "name": (lk.specs[k].name if k in lk.specs else k), "count": v}
                                for k, v in count([s for a in rows for s in (a.specializations or [])]).items()],
            "statuses": count([a.lifecycle for a in rows]), "ranks": P.RANKS, "total": len(rows)}


# ------------------------------------------------------------------------------------------------- profile
def chain_of_command(db: Session, a: Agent) -> list[dict[str, Any]]:
    out, seen, cur = [], {a.id}, a
    while cur.supervisor_id and cur.supervisor_id not in seen:
        sup = db.get(Agent, cur.supervisor_id)
        if sup is None:
            out.append({"id": cur.supervisor_id, "name": cur.supervisor_id, "missing": True})
            break
        out.append({"id": sup.id, "name": sup.persona_name or sup.name, "title": sup.title or sup.name})
        seen.add(sup.id)
        cur = sup
    return out


def permissions_view(db: Session, a: Agent) -> dict[str, Any]:
    """What the agent may actually do — read from permission_level, grants and budgets. Race/rank/personality: nothing."""
    lvl = a.permission_level
    allowed = sorted(k for k, v in permissions.ACTION_LEVELS.items() if int(v) <= lvl and v < permissions.APPROVAL_THRESHOLD)
    approval = sorted(k for k, v in permissions.ACTION_LEVELS.items() if v >= permissions.APPROVAL_THRESHOLD)
    grants = [{"tool": g.tool, "operations": g.operations, "enabled": g.enabled, "expires_at": _aware(g.expires_at),
               "max_calls_per_day": g.max_calls_per_day}
              for g in db.scalars(select(ToolGrant).where(ToolGrant.subject_kind == "agent", ToolGrant.subject_id == a.id))]
    return {"permission_level": lvl, "allowed_actions": allowed, "approval_required_actions": approval, "tool_grants": grants,
            "tool_suggestions": a.tool_suggestions or [], "daily_token_budget": a.daily_token_budget,
            "tokens_today": a.tokens_today, "not_to_do": (a.mission or {}).get("not_to_do", []),
            "note": "Race, rank, title, personality and relationships grant nothing. Access comes only from the permission "
                    "level and Tool Gateway grants, set through governance; LEVEL 4–5 actions always need a human approval."}


def profile(db: Session, a: Agent) -> dict[str, Any]:
    lk = Lookups(db)
    base = card(a, lk, latest_missions(db, [a.id]))
    sp = lk.species.get(a.species_key)
    subs = [{"id": s.id, "name": s.persona_name or s.name, "title": s.title or s.name}
            for s in db.scalars(select(Agent).where(Agent.supervisor_id == a.id, Agent.lifecycle != "ARCHIVED"))]
    rels = []
    for r in db.scalars(select(AgentRelationship).where(or_(AgentRelationship.source_agent_id == a.id,
                                                            AgentRelationship.target_agent_id == a.id))):
        other = r.target_agent_id if r.source_agent_id == a.id else r.source_agent_id
        rels.append({"id": r.id, "type": r.relationship_type, "with": {"id": other, "name": lk.names.get(other, other)},
                     "direction": "out" if r.source_agent_id == a.id else "in", "description": r.description})
    current = [{"id": t.id, "type": t.type, "status": t.status, "created_at": _aware(t.created_at)}
               for t in db.scalars(select(Task).where(Task.agent_id == a.id, Task.status.in_(ACTIVE_TASK)).order_by(Task.id.desc()).limit(20))]
    history = [{"id": t.id, "type": t.type, "status": t.status, "created_at": _aware(t.created_at),
                "finished_at": _aware(t.finished_at)}
               for t in db.scalars(select(Task).where(Task.agent_id == a.id).order_by(Task.id.desc()).limit(25))]
    versions = [{"version": v.version, "note": v.note, "changed_by": v.changed_by, "changed_at": _aware(v.changed_at)}
                for v in db.scalars(select(AgentVersion).where(AgentVersion.agent_id == a.id).order_by(AgentVersion.version.desc()).limit(30))]
    calls = db.scalar(select(func.count(LLMCall.id)).where(LLMCall.agent_id == a.id)) or 0
    done = (a.tasks_succeeded or 0) + (a.tasks_failed or 0) + (a.tasks_blocked or 0)
    finished = (a.tasks_succeeded or 0) + (a.tasks_failed or 0)
    return base | {
        "identity": {"persona_name": a.persona_name or a.name, "alt_names": a.alt_names or [], "title": a.title or a.name,
                     "traits": a.traits or [], "personality": a.personality,
                     "note": "Personality shapes expression and priorities — never security, permissions or tool access."},
        "race": {"species": base["species"], "folklore_excerpt": excerpt(sp.folklore) if sp else "",
                 "canon_excerpt": excerpt(sp.canon) if sp else "", "article": f"/bestiary/{a.species_key}" if a.species_key else None,
                 "note": "Race is an identity dimension; it does not limit what the agent can be trained to do."},
        "job": {"description": a.description, "mission": a.mission or {}, "title": a.title or a.name},
        "tools": {"skills": a.skills or [], "suggestions": a.tool_suggestions or []},
        "hierarchy": {"department": base["department"], "rank": a.rank, "chain_of_command": chain_of_command(db, a)},
        "subordinates": subs,
        "permissions": permissions_view(db, a),
        "current_missions": current,
        "history": {"tasks": history, "versions": versions},
        "results": {"succeeded": a.tasks_succeeded, "failed": a.tasks_failed, "blocked": a.tasks_blocked,
                    # blocked (kill switch, budget, missing credentials or model) is an environment outcome, not failure
                    "success_rate": round((a.tasks_succeeded or 0) / finished, 3) if finished else None,
                    "tokens_total": a.tokens_total, "cost_total_usd": a.cost_total_usd, "model_calls": calls,
                    "onboarding": _onboarding_now(db, a),
                    "note": "Counts from recorded tasks. Success rate = succeeded ÷ (succeeded + failed); blocked tasks are "
                            "shown apart. Model calls count every attempt, including failed ones and calls outside tasks."},
        "abilities": abilities_view(db, a),
        "participation": participation(a.id),
        "track_record": track_record(db, a),
        "communication": {"styles": a.communication_style or [], "languages": a.languages or []},
        "relationships": rels,
        "trace": {"tasks_traced": done, "observation": observation(a)},
        "original": is_original(a.id),
    }


# ------------------------------------------------------------------------------------------------- G-SUS support
_WORD = re.compile(r"[a-zåäöéü0-9+#.'/-]+")


def find_agents(db: Session, text: str, *, limit: int = 5, only_active: bool = True) -> list[dict[str, Any]]:
    """Who can do this? Scores agents by specialization keywords, names and descriptions (deterministic, explainable)."""
    words = set(_WORD.findall(text.lower()))
    low = text.lower()
    lk = Lookups(db)
    scored = []
    for a in db.scalars(select(Agent).where(Agent.lifecycle != "ARCHIVED")):
        if only_active and (a.lifecycle != "ACTIVE" or a.status != "active"):
            continue
        why, score = [], 0.0
        for k in a.specializations or []:
            sp = lk.specs.get(k)
            hits = [kw for kw in (sp.keywords if sp else [k]) if (kw in words if " " not in kw else kw in low)]
            if hits:
                score += 2 + len(hits)
                why.append(f"{sp.name if sp else k}: {', '.join(hits[:3])}")
        hay = f"{a.title} {a.name} {a.description} {a.purpose}".lower()
        overlap = [w for w in words if len(w) > 3 and w in hay]
        if overlap:
            score += 0.5 * len(overlap)
            why.append("role/description: " + ", ".join(sorted(overlap)[:4]))
        if score:
            scored.append((score, a, why))
    scored.sort(key=lambda x: (-x[0], x[1].id))
    latest = latest_missions(db, [a.id for _, a, _ in scored[:limit]])
    return [card(a, lk, latest) | {"match": {"score": round(s, 2), "why": why}} for s, a, why in scored[:limit]]


def identity_line(db: Session, agent_id: str) -> str:
    a = db.get(Agent, agent_id)
    if a is None:
        return agent_id
    lk = Lookups(db)
    return card(a, lk)["display"]
