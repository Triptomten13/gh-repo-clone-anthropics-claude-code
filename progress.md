# Progress — current state (2026-11-26)

## Done and verified

| Area | Evidence |
|---|---|
| Commerce platform (agents, engines, approvals, connectors, dashboard) | pytest, browser checks (Phase 1) |
| Rocky Flare + Field Operations | pytest, browser checks (Phase 2) |
| Master evolution: AI core, Archive, Archivum tools, G-sus head orchestrator, security hardening, dev tooling, new UI | pytest, evals 1.0, PostgreSQL smoke, browser checks |
| Admin access: first-run setup, `python -m app.cli`, Users & access UI, token revocation | `test_daemon.py`, manual CLI run |
| DAEMON CORE: hardware manager, verified model library, llama.cpp runtime, profiles, offline mode, internal AI API, prompts, tools, workers, recovery, fine-tuning feasibility | `test_daemon.py`, Independence Tests A–G **all passed** with real models (docs/INDEPENDENCE_TESTS.md, incl. two failed runs and why) |
| **Local deep reasoning** (owner decision: deep reasoning required, Swedish not): Qwen3 4B in a `deep` slot, two-phase thinking with a budget, incomplete reasoning flagged, working notes kept apart, self-consistency voting, Chamber → Deep reasoning | benchmark 17/17 (deep reasoning 7/7 vs 1–2/7 for the small models); Independence Tests A (self-consistency) and B (offline) solve multi-step problems |
| **DAEMON HYPERINTELLIGENCE**: audit + baseline, telemetry, memory-aware residency + resource modes, rules-first orchestrator (`/api/ai/ask`), deterministic solvers, L1/L2/L3/L4 caches, internet research (10 official sources, QUICK/STANDARD/DEEP, citations, contradictions), monitors, retention, Performance Engineering Agent, delegation report, Control Center + Research pages | `test_hyper.py`, measured before/after (docs/HYPERINTELLIGENCE.md §3), routing eval 30/30 + held-out 12/12, 13-scenario system benchmark |
| **Cross-platform** (desktop, tablet, phone, installable PWA): same-origin API through the web server, live events over HTTP, mobile tab bar + page drawer, accessible dialogs, touch/keyboard/safe-area fixes, offline honesty, run scripts (`make dev`, `make dev-lan`, `scripts/health.sh`) | Playwright: unit, device workflows (desktop/iPad/iPhone/Android emulation), 27 pages × 11 sizes, axe, PWA, performance (docs/CROSS_PLATFORM.md); no physical device yet |
| **Governed AI control plane** (docs/CONTROL_PLANE.md): policy decision/enforcement point with 5 approval categories and mandatory floors; approvals bound to arguments, expiring, single use, four eyes, revocable, delegable; governed governance changes; deny-by-default Tool Gateway (per agent/workflow/role/operation, user-bounded agents, scoped credentials, redaction, atomic budgets); Knowledge Vault classification + inherited collection access + verified deletion; classification-aware routing; runs + replay; release gates on prompt/model activation; model/tool budgets; AIR_GAPPED egress guard; 10 roles with separation of duties; hash-chained audit with triggers, verification, signed export, governed retention; runs/replay for tasks, Ask and G-sus runs; Governance & Audit page | `test_control_plane.py` (all 20 acceptance criteria), PostgreSQL smoke + concurrency checks, migrations 0006–0010 up/down/up on SQLite and PostgreSQL, Playwright (governance page on 4 devices, responsive + axe matrices) |
| **Public launch** (docs/PUBLIC_LAUNCH.md): separate public demo (DEMO_MODE: temporary visitor sessions, sample data + sample vault, catalog-only workflows, action budgets, forced offline, setup disabled, scheduled reset), landing page, public status page, Demo Center with source labels, `/ready` `/api/version` `/api/status`, all-in-one image + start script, compose demo profile, Render Blueprint, manual deploy workflow, page CSP | demo suite 10/10 (local stack, image layout here, built container in CI), 15 backend tests, CI run 29 green incl. `demo-image`; **not deployed** (no hosting account here) |
| **Creative Intelligence** (docs/CREATIVE_INTELLIGENCE.md): Creative Tournament Mode (candidates from several models, independent critics, synthesis, targeted revision, hard budgets, stop conditions), provider selection with 10 routing modes on the existing router, rule-based quality checks (≥ 60 % weight) + critics, versioned benchmark profiles with staleness, Creative Director agent, G-sus delegation, Creative Intelligence Center (`/creative`), migration 0011 | `test_creative.py` (18 acceptance criteria + 10 more), PostgreSQL smoke, Playwright (CI run 34), three real local-model runs: mechanics verified, but **no quality gain over the best single model** on this hardware (§7) |
| **Autonomy** (docs/AUTONOMY.md): Model Hunter (HF discovery, pre-download screening, governed verified acquisition), Model Championship (same tasks/hardware/run, greedy decoding, attribution against controls), Devil's Advocate (rule layer, independent-family model review, calibration, agreement monitor, G-SUS plan review), Account Vault (grants not secrets, four eyes, audit, revoke) | `test_autonomy.py` (17), e2e autonomy spec, migration 0012 SQLite + PostgreSQL, real runs: 60 repos screened, 1 model acquired, 4 championships |
| **Completion round** (docs/COMPLETION_AUDIT.md — finish before adding): measured audit (crawler of every page and tab, endpoint map); approved governance changes can now be applied (was impossible from the interface); approval lifecycle, policy history/rollback/disable, budget removal, audit retention, Vault collections and document access, ledger entry reachable; deep links between agents, tasks, runs, approvals, tournaments, documents; permission-aware global search; attention-first command center; settings map | `test_completion.py`, `tests/e2e/completion.spec.ts` (desktop + phone), responsive/a11y/CSP/PWA/performance matrices with data, re-crawl |
| **Astral Personnel, The Bestiary, Custom Agent Creator** (docs/PERSONNEL.md): one shared register on the existing `agents` table (race, specialization, role, rank, department, personality as separate dimensions; functional departments; identities for all 65 agents across 64 races; chain of command to G-SUS); The Bestiary (102 entries, folklore/fiction/canon/cultural care apart, 37 real works as further reading, 49 specializations, new beings via API); one creation pipeline for G-SUS chat, Bestiary, Personnel, API, admin (AI via the gateway + labelled rules fallback, duplicates, validation, governance defaults, onboarding checks, lifecycle, versions); G-SUS proposal card, "who can…", delegation to custom agents; migration 0013 | `test_personnel.py` (36), full backend suite, PostgreSQL smoke + 0013 up/down/up on SQLite and PostgreSQL, Playwright personnel journeys on 4 device profiles (24), axe desktop + phone; behavioural onboarding checks verified only with scripted models (no real-model run yet); committed, not deployed |
| **Owner changes 2026-11-07** (D-027): Archivum removed from the app (page, menu, links, G-SUS canon checks; data kept); the 65 original agents restored on every start (missing / broken / impossible states), valid edits and pauses kept, "Restore original identity" action | `test_personnel.py` (38), full backend suite, tsc + build |
| **The 65 originals installed and ready** (D-028): every start migrates the database itself (empty / older / damaged-by-create_all / unrevisioned states; refuses rather than guesses), install record with 8 checks per original, 48 documented abilities runnable from the profile through the governed task path (repeat requests reused, "Run again" audited), persona seats, measured track record (blocked apart, "practised" needs volume, no hand-set *measured* skills), corrected success rates and counters, HQ divisions built from the 15 functional departments | `test_ready.py` (20), `test_schema_start.py` (11), full backend suite 360 passed, PostgreSQL smoke + start-up migration on PostgreSQL (empty / current / damaged / 3 processes), Playwright personnel + navigation journeys desktop + phone, unit, axe desktop + phone incl. profile and HQ (32 passed, 1 skipped: needs a chat model); adversarial review (4 dimensions, each finding verified) — all confirmed findings fixed; committed and pushed; not deployed |
| DAEMON COST INTELLIGENCE: registry, credentials, routing, quota backoff, spend limits, caches, benchmarks, dashboard, proposals | `test_daemon.py`, real benchmark runs on two local models |
| Backup / restore | round-trip + tamper refusal tested (docs/BACKUP_RECOVERY.md) |
| Docs restructure | docs/ holds architecture, AI system, knowledge, agents, security, design system, decisions, testing, roadmap, DAEMON, cost, install, backup |

Totals (2026-11-26): 360 backend tests pass; ruff clean; tsc + production build pass; Playwright unit + personnel + navigation
(desktop, phone) + axe 32 passed, 1 skipped; PostgreSQL smoke passes.
Totals (2026-11-07): 327 backend tests pass; ruff clean; tsc + production build pass; Playwright desktop + unit 39 passed
(1 skipped: needs a chat model), personnel journeys 24/24 on 4 device profiles, axe matrix incl. the new pages passes.
Earlier (2026-11-06): Playwright 121 passed (Chromium: unit, 4 device profiles, matrices incl. /autonomy) and WebKit + Firefox
green (CI); public demo suite 10/10; migrations 0001–0011 verified on SQLite and PostgreSQL; PostgreSQL smoke passes; Independence Tests A–G pass with real local models (2026-11-06T05:10Z).
CI was red from the cost-intelligence phase until 2026-11-06 (`cryptography` undeclared) — fixed; CI run 29 green.

## Measured facts worth remembering

* CPU-only host (4 vCPU, 16.9 GB): Qwen2.5 1.5B ~0.8 s per classification, 6–10 s per short chat answer; Qwen2.5 0.5B
  ~0.4 s; Qwen3 4B reasoning ~4–5 tokens/s, ~1 min average per multi-step problem, up to ~5 min.
* 17-task benchmark: 0.5B 11/17 (deep reasoning 1/7), 1.5B 11/17 (2/7), Qwen3 4B 17/17 (7/7).
* A single reasoning sample can be wrong: Qwen3 4B answered −40 instead of 80 on a margin problem (reproducibly in a
  fresh process); self-consistency (3 samples) outvoted it 2/3. Use `samples` + human review for consequential answers.
* The 1.5B model once invented a fact about the company when asked offline; the identity prompt now limits what G-SUS
  may claim about itself.

* Creative tournaments on local models (Swedish song, 3 runs): every synthesis and revision was rejected and the result
  was always Qwen3 4B's draft (0.81–0.83) — 12–17× the time of the single draft for the same text. The same 8B critic
  scored identical text 0.11 and 0.38 in two runs: model critics are noisy, rule checks carry ≥ 60 % of the score.

* Archive search (retrieval only): 454 ms → 3.8 ms at 2 000 chunks, 5.9 s → 22 ms at 20 000, identical rankings
  (in-memory index, docs/perf/archive-*.json).
* Hot paths after optimisation: page view 24 → 10.6 ms (28 → 7 SQL), agents list 124 → 3 SQL, cost dashboard 563 → 186 ms
  at 20k rows; model reloads 5 → 3 in a mixed sequence. Cold model reads run at 14 MB/s on this disk.

## Not done / blocked (honest list)

* Live external connectors (YouTube, Reddit, eBay, Etsy, Shopify) — implemented against official APIs, never exercised
  live (no credentials here).
* Anthropic models — adapter tested with fakes only; no key in this environment.
* Docker images are not built in this environment (no Docker daemon); CI builds and runs the all-in-one image and
  validates the compose file (run 29). The private two-container images (backend/frontend Dockerfiles) are not built in CI yet.
* The public demo is not deployed: no hosting account here (docs/PUBLIC_LAUNCH.md §11 lists the owner's steps).
* Multimodal (speech, vision, OCR) — the orchestrator classifies image/audio requests and answers "unavailable" honestly.
* General web search — Brave adapter exists but is off (no key); research uses the 10 official keyless APIs only.
* Provider-verification research connector, LoRA/fine-tuning (needs GPU + training stack), multi-worker task queue
  (one process; background work runs in threads).
* Wikipedia rate-limits this host's shared egress IP intermittently (429/403 measured); research falls back to other
  sources and reports the failure instead of hiding it.
* Creative Intelligence gaps (CREATIVE_INTELLIGENCE.md §8): no verified free tier, no external creative provider
  exercised live, no image/audio/video generation, research-assisted creation not wired in, no human rating UI, quality
  gain from tournaments not demonstrated on local models.
* Archivum canon content — none exists in the repository; nothing is invented.
* Control plane gaps (CONTROL_PLANE.md §5): no declarative workflow engine (workflows are code), SSO designed but not
  built, no OpenTelemetry export, no per-run RAM/energy attribution, no PDF audit report or trusted timestamps; the page
  Content-Security-Policy still allows inline scripts (Next.js needs them without per-request nonces).

## Next sensible steps

1. Run `python scripts/independence_test.py` and `scripts/verify.sh` on the production host.
2. On stronger hardware, benchmark Qwen3 8B (already catalogued and installed here) for the deep slot; with an authorised
   Anthropic key, BALANCED sends deep work to Claude Opus 5.5 first — compare cost per success before choosing.
3. Configure connectors with real credentials one at a time and verify each against its live API.
