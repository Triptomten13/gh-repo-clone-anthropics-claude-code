# Decision records

Short records of decisions that shape the system. Newest first.

### D-028 · 2026-11-26 · The 65 originals come installed and ready; "learning" is a measured record
Owner's request: the 65 original agents should come "pre-installed", ready to start working, learning and developing.
* **Every start migrates the database itself** (`db.migrate_to_head`, called by the app lifespan and `python -m app.cli`):
  no manual `alembic upgrade head` any more, whatever starts the app (`make dev`, `scripts/dev.sh`, Docker, Render, the
  e2e stack, a plain uvicorn). Empty → upgrade; at head → nothing; older revision → upgrade. A database damaged by the
  former create_all start (later tables made early, columns missing) is repaired only when those early tables are empty;
  if any hold rows the start stops, names them and changes nothing. Tables without a revision are stamped when complete,
  otherwise the start stops. The whole migration is one transaction (SQLite: `BEGIN IMMEDIATE` on a dedicated
  connection, PostgreSQL: plus an advisory lock), so an interrupted start leaves nothing behind and processes starting
  together wait for each other. Docker, the all-in-one image and restore run the same code (`python -m app.cli migrate`)
  instead of the bare Alembic command. `init_db`
  (create_all) remains only for the test fixtures and the demo reset.
* **An install record per original**, written by the seed on every start and stored only when a result changes: eight
  checks (identity, department, reporting line to G-SUS, registered in the orchestrator, has work it can do, catalogue
  entry, limits, status). "Run test" on an original now runs these checks — it used to run a creator check that always
  failed for code agents.
* **Abilities**: the 48 task types routed to 29 code agents are documented in `personnel/abilities_data.py` (a test keeps
  it identical to the orchestrator's routes) and can be started from the profile by an admin or operator. They go through
  `orchestrator.submit` like any task: budgets, kill switch, dedupe, the agent's own checks and approval requests, audit.
  The same request that is still running or succeeded within the dedupe window is shown instead of being repeated (its
  side effects — a store draft, an approval request, model spend — happen once); **Run again** starts a new one on
  purpose and the audit records it.
  Abilities that start elsewhere (e.g. evaluating an experiment) link there. The 36 persona specialists have no task
  types; their profile says where they take part (creative council, panel, structured discussion, field brand factory).
* **Learning is shown as it is**: no agent changes its behaviour from experience. The profile shows a *track record* from
  stored tasks only — weekly succeeded / failed / blocked, success rate = succeeded ÷ (succeeded + failed), duration,
  retries, tokens, cost. A skill shows as *practised* after ≥ 10 finished runs on ≥ 2 days with ≥ 2 distinct inputs; that
  never rewrites the skill. Skill basis is always *assigned* when set by a person or a model (*tested* / *measured* are
  refused). Self-evaluation proposes changes only from ≥ 5 finished tasks in 30 days, blocked excluded.
* **Numbers corrected**: blocked tasks no longer count as failures in success rates; tasks interrupted by a restart count
  as failed; achievements say "tasks" (they count tasks, not missions).
* **Demonkoncernen HQ** keeps its 8 divisions as an overview, but each division's members are now the agents of its
  functional departments (all 15 mapped, each once), so HQ and Personnel list the same people. Archivum counts were
  removed from the Archive card (D-027). Departments created later, and agents without a department, appear under an
  extra *Other departments* division, so nobody drops out of HQ; department names come from the database (renames show).
* **Reviewed adversarially** before release (database start, governance, honesty of numbers, interface); every confirmed
  finding was fixed and has a test: atomic SQLite migrations, one start-up path for Docker and restore, repeat runs
  reused, live install status, blocked work never shown as runs or failures, practised counted per skill, whole UTC
  weeks, correct week totals in the chart, readable validation errors, no Run on a paused agent.

### D-027 · 2026-11-07 · Archivum removed from the app; the 65 originals are guaranteed on every start
Owner's decisions.
* Archivum (canon works, timeline, contradiction checks) "doesn't fit": its page, menu entry and links are removed, and
  G-SUS no longer plans canon checks (Watchman mode now adds only the risk review). The tables and `/api/archivum/*` stay
  so no data is destroyed; a migration can drop them later if wanted. The Archive (documents) is unaffected.
* The 65 original agents are the default organisation on every start: a missing row is recreated, an empty or broken
  identity (no name, unknown race or department, missing supervisor) and an impossible lifecycle (an original drafted or
  archived) are restored to the original. Valid human edits and pauses are kept; "Restore original identity" (profile,
  `POST /api/personnel/agents/{id}/restore`) resets one on request, versioned, without touching its permissions.

### D-026 · 2026-11-07 · One personnel register; identity is never authority; one creation pipeline
Owner's specifications "Astral Personnel & Governed Autonomy" and "Custom Agent Creator".
* Race, specialization, role, rank, department and personality are separate columns on the EXISTING `agents` table
  (migration 0013) — no parallel registry. Departments are functional; no view groups agents by race.
* Identity grants nothing: permissions come only from `permission_level` and Tool Gateway grants. New agents start at
  level 1; levels 2–3 are a RESTRICTED approval (`personnel.permission_level`, four eyes, single use) applied from
  Approvals; levels 4–5 cannot be requested. Rank, title, traits and relationships are character colour.
* One creation service (`app/personnel/creator.py`) behind G-SUS chat, The Bestiary, Personnel, the API and admin; the
  three UI entry points are tested to run the same 22 recorded steps. G-SUS proposes in chat and creates only when the
  person approves the card.
* "ACTIVE" only after the onboarding checks: configuration checks must pass; behavioural checks need a model and are
  recorded as skipped (never as passed) without one. AI-written skills are flagged and Unverified.
* The Bestiary keeps folklore (our summary), fiction, system canon and cultural care in separate fields, with real works
  as further reading; new beings are data, not code.

### D-025 · 2026-11-07 · Measure models ourselves, challenge every important decision, never hand a secret to a model
Owner's priorities: the Model Hunter measures on this hardware and our tasks (not leaderboards); the Devil's Advocate
can challenge G-SUS and must not just agree; the Account Vault gives agents autonomy without spreading secrets.
* Discovery screens deterministically before any download; popularity is metadata, never evidence. Acquisition needs a
  Devil's Advocate review and a second person's approval, and goes through the existing verified installer.
* Championships decode greedily and attribute changes: unchanged models are controls whose own movement is the noise
  floor; only a new or changed model leading by more than that floor is "smarter / faster / cheaper". (The first two real
  championships, sampled at temperature 0.2, reported progress that was sampling noise.)
* The Devil's Advocate's first layer is rule-based so no model can talk it into agreeing; a model from a different
  family may add evidence-backed concerns but can never block; blocking is reserved for policy and security; its
  calibration and agreement rate are measured and shown.
* Agents get tool grants that name a Vault account, never the secret; sign-ups are done by a person.

### D-024 · 2026-11-06 · Finish before adding: approved changes are applied by repeating the original request
Owner's principle for this round: complete and connect what exists before building new features (docs/COMPLETION_AUDIT.md).
A governed change is applied through `POST /api/approvals/{id}/apply`, which repeats the stored request through the
ORIGINAL endpoint, so the caller's permission, the policy decision, payload binding, four eyes, expiry, single use and
revocation are checked again — there is no second code path that could drift from the first. Search and the attention
list reuse each module's own permission rule instead of a new one. Each setting keeps one home; the settings map only
reads and links.

### D-023 · 2026-11-06 · Creative Tournament Mode on the existing router, with budgets and stop conditions first
Multi-model creative work (candidates → independent critics → synthesis → targeted revision) is built on the existing
router and policy: one per-model policy check shared with tier routing, `complete_on` for a chosen model, the platform's
budgets and traces on every call — no second provider layer. Every tournament has a hard budget and explicit stop
conditions (quality target, budget, time, diminishing returns, rounds) and hard caps (6 contestants, 3 critics, 40
calls): more models are never used just because they exist. Quality is ≥ 60 % rule-based checks so model opinions are
never the only evidence; a critic never grades its own output; a synthesis that is a paste-up or scores below the best
candidate is rejected. Paid spend above a small autonomous limit needs a human approval; making a provider routable is
a four-eyes governance change agents can never make. Revisit: research-assisted creation, splitting one task across
specialist models, a human rating UI, online discovery of new models.

### D-022 · 2026-11-06 · The control plane lives inside the application, enforced in code paths, not prompts
Governance (policy decisions, approvals, tool grants, Vault access, routing by classification, budgets, gates, egress,
audit chain) is a set of backend modules every consequential path calls — not a separate gateway service and not
instructions in prompts. Reasons: one process to secure and back up, and a check that sits in the code path cannot be
talked out of by a model. Governance changes are themselves RESTRICTED (a second person approves the exact change);
tightening applies at once. The audit trail is a keyed hash chain on the existing table with append-only triggers,
because a plain table is not immutable — tamper-*evidence* plus signed exports kept off-host, not a claim of
immutability. Kept: the existing auth (no new identity service; SSO designed, not built), the orchestrator, the
router. Revisit: an external policy engine (OPA) or workflow engine if non-developers must author policies or
workflows; WORM storage or trusted timestamps if evidence must survive a compromised host.

### D-021 · 2026-11-06 · One web app for every device: same-origin API, PWA, no wrapper
Phones could not use the app at all (no navigation; API at a build-time `localhost`). Fix in the web app itself: the
browser talks only to its own origin and the web server proxies to the backend; live events moved from WebSocket
(502 through the proxy) to an HTTP event stream; installable as a PWA. No Electron/Tauri (nothing needs native APIs;
a wrapper adds an update channel and attack surface) and no separate native app (one codebase, one API contract).
Revisit for iOS background push or OS-level integration.

### D-020 · 2026-11-05 · In-process Archive index, not a vector database (yet)
Measured: the per-query scan cost 0.45 s at 2 000 chunks and 5.9 s at 20 000. An in-memory index (BM25 postings + a
float32 matrix, numpy) brings that to 3.8 / 22 ms with identical rankings and no new service to run, secure or back up.
Freshness comes from a change token written in the same transaction as every chunk change, so it is correct across
processes. Revisit (pgvector / ANN) when the Archive outgrows memory — roughly beyond a few hundred thousand chunks.

### D-019 · 2026-11-05 · Conservative semantic answer reuse
Two similar questions are not the same question. L3 reuse requires a semantic embedder, cosine ≥ 0.95, the same scope and
task category, identical numbers and the same negation, and only verified (cited) answers are stored. Time-sensitive
questions never use it.

### D-018 · 2026-11-05 · Internet research through official APIs; the user is not identified to third parties
Research uses documented APIs (Wikipedia, arXiv, Crossref, GitHub, HN Algolia, PyPI, OSV, NVD, Hugging Face, RSS) within
their rate limits; general web search only through a keyed API. Search-result pages are not scraped. The User-Agent names
the software, not the owner. Long Retry-After ⇒ the host is paused, not hammered.

### D-017 · 2026-11-05 · Memory-aware model residency instead of "max 2 loaded"
Measured: cold weight reads 14 MB/s vs 6.5 GB/s from page cache; the fixed limit caused 5 reloads in a 7-call sequence.
Models now stay resident while RAM allows (reserve per mode), LRU-idle eviction only when room is needed, idle unload,
automatic LOW_MEMORY/EMERGENCY under pressure. Result: 3 loads, repeat calls 3–9× faster; RSS higher by design.

### D-016 · 2026-11-05 · Rules-first task routing
The orchestrator classifies requests with rules (no model call) and prefers deterministic solvers, caches and the Archive
before any model; research for current facts; deep model for multi-step reasoning; G-sus only for multi-agent work.
Evaluated: 30/30 on the tuned set, 12/12 on a held-out set.

### D-015 · 2026-11-05 · Self-consistency for deep answers that matter
**Context:** in the Independence Test environment a single sample of Qwen3 4B answered a margin problem with −40
instead of 80 (it counted the marketplace's cut as income) — reproducibly, because each fresh process starts from the
same sampling seed. **Decision:** `POST /api/ai/reason` takes `samples` (1–5): independent samples, majority vote on the
final answer, early stop once a majority is certain, agreement reported, "no majority" flagged as unreliable. Default 1
(it multiplies the time); recommended for anything consequential, alongside human review.

### D-014 · 2026-11-05 · Swedish is not a requirement; deep reasoning is
The owner decided Swedish-language quality is not needed and deep reasoning is. Swedish tasks were removed from the
benchmark; seven multi-step reasoning problems were added; a local reasoning model serves the deep tier.

### D-013 · 2026-11-05 · Local deep reasoning: Qwen3 4B in a `deep` slot, two-phase thinking with a hard budget
**Context:** 0.5B/1.5B models fail most multi-step problems; the host has no GPU (4B ≈ 4–5 tokens/s, 8B about half).
**Decision:** a separate `deep` slot (deep tier: local deep → local chat; external Opus first only in BALANCED/DEEP when
authorised) served by Qwen3 4B in thinking mode. Thinking runs as phase 1 up to `local.thinking_tokens` (default 1,536);
if the budget is hit the model is told to conclude and phase 2 produces the answer — the thinking-budget technique
described in the Qwen3 technical report. The answer is flagged `reasoning_complete: false` in that case. Working notes are returned separately and
labelled unverified; they are never mixed into the answer. Outside the deep slot Qwen3's `/no_think` switch keeps it
fast; JSON-schema calls never think. Deep-tier agent tasks get `DEEP_TASK_TIMEOUT_S` (900 s).
**Consequences:** real multi-step reasoning offline, at minutes per answer on this CPU; Qwen3 8B is catalogued for
better hardware.

### D-012 · 2026-11-05 · llama.cpp in-process as the default local runtime
**Context:** the host has 4 vCPU, 16.9 GB RAM, no GPU; independence requires local generation. **Decision:**
llama-cpp-python (MIT, prebuilt CPU wheel) inside the API process; GGUF Q4/Q8 models ≤ 4B; Ollama and
OpenAI-compatible servers supported as workers. **Consequences:** no extra daemon or port, simple deployment; one
process does inference (serialised per model, max two models loaded); scale-out by registering workers. vLLM/Kubernetes
rejected — no GPU, single host.

### D-011 · 2026-11-05 · Offline mode excludes, it does not merely deprioritise
External candidates are removed from every chain (recorded as `excluded_offline`) so no failure path can reach them.
Verified with a fake external key present (Independence Test B).

### D-010 · 2026-11-05 · Licence from the source's own metadata; commercial use only for permissive licences
Open weights ≠ unrestricted. `commercial_use = permitted` only for Apache-2.0/MIT/BSD; anything else is
`review_required`. Licence and sha256 are re-checked against the Hub right before download.

### D-009 · 2026-11-05 · One active credential per provider, owner attestation, encrypted at rest
Prevents key pools that could be used to evade rate limits; makes the human owner's authorisation explicit.

### D-008 · 2026-11-05 · Spend checks before the call, fail closed
A paid call that would exceed a limit — or whose spend cannot be verified — is not made. No silent charges.

### D-007 · 2026-11-05 · Token versioning for sessions
Stateless HMAC tokens carry the user's `token_version`; password reset, role change and disable bump it, revoking every
existing session without a session table.

### D-006 · 2026-11-05 · Admin CLI over a hidden web reset
Owner recovery uses shell access to the server (`python -m app.cli`), which already implies control of the machine,
instead of an unauthenticated reset endpoint.

### D-005 · Master evolution · Tiers, not models, in agent code
Agents request `fast/standard/deep`; routing decides. Enables local-first routing and model replacement without touching
agents.

### D-004 · Master evolution · Refusals are terminal
A provider refusal is reported, never re-routed to a less careful provider.

### D-003 · Master evolution · Untrusted-content envelope
All retrieved/external text reaches models XML-escaped inside `<untrusted_source>` with guard text; instructions inside
it carry no authority.

### D-002 · Master evolution · Evidentiary classes are separate fields, never merged
Facts, sources, interpretations, theories, hypotheses, speculation and fiction are labelled at ingestion and in answers.

### D-001 · Phase 1 · Human approval for LEVEL 4–5 actions
Spending, publishing, external messages, purchases, permission changes and irreversible actions require a human
`Approval`; agents cannot grant themselves permissions.
