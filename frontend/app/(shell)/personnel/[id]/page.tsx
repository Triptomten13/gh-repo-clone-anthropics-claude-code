"use client";
/** An agent's personnel file: identity, race, job, purpose, skills & tools, hierarchy, supervisor & subordinates,
 *  permissions & limits, current missions, history, results, communication style and relationships — plus the
 *  management actions. Identity edits are versioned; permissions and tool grants change only through governance. */
import Link from "next/link";
import { use, useState } from "react";
import { GovernedResult } from "@/components/governed";
import { ChipPicker, ClassLabel, LinesField, Sigil, SkillChip, SkillsEditor, Tests, checksTitle, fieldErrors, lc, readError } from "@/components/personnel";
import { TrackRecordBars } from "@/components/charts";
import { ProductPicker } from "@/components/flare";
import { Button, Card, Empty, ErrorBanner, PageHeader, Stat, StatusBadge } from "@/components/ui";
import { ago, api, pct } from "@/lib/api";
import { useApi, useMe, useRefreshOn } from "@/lib/hooks";

export default function Profile({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const p = useApi<any>(`/api/personnel/${id}`, [id]);
  useRefreshOn(["task"], p.reload);
  const me = useMe();
  const may = (perm: string) => !!me?.permissions?.includes(perm);
  const [busy, setBusy] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [editing, setEditing] = useState(false);
  const [confirmRestore, setConfirmRestore] = useState(false);
  const a = p.data;
  if (!a) return p.error ? <ErrorBanner error={p.error} /> : <div className="text-ink-3">Opening the personnel file…</div>;

  const act = async (label: string, f: () => Promise<any>, done?: (r: any) => string) => {
    setBusy(label); setErr(null); setMsg(null);
    try { const r = await f(); setMsg(done ? done(r) : `${label}: done.`); p.reload(); } catch (e) { setErr(readError(e)); } finally { setBusy(null); }
  };
  const lifecycle = (action: string) => act(action, () => api(`/api/personnel/agents/${id}/lifecycle`, { method: "POST", json: { action } }), (r) => `Now ${r.lifecycle}.`);
  const L = a.lifecycle as string;
  const perms = a.permissions;
  return (
    <div>
      <div className="mb-2 text-[12px] text-ink-3"><Link href="/personnel" className="underline decoration-dotted">Personnel</Link> / {a.persona_name}</div>
      <div className="mb-6 flex flex-wrap items-start gap-4">
        <Sigil species={a.species} name={a.persona_name} size={88} />
        <div className="min-w-0 flex-1">
          <PageHeader title={a.display} kicker={`${a.title} · ${a.rank}${a.department ? ` · ${a.department.name}` : ""}`}>
            <StatusBadge status={lc(L)} /><StatusBadge status={a.observation.state} />
            <span className="rounded border border-line px-1.5 py-0.5 font-mono text-[11px] text-ink-2" title="Permission level — set only through governance">level {a.permission_level}</span>
          </PageHeader>
          <p className="-mt-3 max-w-3xl text-[13px] text-ink-2">{a.purpose || a.description}</p>
          <p className="mt-1 text-[12px] text-ink-3">{a.observation.note}</p>
        </div>
      </div>
      <ErrorBanner error={err} />
      {msg && <div role="status" className="mb-3 rounded-md border border-good/40 bg-good/10 px-3 py-2 text-[13px] text-good">{msg}</div>}
      {may("agent.develop") && (
        <Card title="Manage" className="mb-4">
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" onClick={() => setEditing(!editing)}>{editing ? "Close editor" : "Edit agent"}</Button>
            {L === "ACTIVE" && a.id !== "gsus" && <Button busy={busy === "pause"} onClick={() => lifecycle("pause")}>Pause</Button>}
            {(L === "PAUSED" || L === "DISABLED") && <Button busy={busy === "resume"} onClick={() => lifecycle("resume")}>Resume</Button>}
            {["ACTIVE", "PAUSED", "READY", "FAILED", "APPROVAL_REQUIRED"].includes(L) && a.id !== "gsus" && <Button busy={busy === "disable"} onClick={() => lifecycle("disable")}>Disable</Button>}
            {a.custom && L !== "ARCHIVED" && <Button variant="danger" busy={busy === "archive"} onClick={() => lifecycle("archive")}>Archive</Button>}
            {L === "DRAFT" && <Button busy={busy === "submit"} onClick={() => lifecycle("submit")}>Submit for review</Button>}
            {L === "DRAFT" && <Link href={`/personnel/create?draft=${a.id}&source=${a.source}`} className="inline-flex items-center rounded-md border border-line-strong px-3 py-1.5 text-[13px] text-ink-2">Continue in the Creator</Link>}
            <Button busy={busy === "test"} onClick={() => act("test", () => api(`/api/personnel/agents/${id}/test`, { method: "POST" }), (r) => `${checksTitle(r)}: ${r.passed} passed, ${r.failed} failed, ${r.skipped} skipped.`)}>Run test</Button>
            {a.custom && ["READY", "FAILED"].includes(L) && <Button busy={busy === "onboard"} onClick={() => act("onboard", () => api(`/api/personnel/agents/${id}/onboarding`, { method: "POST" }), (r) => `Onboarding: ${r.summary} → ${r.lifecycle}.`)}>Run onboarding</Button>}
            {a.original && !confirmRestore && <Button onClick={() => setConfirmRestore(true)}>Restore original identity</Button>}
            {a.original && confirmRestore && <>
              <Button variant="danger" busy={busy === "restore"} onClick={() => { setConfirmRestore(false); act("restore", () => api(`/api/personnel/agents/${id}/restore`, { method: "POST" }), () => "Original identity restored — your edits are kept in the history."); }}>Confirm: restore original</Button>
              <Button onClick={() => setConfirmRestore(false)}>Keep my edits</Button></>}
            {a.custom && L === "ACTIVE" && <Button busy={busy === "evaluate"} onClick={() => act("evaluate", () => api(`/api/personnel/agents/${id}/evaluate`, { method: "POST" }), (r) => `Submitted evaluation tasks ${r.tasks.map((t: number) => `#${t}`).join(", ")}.`)}>Run evaluation tasks</Button>}
          </div>
          {editing && <Editor a={a} onSaved={() => { setEditing(false); setMsg("Saved — a new version was recorded."); p.reload(); }} />}
        </Card>
      )}
      <ReadyToWork a={a} canRun={may("work.run") && (me?.role === "admin" || me?.role === "operator")} onRan={(t) => { setMsg(`Started as task #${t} — it shows under Current missions and in the track record.`); p.reload(); }} />
      <TrackRecord tr={a.track_record} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="1 · Identity & personality">
          <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-[13px]">
            <dt className="text-ink-3">Name</dt><dd>{a.identity.persona_name}{a.identity.alt_names.length ? ` (also: ${a.identity.alt_names.join(", ")})` : ""}</dd>
            <dt className="text-ink-3">Role</dt><dd>{a.role_name}</dd>
            <dt className="text-ink-3">Traits</dt><dd className="flex flex-wrap gap-1">{a.identity.traits.length ? a.identity.traits.map((t: string) => <span key={t} className="rounded-full border border-violet/40 px-2 py-px text-[12px] text-violet">{t}</span>) : "—"}</dd>
          </dl>
          {a.identity.personality && <p className="mt-2 font-serif text-[13.5px] text-ink-2">{a.identity.personality}</p>}
          <p className="mt-2 text-[11.5px] text-ink-3">{a.identity.note}</p>
        </Card>
        <Card title="2 · Race & specialization">
          <div className="flex flex-wrap items-center gap-2 text-[13px]">
            {a.species ? <Link href={a.race.article} className="font-semibold text-ink underline decoration-dotted hover:text-violet">{a.species.name}</Link> : <span className="text-ink-3">species not set</span>}
            {a.species?.user_created && <ClassLabel kind="user_created" />}
          </div>
          {a.race.folklore_excerpt && <p className="mt-2 text-[12.5px] text-ink-2"><ClassLabel kind="folklore" /> {a.race.folklore_excerpt}</p>}
          {a.race.canon_excerpt && <p className="mt-1 text-[12.5px] text-ink-2"><ClassLabel kind="canon" /> {a.race.canon_excerpt}</p>}
          <div className="mt-2 flex flex-wrap gap-1.5">{a.specializations.map((s: any) => <span key={s.key} className="rounded border border-cyan/40 px-1.5 py-px text-[12px] text-cyan">{s.name}{s.custom ? " (custom)" : ""}</span>)}</div>
          <p className="mt-2 text-[11.5px] text-ink-3">{a.race.note}</p>
        </Card>
        <Card title="3 · Job description">
          <p className="text-[13px] text-ink-2">{a.job.description}</p>
          <Mission m={a.job.mission} />
        </Card>
        <Card title="4 · Purpose"><p className="font-serif text-[14px] text-ink">{a.purpose || "—"}</p></Card>
        <Card title="5 · Skills & tools">
          <div className="flex flex-wrap gap-1">{a.tools.skills.length ? a.tools.skills.map((s: any) => <SkillChip key={s.name} s={s} />) : <span className="text-[12.5px] text-ink-3">No skills recorded.</span>}</div>
          <div className="mt-3 text-[12px] text-ink-3">Suggested tools (not access): {a.tools.suggestions.join(", ") || "none"}</div>
          <div className="mt-1 text-[12px] text-ink-3">Granted tools: {perms.tool_grants.length ? perms.tool_grants.map((g: any) => `${g.tool} ${g.operations.join("/")}${g.enabled ? "" : " (revoked)"}`).join(", ") : "none — deny by default"}</div>
          {may("tools.grant") && <GrantForm agentId={a.id} suggestions={a.tools.suggestions} onDone={p.reload} />}
        </Card>
        <Card title="6 · Position in the hierarchy">
          <div className="text-[13px]">{a.hierarchy.department?.name ?? "No department"} · {a.hierarchy.rank}</div>
          <ol className="mt-2 space-y-1 text-[12.5px]" aria-label="Chain of command">
            {a.hierarchy.chain_of_command.length ? a.hierarchy.chain_of_command.map((c: any, i: number) => <li key={c.id}>{"↑".repeat(i + 1)} <Link className="underline decoration-dotted" href={`/personnel/${c.id}`}>{c.name}</Link> <span className="text-ink-3">{c.title}</span></li>)
              : <li className="text-ink-3">Top of the chain — answers to the human owner and governance.</li>}
          </ol>
        </Card>
        <Card title="7 · Supervisor & subordinates">
          <div className="text-[13px]">Supervisor: {a.supervisor ? <Link className="underline decoration-dotted" href={`/personnel/${a.supervisor.id}`}>{a.supervisor.name}</Link> : "—"}</div>
          <div className="mt-2 text-[12px] text-ink-3">Subordinates ({a.subordinates.length})</div>
          <ul className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-[12.5px]">{a.subordinates.map((s: any) => <li key={s.id}><Link className="underline decoration-dotted" href={`/personnel/${s.id}`}>{s.name}</Link></li>)}</ul>
        </Card>
        <Card title="8 · Permissions & limits">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
            <Stat label="Level" value={perms.permission_level} />
            <Stat label="Actions allowed" value={perms.allowed_actions.length} />
            <Stat label="Tokens today" value={`${perms.tokens_today}/${perms.daily_token_budget}`} />
          </div>
          <details className="mt-2 text-[12px]"><summary className="cursor-pointer text-ink-2">Allowed by level / always need a human approval</summary>
            <p className="mt-1 text-ink-3">{perms.allowed_actions.join(", ") || "none"}</p><p className="mt-1 text-warning">{perms.approval_required_actions.join(", ")}</p></details>
          {perms.not_to_do.length > 0 && <ul className="mt-2 list-disc pl-5 text-[12.5px] text-ink-2">{perms.not_to_do.map((x: string) => <li key={x}>{x}</li>)}</ul>}
          <p className="mt-2 text-[11.5px] text-ink-3">{perms.note}</p>
        </Card>
        <Card title="9 · Current missions">
          {a.current_missions.length ? <ul className="space-y-1 text-[12.5px]">{a.current_missions.map((t: any) => <li key={t.id}><Link className="underline" href={`/agents?task=${t.id}`}>#{t.id} {t.type}</Link> <StatusBadge status={t.status} /></li>)}</ul>
            : <Empty title="No mission in progress" />}
          <MissionForm a={a} canRun={may("work.run")} onDone={(t) => { setMsg(`Mission submitted as task #${t}.`); p.reload(); }} />
        </Card>
        <Card title="10 · History">
          <div className="text-[12px] text-ink-3">Recent tasks</div>
          <ul className="mt-1 max-h-48 space-y-0.5 overflow-auto text-[12px]">{a.history.tasks.map((t: any) => <li key={t.id}><Link className="underline decoration-dotted" href={`/agents?task=${t.id}`}>#{t.id}</Link> {t.type} <StatusBadge status={t.status} /> <span className="text-ink-3">{ago(t.created_at)}</span></li>)}
            {!a.history.tasks.length && <li className="text-ink-3">No tasks yet.</li>}</ul>
          <div className="mt-3 text-[12px] text-ink-3">Profile versions (nothing is overwritten)</div>
          <ul className="mt-1 max-h-40 space-y-0.5 overflow-auto text-[12px]">{a.history.versions.map((v: any) => <li key={v.version}>v{v.version} · {v.note} · <span className="text-ink-3">{v.changed_by} · {ago(v.changed_at)}</span></li>)}
            {!a.history.versions.length && <li className="text-ink-3">Seeded identity (v1); edits will appear here.</li>}</ul>
        </Card>
        <Card title="11 · Results & evaluations">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <Stat label="Succeeded" value={a.results.succeeded} /><Stat label="Failed" value={a.results.failed} />
            <Stat label="Blocked" value={a.results.blocked} /><Stat label="Success rate" value={a.results.success_rate === null ? "—" : pct(a.results.success_rate)} />
          </div>
          <div className="mt-2 text-[12px] text-ink-3">{a.results.model_calls} model calls · ${a.results.cost_total_usd?.toFixed?.(4) ?? a.results.cost_total_usd} · {a.results.note}</div>
          {a.achievements.length > 0 && <div className="mt-2 text-[12.5px] text-gold">★ {a.achievements.join(" · ")}</div>}
          <Tests t={a.results.onboarding?.tests} />
        </Card>
        <Card title="12 · Communication style">
          <div className="flex flex-wrap gap-1.5 text-[12.5px]">{a.communication.styles.map((s: string) => <span key={s} className="rounded border border-line px-1.5 py-px">{s}</span>)}{!a.communication.styles.length && <span className="text-ink-3">—</span>}</div>
          <div className="mt-2 text-[12px] text-ink-3">Languages: {a.communication.languages.join(", ") || "—"}</div>
        </Card>
        <Card title="13 · Relationships">
          {a.relationships.length ? <ul className="space-y-1 text-[12.5px]">{a.relationships.map((r: any) => <li key={r.id}><span className="font-mono text-[11px] text-ink-3">{r.type}</span> <Link className="underline decoration-dotted" href={`/personnel/${r.with.id}`}>{r.with.name}</Link> — <span className="text-ink-2">{r.description}</span></li>)}</ul>
            : <Empty title="No relationships recorded" />}
          <p className="mt-2 text-[11.5px] text-ink-3">Friendships and rivalries are character colour; they never grant or deny anything.</p>
        </Card>
        <Card title="Task trace">
          <p className="text-[13px] text-ink-2">{a.trace.tasks_traced} traced task(s). {a.trace.observation.state === "observed" ? <span className="text-cyan">“{a.trace.observation.note}”</span> : a.trace.observation.note}</p>
          <Link className="mt-1 inline-block text-[12px] text-violet underline" href={`/agents?agent=${a.id}`}>Open in the Agent Registry</Link>
        </Card>
      </div>
    </div>
  );
}

const MODEL_BADGE: Record<string, string> = { works: "works without an AI model", partial: "better with an AI model", blocked: "needs an AI model" };

/** Installed and ready: the install checks, what the agent can do (each ability runs through the normal governed task
 *  path), and — for the persona specialists — where they take part. */
function ReadyToWork({ a, canRun, onRan }: { a: any; canRun: boolean; onRan: (task: number) => void }) {
  const install = a.results.onboarding?.install;
  const part = a.participation;
  const abilities: any[] = (a.abilities ?? []).filter((x: any) => x.run.kind !== "mission");   // missions have their own form
  if (!install && !abilities.length && !part?.text) return null;
  const stopped = a.lifecycle !== "ACTIVE" || a.status !== "active";
  const why = a.lifecycle === "ACTIVE" && a.status === "suspended" ? "suspended in the Agent Registry" : `${lc(a.lifecycle)} by a person`;
  return (
    <Card title="Ready to work" className="mb-4">
      {install && (
        <div className="mb-3 flex flex-wrap items-center gap-2 text-[13px]" data-testid="install-status">
          <StatusBadge status={install.ready ? "ok" : "fail"} />
          <span>{install.ready ? "Installed and ready" : "Installation incomplete — see the checks below"}</span>
          {stopped && install.ready && <span className="text-warning">· currently {why}</span>}
          <span className="text-ink-3">· {install.tests.passed}/{install.tests.total} installation checks · since {ago(install.installed_at)}</span>
        </div>
      )}
      {abilities.length > 0 && (
        <ul className="grid gap-3 md:grid-cols-2" aria-label="Abilities">
          {abilities.map((x) => <Ability key={x.task_type} agentId={a.id} x={x} canRun={canRun} stopped={stopped ? why : null} onRan={onRan} />)}
        </ul>
      )}
      {part?.text && (
        <div className="mt-3 text-[13px]">
          <p className="text-ink-2">{part.text}</p>
          {part.seats.length > 0 && <ul className="mt-2 flex flex-wrap gap-2">{part.seats.map((s: any) => (
            <li key={s.session}><Link href={s.href} className="inline-flex items-center gap-1 rounded-md border border-line px-2 py-1 text-[12px] text-ink-2 hover:border-violet hover:text-violet">{s.session} <span className="text-ink-3">· {s.how}</span></Link></li>))}</ul>}
        </div>
      )}
      {install && <details className="mt-3"><summary className="cursor-pointer text-[12.5px] text-ink-2">Installation checks</summary><Tests t={install.tests} /></details>}
    </Card>
  );
}

/** Finished runs (succeeded + failed); blocked never ran (no model, kill switch, budget) and is shown apart, as is work
 *  still queued or running. */
function abilityCounts(x: any): string {
  const parts: string[] = [];
  if (x.runs) parts.push(`run ${x.runs}× · ${x.succeeded} succeeded${x.failed ? ` · ${x.failed} failed` : ""}`);
  if (x.blocked) parts.push(`${x.blocked} blocked`);
  if (x.in_progress) parts.push(`${x.in_progress} in progress`);
  if (!parts.length) return "not run yet";
  return `${parts.join(" · ")}${x.last_run ? ` · last ${ago(x.last_run)}` : ""}`;
}

function Ability({ agentId, x, canRun, stopped, onRan }: { agentId: string; x: any; canRun: boolean; stopped: string | null; onRan: (task: number) => void }) {
  const [pid, setPid] = useState<number | null>(null);
  const [sid, setSid] = useState<string>("");
  const [words, setWords] = useState("");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [reused, setReused] = useState<{ id: number; status: string } | null>(null);
  const suppliers = useApi<any[]>(x.run.kind === "supplier" ? "/api/suppliers" : null, [x.run.kind]);
  const kind = x.run.kind;
  const wordList = words.split(",").map((w) => w.trim()).filter(Boolean);
  const amountNum = amount === "" ? null : Number(amount);
  const inputProblem = kind === "keywords" && wordList.length > 20 ? "At most 20 keywords."
    : kind === "amount" && amountNum !== null && !(amountNum >= 0 && amountNum <= 1e10) ? "Enter an amount between 0 and 10 000 000 000 SEK." : null;
  const ready = !inputProblem && (kind === "none" || kind === "keywords" || kind === "amount" || (kind === "product" && (!x.run.required || pid)) || (kind === "supplier" && sid));
  const go = async (rerun = false) => {
    setBusy(true); setErr(null); setReused(null);
    try {
      const body: any = { task_type: x.task_type, rerun };
      if (pid) body.product_id = pid;
      if (sid) body.supplier_id = Number(sid);
      if (kind === "keywords") body.keywords = wordList;
      if (kind === "amount" && amountNum !== null) body.amount_sek = amountNum;
      const r = await api(`/api/personnel/agents/${agentId}/abilities/run`, { method: "POST", json: body });
      if (r.reused) setReused({ id: r.task_id, status: r.status }); else onRan(r.task_id);
    } catch (e) { setErr(readError(e)); } finally { setBusy(false); }
  };
  return (
    <li className="flex min-w-0 flex-col gap-2 rounded-lg border border-line bg-bg p-3" data-testid="ability">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <span className="font-semibold text-ink">{x.label}</span>
        <span className="font-mono text-[10.5px] text-ink-3">{x.task_type}</span>
      </div>
      <p className="text-[12.5px] text-ink-2">{x.does}</p>
      <div className="flex flex-wrap gap-1.5 text-[11px]">
        <span className={`rounded border px-1.5 py-px ${x.without_model === "works" ? "border-good/40 text-good" : "border-warning/40 text-warning"}`}>{MODEL_BADGE[x.without_model] ?? x.without_model}</span>
        {x.needs_network && <span className="rounded border border-line px-1.5 py-px text-ink-3">uses the internet or credentials</span>}
        <span className="rounded border border-line px-1.5 py-px text-ink-3">{abilityCounts(x)}</span>
      </div>
      <p className="text-[11.5px] text-ink-3">Effect: {x.side_effects}</p>
      {kind === "link" ? <Link href={x.run.href} className="self-start text-[12.5px] text-violet underline">{x.run.where} →</Link>
        : stopped ? <p className="text-[11.5px] text-warning">Not started while the agent is {stopped} — resume it first (a task would only be blocked).</p>
        : canRun ? (
          <div className="flex flex-wrap items-end gap-2">
            {(kind === "product" || (kind === "supplier" && x.run.product)) && <label className="text-[11px] text-ink-3">Product{!x.run.required && kind === "product" ? " (optional)" : ""}<div className="mt-0.5"><ProductPicker value={pid} onChange={setPid} /></div></label>}
            {kind === "supplier" && <label className="text-[11px] text-ink-3">Supplier<select className="mt-0.5 block" value={sid} onChange={(e) => setSid(e.target.value)}>
              <option value="">choose a supplier…</option>{suppliers.data?.map((s: any) => <option key={s.id} value={s.id}>{s.name}{s.country ? ` · ${s.country}` : ""}</option>)}</select></label>}
            {kind === "keywords" && <label className="text-[11px] text-ink-3">Keywords (comma-separated; empty = the watchlist)<input className="mt-0.5 block w-64 max-w-full" value={words} onChange={(e) => setWords(e.target.value)} placeholder="e-bike bag, pannier" /></label>}
            {kind === "amount" && <label className="text-[11px] text-ink-3">Capital available (SEK)<input type="number" min={0} className="mt-0.5 block w-40" value={amount} onChange={(e) => setAmount(e.target.value)} /></label>}
            <Button variant="primary" busy={busy} disabled={!ready} onClick={() => go()} label={`Run ${x.label}`}>Run</Button>
            {inputProblem && <span className="text-[11.5px] text-warning" role="alert">{inputProblem}</span>}
          </div>
        ) : <p className="text-[11.5px] text-ink-3">Starting abilities needs the operator or admin role.</p>}
      {reused && (
        <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-2" role="status">
          <span>The same request already {reused.status === "succeeded" ? "ran" : "is " + reused.status} as task #{reused.id} — nothing new was started, so its effects are not repeated.</span>
          <Button busy={busy} onClick={() => go(true)} label={`Run ${x.label} again`}>Run again</Button>
        </div>
      )}
      <ErrorBanner error={err} />
    </li>
  );
}

/** Measured work over time — from stored tasks only. Agents do not change their own behaviour from experience; this is
 *  their record, and a skill shows as "practised" only with real volume behind it. */
function TrackRecord({ tr }: { tr: any }) {
  if (!tr) return null;
  const t = tr.totals;
  return (
    <Card title="Track record" className="mb-4">
      {t.tasks === 0 ? <Empty title="No recorded work yet">Run an ability above, or give G-SUS an objective that uses this agent. Every task it works on appears here, week by week.</Empty> : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <div className="min-w-0"><TrackRecordBars data={tr.weeks} /></div>
          <div className="space-y-2 text-[12.5px]">
            <div className="grid grid-cols-2 gap-2">
              <Stat label="Success rate" value={t.success_rate === null ? "—" : pct(t.success_rate)} sub="succeeded ÷ (succeeded + failed)" />
              <Stat label="Tasks" value={t.tasks} sub={`${t.blocked} blocked, shown apart`} />
            </div>
            <div className="text-ink-3">Median duration {t.median_seconds === null ? "—" : `${Math.round(t.median_seconds)} s`} · retried {t.retry_share === null ? "—" : pct(t.retry_share)} · {t.tokens} tokens · ${t.cost_usd}</div>
            {tr.practised.length > 0 && <div><div className="text-ink-2">Practised skills</div><ul className="mt-1 flex flex-wrap gap-1.5">{tr.practised.map((p: any) => <li key={p.skill} className="rounded border border-cyan/40 px-1.5 py-px text-cyan" title={`${p.task_types.join(", ")}: ${p.succeeded}/${p.runs} succeeded on ${p.days} days`}>{p.skill} · {p.runs} runs</li>)}</ul></div>}
            {tr.recent_errors.length > 0 && <details><summary className="cursor-pointer text-ink-2">Recent failures</summary><ul className="mt-1 space-y-1 text-ink-3">{tr.recent_errors.map((e: any, i: number) => <li key={i}><span className="font-mono">{e.type}</span> · {ago(e.at)} · {e.error}</li>)}</ul></details>}
          </div>
        </div>
      )}
      <p className="mt-2 text-[11.5px] text-ink-3">{tr.note}</p>
    </Card>
  );
}

function Mission({ m }: { m: any }) {
  const rows: [string, string[] | string][] = [["Primary tasks", m.primary], ["Secondary tasks", m.secondary], ["Goals", m.goals], ["Expected outcomes", m.outcomes], ["Long-term", m.long_term]];
  return <dl className="mt-2 space-y-1 text-[12.5px]">{rows.filter(([, v]) => v && v.length).map(([k, v]) => <div key={k}><dt className="text-ink-3">{k}</dt><dd className="text-ink-2">{Array.isArray(v) ? v.join(" · ") : v}</dd></div>)}</dl>;
}

function MissionForm({ a, canRun, onDone }: { a: any; canRun: boolean; onDone: (task: number) => void }) {
  const [obj, setObj] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  if (!a.custom) return <p className="mt-3 text-[12px] text-ink-3">{a.persona_name} takes structured tasks — give the mission to <Link className="text-violet underline" href="/chamber">G-SUS</Link>, who plans and delegates it.</p>;
  if (a.lifecycle !== "ACTIVE") return <p className="mt-3 text-[12px] text-ink-3">Missions can be assigned once {a.persona_name} is ACTIVE.</p>;
  if (!canRun) return null;
  const send = async () => {
    setBusy(true); setErr(null);
    try { const r = await api(`/api/personnel/agents/${a.id}/missions`, { method: "POST", json: { objective: obj } }); setObj(""); onDone(r.task_id); }
    catch (e) { setErr(readError(e)); } finally { setBusy(false); }
  };
  return (
    <div className="mt-3">
      <label className="block text-[11px] text-ink-3">Assign a mission<textarea rows={2} className="mt-0.5 w-full" value={obj} onChange={(e) => setObj(e.target.value)} placeholder="What should this agent do?" /></label>
      <ErrorBanner error={err} />
      <Button busy={busy} disabled={obj.trim().length < 3} onClick={send}>Assign mission</Button>
    </div>
  );
}

function GrantForm({ agentId, suggestions, onDone }: { agentId: string; suggestions: string[]; onDone: () => void }) {
  const meta = useApi<any>("/api/personnel/meta");
  const [tool, setTool] = useState(suggestions[0] ?? "");
  const [reason, setReason] = useState("");
  const [res, setRes] = useState<any>(null);
  const [err, setErr] = useState<string | null>(null);
  const t = meta.data?.tools.find((x: any) => x.name === tool);
  const send = async () => {
    setErr(null);
    try { setRes(await api("/api/tools/grants", { method: "POST", json: { subject_kind: "agent", subject_id: agentId, tool, operations: [t.operation], reason } })); onDone(); }
    catch (e) { setErr((e as Error).message); }
  };
  return (
    <details className="mt-3 text-[12.5px]"><summary className="cursor-pointer text-ink-2">Modify tool grants (through governance)</summary>
      <div className="mt-2 grid gap-2 sm:grid-cols-2">
        <label className="text-[11px] text-ink-3">Tool<select className="mt-0.5 w-full" value={tool} onChange={(e) => setTool(e.target.value)}>
          <option value="">Choose…</option>{meta.data?.tools.map((x: any) => <option key={x.name} value={x.name}>{x.name} · {x.operation}</option>)}</select></label>
        <label className="text-[11px] text-ink-3">Reason (audited)<input className="mt-0.5 w-full" value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      </div>
      <div className="mt-2"><Button disabled={!t || reason.length < 3} onClick={send}>Request grant</Button></div>
      <ErrorBanner error={err} />
      <GovernedResult res={res} onApplied={onDone} />
      <p className="mt-1 text-[11px] text-ink-3">Grants are RESTRICTED: filed as an approval that someone else decides. Revoking is done in Governance.</p>
    </details>
  );
}

function Editor({ a, onSaved }: { a: any; onSaved: () => void }) {
  const meta = useApi<any>("/api/personnel/meta");
  const best = useApi<any>("/api/bestiary");
  const staff = useApi<any>("/api/personnel");
  const init = {
    persona_name: a.identity.persona_name, title: a.title, species_key: a.species?.key ?? "", specializations: a.specializations.map((s: any) => s.key),
    department_key: a.department?.key ?? "", rank: a.rank, supervisor_id: a.supervisor?.id ?? "", traits: a.identity.traits,
    personality: a.identity.personality ?? "", purpose: a.purpose ?? "", mission: a.job.mission ?? {}, communication_style: a.communication.styles,
    languages: a.communication.languages, skills: a.tools.skills,
  };
  const [s, setS] = useState<any>(init);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [fe, setFe] = useState<Record<string, string>>({});
  const set = (k: string, v: any) => setS((x: any) => ({ ...x, [k]: v }));
  const m = meta.data;
  const save = async () => {
    const changes = Object.fromEntries(Object.entries(s).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify((init as any)[k])));
    if (changes.rank && !m.ranks.includes(changes.rank)) { changes.custom_rank = changes.rank; changes.rank = "Custom"; }
    if (!Object.keys(changes).length) { setErr("Nothing changed."); return; }
    setBusy(true); setErr(null); setFe({});
    try { await api(`/api/personnel/agents/${a.id}`, { method: "PATCH", json: { changes, note } }); onSaved(); }
    catch (e) { setErr(readError(e)); setFe(fieldErrors(e)); } finally { setBusy(false); }
  };
  if (!m) return <div className="mt-3 text-ink-3">Loading…</div>;
  return (
    <div className="mt-4 space-y-3 border-t border-line pt-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        <label className="text-[11px] text-ink-3">Name<input className="mt-0.5 w-full" value={s.persona_name} onChange={(e) => set("persona_name", e.target.value)} aria-invalid={!!fe.persona_name} />{fe.persona_name && <span className="text-warning">{fe.persona_name}</span>}</label>
        <label className="text-[11px] text-ink-3">Title / role<input className="mt-0.5 w-full" value={s.title} onChange={(e) => set("title", e.target.value)} /></label>
        <label className="text-[11px] text-ink-3">Species<select className="mt-0.5 w-full" value={s.species_key} onChange={(e) => set("species_key", e.target.value)}>
          {best.data?.species.filter((x: any) => x.kind === "being").map((x: any) => <option key={x.key} value={x.key}>{x.name}</option>)}</select></label>
        <label className="text-[11px] text-ink-3">Department<select className="mt-0.5 w-full" value={s.department_key} onChange={(e) => set("department_key", e.target.value)}>
          {m.departments.map((d: any) => <option key={d.key} value={d.key}>{d.name}</option>)}</select></label>
        <label className="text-[11px] text-ink-3">Rank<select className="mt-0.5 w-full" value={m.ranks.includes(s.rank) ? s.rank : "Custom"} onChange={(e) => set("rank", e.target.value)}>
          {m.ranks.map((r: string) => <option key={r}>{r}</option>)}</select></label>
        {a.id !== "gsus" && <label className="text-[11px] text-ink-3">Supervisor<select className="mt-0.5 w-full" value={s.supervisor_id} onChange={(e) => set("supervisor_id", e.target.value)} aria-invalid={!!fe.supervisor_id}>
          {staff.data?.agents.filter((x: any) => x.id !== a.id).map((x: any) => <option key={x.id} value={x.id}>{x.persona_name} — {x.title}</option>)}</select>{fe.supervisor_id && <span className="text-warning">{fe.supervisor_id}</span>}</label>}
      </div>
      <ChipPicker label="Specializations" options={m.specializations.map((x: any) => x.key)} value={s.specializations} onChange={(v) => set("specializations", v)} max={6} />
      <ChipPicker label="Personality traits" options={m.traits} value={s.traits} onChange={(v) => set("traits", v)} max={8} />
      <label className="block text-[11px] text-ink-3">Personality (free text)<textarea rows={2} className="mt-0.5 w-full" value={s.personality} onChange={(e) => set("personality", e.target.value)} /></label>
      <label className="block text-[11px] text-ink-3">Purpose<textarea rows={2} className="mt-0.5 w-full" value={s.purpose} onChange={(e) => set("purpose", e.target.value)} /></label>
      <div className="grid gap-3 sm:grid-cols-2">
        <LinesField label="Primary tasks" value={s.mission.primary ?? []} onChange={(v) => set("mission", { ...s.mission, primary: v })} />
        <LinesField label="Must not do" value={s.mission.not_to_do ?? []} onChange={(v) => set("mission", { ...s.mission, not_to_do: v })} />
      </div>
      <ChipPicker label="Communication style" options={m.communication_styles} value={s.communication_style} onChange={(v) => set("communication_style", v)} max={4} />
      <ChipPicker label="Languages" options={m.languages} value={s.languages} onChange={(v) => set("languages", v)} max={6} />
      <SkillsEditor value={s.skills} onChange={(v) => set("skills", v)} levels={m.skill_levels} />
      <label className="block text-[11px] text-ink-3">Change note (kept in the history)<input className="mt-0.5 w-full" value={note} onChange={(e) => setNote(e.target.value)} placeholder="e.g. promoted after the Q3 review" /></label>
      <ErrorBanner error={err} />
      <div className="flex gap-2"><Button variant="primary" busy={busy} onClick={save}>Save changes</Button></div>
      <p className="text-[11px] text-ink-3">The permission level and tool grants are not edited here — they change only through governance (approvals and the Tool Gateway).</p>
    </div>
  );
}
