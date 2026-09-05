import { useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { ProjectAutomationPolicyView, RuntimeCenterPage } from "@oc/contract/runtime-center";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { queryKeys, runtimeApi, runtimeQueries } from "@/query";

type ResourceKind = "project" | "runner" | "hand" | "agent" | "host";
interface RuntimeResource { readonly kind: ResourceKind; readonly ref: string; readonly title: string; readonly state: string; readonly relation: string; readonly facts: Readonly<Record<string, string | number | boolean | null>>; readonly source: unknown; }
interface PendingAction { readonly label: string; readonly run: () => Promise<Record<string, unknown>>; }
const kindLabel: Record<ResourceKind, string> = { project: "Project", runner: "Runner", hand: "Hand", agent: "Agent", host: "Host" };

function currentPatch(patch: RoutePatch): string { return patchRoute(location.href, patch).href; }
function normalizeRef(ref: string): string { return ref.replace(/^(?:agent|host|runner):\/\//, ""); }
function sameRef(left: string, right: string): boolean { return normalizeRef(left) === normalizeRef(right); }
function receipt(value: Record<string, unknown>): string {
  const audit = value.audit && typeof value.audit === "object" ? value.audit as Record<string, unknown> : null;
  return String(audit?.receipt_id ?? audit?.state ?? value.receipt_id ?? "Authority confirmed");
}
function resourcesOf(page: RuntimeCenterPage): RuntimeResource[] {
  return [
    ...page.projects.map((row) => ({ kind: "project" as const, ref: `project:${row.project}`, title: row.project, state: row.enabled ? "automation enabled" : "automation disabled", relation: row.workspace ? `${row.workspace.machine_ref} · ${row.workspace.verification}` : "workspace not configured", facts: { concurrency: row.max_concurrency, revision: row.revision, workspace: row.workspace?.workspace ?? null }, source: row })),
    ...page.runners.map((row) => ({ kind: "runner" as const, ref: row.runner_ref, title: row.name, state: `${row.status} · ${row.availability}`, relation: `${row.machine_ref} → ${row.hand} → ${row.agent_ref}`, facts: { active: row.active_count, capacity: row.max_concurrency, host: row.resolved_host_ref, revision: row.revision }, source: row })),
    ...page.team.hands.map((row) => ({ kind: "hand" as const, ref: `hand:${row.name}`, title: row.display, state: "declared", relation: row.harnesses.join(" · ") || "no harness", facts: { profiles: page.team.profiles.filter((profile) => profile.hand === row.name).length, harnesses: row.harnesses.length }, source: row })),
    ...page.resources.agents.map((row) => ({ kind: "agent" as const, ref: row.ref, title: row.name ?? row.ref, state: row.active ? "active" : row.routable ? "routable" : "registered", relation: row.harness ?? "harness unknown", facts: { registered: row.registered, routable: row.routable, active: row.active }, source: row })),
    ...page.resources.hosts.map((row) => ({ kind: "host" as const, ref: row.ref, title: row.name ?? row.ref, state: row.online === true ? "online" : row.online === false ? "offline" : "unknown", relation: `${row.active_sessions} active · ${row.waiting_human} waiting`, facts: { status: row.status, active: row.active_sessions, waiting: row.waiting_human }, source: row })),
  ];
}

function CreateRunner({ busy, onQueue }: { readonly busy: boolean; readonly onQueue: (action: PendingAction) => void }) {
  const [draft, setDraft] = useState({ runner_ref: "", name: "", machine_ref: "", hand: "", agent_ref: "" });
  return <details className="oc-m9-create"><summary>＋ 声明 Runner</summary><form onSubmit={(event) => { event.preventDefault(); onQueue({ label: `创建 Runner ${draft.runner_ref}`, run: () => runtimeApi.runner({ action: "create", ...draft, max_concurrency: 1, status: "disabled" }) }); }}>
    {(Object.keys(draft) as Array<keyof typeof draft>).map((key) => <label key={key}>{key}<input required value={draft[key]} onChange={(event) => setDraft({ ...draft, [key]: event.target.value.trimStart() })} /></label>)}
    <p>新 Runner 先以 disabled 记录；启用需要第二次明确判断。</p><button disabled={busy}>预览写入</button>
  </form></details>;
}

function ProjectControls({ policy, busy, onQueue }: { readonly policy: ProjectAutomationPolicyView; readonly busy: boolean; readonly onQueue: (action: PendingAction) => void }) {
  const [machine, setMachine] = useState(policy.workspace?.machine_ref ?? ""); const [workspace, setWorkspace] = useState(policy.workspace?.workspace ?? ""); const [fingerprint, setFingerprint] = useState("");
  const submit = (event: FormEvent) => { event.preventDefault(); onQueue({ label: `${policy.workspace ? "移动" : "设置"} ${policy.project} 工作区`, run: () => runtimeApi.workspace({ action: "set", project: policy.project, machine_ref: machine.trim(), workspace: workspace.trim(), ...(policy.workspace ? { expected_revision: policy.workspace.revision } : {}) }) }); };
  return <section className="oc-m9-resource-actions"><h3>Project Authority</h3><button type="button" disabled={busy || policy.revision === 0} onClick={() => onQueue({ label: `${policy.enabled ? "停用" : "启用"} ${policy.project} 自动化`, run: () => runtimeApi.automation(policy.project, { enabled: !policy.enabled, max_concurrency: policy.max_concurrency, expected_revision: policy.revision }) })}>{policy.enabled ? "停用自动化" : "启用自动化"}</button>
    <form onSubmit={submit}><label>Machine ref<input required value={machine} onChange={(event) => setMachine(event.target.value)} /></label><label>绝对工作区<input required value={workspace} onChange={(event) => setWorkspace(event.target.value)} /></label><button disabled={busy || !machine.trim() || !workspace.trim()}>{policy.workspace ? "预览移动" : "预览设置"}</button></form>
    {policy.workspace?.verification === "unverified" ? <form onSubmit={(event) => { event.preventDefault(); onQueue({ label: `确认 ${policy.project} 根指纹`, run: () => runtimeApi.workspace({ action: "confirm", project: policy.project, expected_revision: policy.workspace!.revision, root_fingerprint: fingerprint }) }); }}><label>64 位根指纹<input required minLength={64} maxLength={64} value={fingerprint} onChange={(event) => setFingerprint(event.target.value)} /></label><button disabled={busy || fingerprint.length !== 64}>预览确认</button></form> : null}
  </section>;
}

function ResourceDetail({ resource, busy, onQueue, onNavigate }: { readonly resource: RuntimeResource | undefined; readonly busy: boolean; readonly onQueue: (action: PendingAction) => void; readonly onNavigate: (href: string) => void }) {
  if (!resource) return <aside className="oc-m9-detail"><span>RUNTIME RESOURCE</span><h2>选择一个运行资源</h2><p>详情会保留来源、关系、修订和可用性；未知不会被显示为在线。</p></aside>;
  const runner = resource.kind === "runner" ? resource.source as RuntimeCenterPage["runners"][number] : null;
  const project = resource.kind === "project" ? resource.source as ProjectAutomationPolicyView : null;
  return <aside className="oc-m9-detail"><span>{kindLabel[resource.kind]} · {resource.state}</span><h2>{resource.title}</h2><code>{resource.ref}</code><p>{resource.relation}</p><dl>{Object.entries(resource.facts).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value == null ? "unknown" : String(value)}</dd></div>)}</dl>
    {runner ? <section className="oc-m9-resource-actions"><h3>Runner Authority</h3>{(["enabled", "draining", "disabled"] as const).map((status) => <button type="button" key={status} disabled={busy || runner.status === status} onClick={() => onQueue({ label: `${runner.runner_ref} → ${status}`, run: () => runtimeApi.runner({ action: "update", runner_ref: runner.runner_ref, expected_revision: runner.revision, status }) })}>{status === "enabled" ? "启用" : status === "draining" ? "排空" : "停用"}</button>)}</section> : null}
    {project ? <ProjectControls policy={project} busy={busy} onQueue={onQueue} /> : null}
    {resource.kind === "hand" ? <button type="button" onClick={() => onNavigate(`/?v=map&kind=team&q=${encodeURIComponent(resource.ref.replace(/^hand:/, ""))}`)}>在 Team 中检查消费者 →</button> : null}
  </aside>;
}

function RuntimeTabs({ current, onNavigate }: { readonly current: string; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="运行中心工作视角" current={current} onNavigate={onNavigate} items={[
    { id: "live", label: "活跃现场", href: "/?v=workbench" },
    { id: "schedules", label: "自动调度", href: "/?v=workbench&runtime_view=schedules" },
    { id: "resources", label: "运行资源", href: "/?v=workbench&runtime_view=resources" },
  ]} />;
}

function RuntimeSummary({ page }: { readonly page: RuntimeCenterPage }) {
  return <dl className="oc-m9-summary">{(["automation_projects", "available_runners", "online_hosts", "running_sessions", "waiting_human", "failed"] as const).map((key) => <div key={key} data-alert={Number(page.summary[key]) > 0 && (key === "waiting_human" || key === "failed") || undefined}><dt>{key.replaceAll("_", " ")}</dt><dd>{page.summary[key]}</dd></div>)}</dl>;
}

function RuntimeTable({ rows, limit, selected, onSelect, onMore }: { readonly rows: readonly RuntimeResource[]; readonly limit: number; readonly selected: RuntimeResource | undefined; readonly onSelect: (row: RuntimeResource) => void; readonly onMore: () => void }) {
  return <div className="oc-m9-table-scroll"><table><caption>Runtime resource index</caption><thead><tr><th>类型</th><th>资源</th><th>状态</th><th>承载关系</th></tr></thead><tbody>{rows.slice(0, limit).map((row) => <tr key={`${row.kind}:${row.ref}`} data-selected={selected?.ref === row.ref || undefined}><td>{kindLabel[row.kind]}</td><th scope="row"><button type="button" onClick={() => onSelect(row)}>{row.title}<small>{row.ref}</small></button></th><td>{row.state}</td><td>{row.relation}</td></tr>)}</tbody></table>{limit < rows.length ? <button type="button" className="oc-m9-load" onClick={onMore}>继续载入 250 个</button> : null}</div>;
}

type RuntimeSession = RuntimeCenterPage["sessions"][number];

function taskHref(session: RuntimeSession): string | null {
  if (!session.binding) return null;
  return `/?${new URLSearchParams({
    v: "map", kind: "projects", obj: `project:${session.binding.project}`,
    ptab: "work", task: session.binding.task_id,
  }).toString()}`;
}

function SessionCard({ session, onNavigate }: { readonly session: RuntimeSession; readonly onNavigate: (href: string) => void }) {
  const binding = session.binding;
  const relatedTask = taskHref(session);
  const execution = currentPatch({
    workbench: "execution", session: session.ref,
    project: session.binding?.project ?? null, task: session.binding?.task_id ?? null,
    origin: session.binding?.origin ?? null, entry: "runtime.live",
    runtime_view: null, runtime_resource: null,
  });
  return <article data-state={session.category}>
    <span>{session.category} · {session.status}</span>
    <strong>{session.title ?? session.ref}</strong>
    <code>{session.ref}</code>
    <small>{session.binding ? `${session.binding.project} · Task #${session.binding.task_id} · ${session.binding.origin}` : "unbound session"}</small>
    <div className="oc-m9-session-actions">
      <button type="button" data-restoration-key={`session:${session.ref}`} onClick={() => onNavigate(execution)}>进入执行现场</button>
      {relatedTask && binding ? <a href={relatedTask} onClick={(event) => { event.preventDefault(); onNavigate(relatedTask); }}>查看 Task #{binding.task_id} →</a> : null}
    </div>
  </article>;
}

function SessionGroup({ title, label, sessions, empty, onNavigate }: { readonly title: string; readonly label: string; readonly sessions: readonly RuntimeSession[]; readonly empty: string; readonly onNavigate: (href: string) => void }) {
  return <section className="oc-m9-live-group">
    <header><span>{label}</span><h3>{title}</h3><small>{sessions.length} 个现场</small></header>
    {sessions.length ? <div>{sessions.map((session) => <SessionCard key={session.ref} session={session} onNavigate={onNavigate} />)}</div> : <p>{empty}</p>}
  </section>;
}

function LiveSessions({ page, onNavigate }: { readonly page: RuntimeCenterPage; readonly onNavigate: (href: string) => void }) {
  const order = { failed: 0, waiting_human: 1, running: 2, idle: 3 } as Record<string, number>;
  const sessions = [...page.sessions].sort((a, b) => (order[a.category] ?? 9) - (order[b.category] ?? 9));
  const active = sessions.filter((session) => session.category !== "idle");
  const recent = sessions.filter((session) => session.category === "idle");
  return <section className="oc-m9-live"><header><span>LIVE EXECUTION</span><h2>活跃现场</h2><p>先处理失败、等待人工和运行中的现场；空闲 Session 作为近期记录单独保留。</p></header>
    <SessionGroup title="运行中与需处理" label="NOW" sessions={active} empty="当前没有运行中或需要处理的现场。" onNavigate={onNavigate} />
    {recent.length ? <SessionGroup title="最近现场" label="RECENT" sessions={recent} empty="当前没有近期现场。" onNavigate={onNavigate} /> : null}
  </section>;
}

export function RuntimeCenterSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const center = useQuery(runtimeQueries.center()); const client = useQueryClient(); const [query, setQuery] = useState(""); const [kind, setKind] = useState<"all" | ResourceKind>("all"); const [limit, setLimit] = useState(250); const [pending, setPending] = useState<PendingAction | null>(null); const [lastReceipt, setLastReceipt] = useState("");
  const mutation = useMutation({ mutationFn: (action: PendingAction) => action.run(), onSuccess: async (value) => { setLastReceipt(receipt(value)); setPending(null); await client.invalidateQueries({ queryKey: queryKeys.runtime.center() }); } });
  const resources = useMemo(() => center.data ? resourcesOf(center.data) : [], [center.data]);
  const filtered = useMemo(() => { const q = query.trim().toLocaleLowerCase(); return resources.filter((row) => (kind === "all" || row.kind === kind) && (!q || `${row.title} ${row.ref} ${row.state} ${row.relation}`.toLocaleLowerCase().includes(q))); }, [resources, kind, query]);
  const selected = resources.find((row) => sameRef(row.ref, route.params.runtime_resource ?? ""));
  if (center.isPending) return <section className="oc-m9-state" aria-busy="true"><span>RUNTIME COMPOSITION</span><h1>正在读取执行资源</h1><p>Project、Runner、Hand、Agent、Host 和 Session 由 Runtime Center 汇合。</p></section>;
  if (center.isError) return <section className="oc-m9-state" role="alert"><span>RUNTIME UNAVAILABLE</span><h1>运行中心不可达</h1><p>{center.error instanceof Error ? center.error.message : "读取失败"}</p><button type="button" onClick={() => void center.refetch()}>重试</button></section>;
  const page = center.data; const sourceFailures = Object.entries(page.sources).filter(([, source]) => source.availability !== "available");
  const view = route.params.runtime_view ?? "live";
  const viewLabel = view === "schedules" ? "自动调度" : view === "resources" ? "运行资源" : "活跃现场";
  const notices = <>{sourceFailures.length ? <p className="oc-m9-source-warning" role="status">{sourceFailures.map(([name, source]) => `${name}:${source.availability}`).join(" · ")}；未到达的来源不计为健康。</p> : null}{pending ? <section className="oc-m9-confirm" role="alertdialog" aria-label="确认运行中心写入"><strong>{pending.label}</strong><p>这会写入 Runtime Authority；界面不会自行提升修订或并发。</p><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认写入</button></section> : null}{mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "写入失败"}</p> : null}{lastReceipt ? <p className="oc-m9-receipt" role="status">receipt · {lastReceipt}</p> : null}</>;
  const resourceRows = view === "schedules" ? filtered.filter((row) => row.kind === "project" || row.kind === "runner") : filtered;
  return <F5DenseOperations label="Workbench Runtime Center" state={page.partial ? "partial" : "normal"} route={{ canonicalHref: "/?v=workbench", detailParam: "runtime_resource", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "runtime-center-title" }}
    identity={<IdentityBand eyebrow={`Workbench · Runtime Center / ${view}`} title={viewLabel} meta={<span>{resources.length} resources · {page.sessions.length} sessions · {page.observed_at}</span>} />}
    tertiaryNavigation={<RuntimeTabs current={view} onNavigate={onNavigate} />}
    toolbar={view === "live" ? <div className="oc-m9-tools"><span>{page.sessions.length} 个现场 · 按失败、等待、运行排序</span><button type="button" onClick={() => void center.refetch()}>刷新现场</button></div> : <div className="oc-m9-tools"><label>搜索{view === "schedules" ? "调度对象" : "资源"}<input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(250); }} placeholder={view === "schedules" ? "Project、Runner…" : "Project、Runner、Hand…"} /></label><label>类型<select value={kind} onChange={(event) => { setKind(event.target.value as typeof kind); setLimit(250); }}><option value="all">全部类型</option>{(Object.keys(kindLabel) as ResourceKind[]).filter((item) => view !== "schedules" || item === "project" || item === "runner").map((item) => <option value={item} key={item}>{kindLabel[item]}</option>)}</select></label><span>{resourceRows.length} / {resources.length}</span>{view === "resources" ? <CreateRunner busy={mutation.isPending} onQueue={setPending} /> : null}</div>}
    primary={<div className="oc-m9-center" id="runtime-center-title" tabIndex={-1}>{notices}<RuntimeSummary page={page} />{view === "live" ? <LiveSessions page={page} onNavigate={onNavigate} /> : view === "schedules" ? <><section className="oc-m9-schedule-status"><div><span>AUTOMATION WORKER</span><strong>{String(page.summary.automation_worker)}</strong><small>后台任务接收边界</small></div><div><span>PREFECT</span><strong>{String(page.summary.prefect)}</strong><small>编排与可观测入口</small></div><div><span>PROJECT POLICIES</span><strong>{page.projects.length}</strong><small>{page.projects.filter((item) => item.enabled).length} enabled</small></div><div><span>RUNNERS</span><strong>{page.runners.length}</strong><small>{page.summary.available_runners} available</small></div></section><RuntimeTable rows={resourceRows} limit={limit} selected={selected} onSelect={(row) => onNavigate(currentPatch({ runtime_view: "schedules", runtime_resource: row.ref }))} onMore={() => setLimit((value) => value + 250)} /></> : <RuntimeTable rows={resourceRows} limit={limit} selected={selected} onSelect={(row) => onNavigate(currentPatch({ runtime_view: "resources", runtime_resource: row.ref }))} onMore={() => setLimit((value) => value + 250)} />}</div>}
    detail={view === "live" ? null : <ResourceDetail resource={selected} busy={mutation.isPending} onQueue={setPending} onNavigate={onNavigate} />}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Worker", value: page.summary.automation_worker }, { label: "Prefect", value: page.summary.prefect }, { label: "Authority", value: "Runtime Center" }]} />} />;
}
