import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient, type InfiniteData } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { AutomationRunnerView, ProjectAutomationPolicyView, RuntimeCenterPage, WorkspaceInstanceView } from "@oc/contract/runtime-center";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { queryKeys, runtimeApi, runtimeQueries } from "@/query";

type ResourceKind = "project" | "runner" | "agent" | "host";
interface RuntimeResource { readonly kind: ResourceKind; readonly ref: string; readonly title: string; readonly state: string; readonly relation: string; readonly facts: Readonly<Record<string, string | number | boolean | null>>; readonly source: unknown; }
interface PendingAction { readonly label: string; readonly run: () => Promise<Record<string, unknown>>; }
const kindLabel: Record<ResourceKind, string> = { project: "Project", runner: "自动执行位", agent: "Agent", host: "机器运行节点" };

function currentPatch(patch: RoutePatch): string { return patchRoute(location.href, patch).href; }
function normalizeRef(ref: string): string { return ref.replace(/^(?:agent|host|runner):\/\//, ""); }
function sameRef(left: string, right: string): boolean { return normalizeRef(left) === normalizeRef(right); }
function receipt(value: Record<string, unknown>): string {
  const audit = value.audit && typeof value.audit === "object" ? value.audit as Record<string, unknown> : null;
  return String(audit?.receipt_id ?? audit?.state ?? value.receipt_id ?? "Authority confirmed");
}
function record(value: unknown): Record<string, unknown> | undefined {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : undefined;
}
function runnerReceipt(page: RuntimeCenterPage, value: Record<string, unknown>): AutomationRunnerView | undefined {
  const source = record(value.runner);
  if (!source) return undefined;
  const runnerRef = typeof source.runner_ref === "string" ? source.runner_ref : "";
  const status = source.status;
  if (!runnerRef || status !== "enabled" && status !== "draining" && status !== "disabled") return undefined;
  const previous = page.runners.find((row) => row.runner_ref === runnerRef);
  const agentRef = String(source.agent_ref ?? previous?.agent_ref ?? "");
  const agent = page.resources.agents.find((row) => normalizeRef(row.ref) === normalizeRef(agentRef));
  const availability = source.availability;
  return {
    runner_ref: runnerRef,
    name: String(source.name ?? previous?.name ?? runnerRef),
    machine_ref: String(source.machine_ref ?? previous?.machine_ref ?? ""),
    hand: String(source.hand ?? previous?.hand ?? ""),
    profile: typeof source.profile === "string"
      ? source.profile : source.profile === null ? null : previous?.profile ?? null,
    agent_ref: agentRef,
    status,
    availability: availability === "ready" || availability === "unavailable"
      || availability === "draining" || availability === "disabled"
      ? availability : previous?.availability ?? (status === "enabled" ? "unavailable" : status),
    availability_reasons: Array.isArray(source.availability_reasons)
      ? source.availability_reasons.map(String) : previous?.availability_reasons ?? [],
    max_concurrency: Number(source.max_concurrency ?? previous?.max_concurrency ?? 1),
    active_count: Number(source.active_count ?? previous?.active_count ?? 0),
    resolved_host_ref: typeof source.resolved_host_ref === "string"
      ? source.resolved_host_ref : previous?.resolved_host_ref ?? null,
    resolved_agent_harness: typeof source.resolved_agent_harness === "string"
      ? source.resolved_agent_harness : previous?.resolved_agent_harness ?? agent?.harness ?? null,
    revision: Number(source.revision ?? previous?.revision ?? 1),
  };
}
function policyReceipt(page: RuntimeCenterPage, value: Record<string, unknown>): ProjectAutomationPolicyView | undefined {
  const source = record(value.policy);
  if (!source) return undefined;
  const project = typeof source.project === "string" ? source.project : "";
  const previous = page.projects.find((row) => row.project === project);
  if (!project || typeof source.enabled !== "boolean") return undefined;
  return {
    project,
    enabled: source.enabled,
    max_concurrency: Number(source.max_concurrency ?? previous?.max_concurrency ?? 1),
    default_runner_ref: typeof source.default_runner_ref === "string"
      ? source.default_runner_ref : source.default_runner_ref === null ? null : previous?.default_runner_ref ?? null,
    revision: Number(source.revision ?? previous?.revision ?? 1),
    session_ready: previous?.session_ready ?? false,
    workspace: previous?.workspace ?? null,
  };
}
function reconcileRuntimeReceipt(current: InfiniteData<RuntimeCenterPage, string> | undefined,
                                 value: Record<string, unknown>): InfiniteData<RuntimeCenterPage, string> | undefined {
  if (!current) return current;
  return { ...current, pages: current.pages.map((page) => {
    const runner = runnerReceipt(page, value);
    const policy = policyReceipt(page, value);
    const runners = runner
      ? [...page.runners.filter((row) => row.runner_ref !== runner.runner_ref), runner]
      : page.runners;
    const projects = policy
      ? page.projects.map((row) => row.project === policy.project ? policy : row)
      : page.projects;
    return { ...page, runners, projects, summary: { ...page.summary,
      total_runners: runners.length,
      available_runners: runners.filter((row) => row.availability === "ready").length,
      automation_projects: projects.filter((row) => row.enabled).length,
    } };
  }) };
}
function resourcesOf(page: RuntimeCenterPage): RuntimeResource[] {
  return [
    ...page.projects.map((row) => ({ kind: "project" as const, ref: `project:${row.project}`, title: row.project, state: row.enabled ? "automation enabled" : "automation disabled", relation: row.workspace ? `${row.workspace.machine_ref} · ${row.workspace.verification} · ${row.workspace.lifecycle_state}` : "workspace not configured", facts: { concurrency: row.max_concurrency, revision: row.revision, workspace: row.workspace?.workspace ?? null }, source: row })),
    ...page.runners.map((row) => ({ kind: "runner" as const, ref: row.runner_ref, title: row.name, state: `${row.status} · ${row.availability}`, relation: `${row.machine_ref} → ${row.profile ?? row.hand} → ${row.resolved_agent_harness ?? "harness unknown"} → ${row.agent_ref}`, facts: { profile: row.profile, agent: row.agent_ref, active: row.active_count, capacity: row.max_concurrency, host: row.resolved_host_ref, revision: row.revision }, source: row })),
    ...page.resources.agents.map((row) => ({ kind: "agent" as const, ref: row.ref, title: row.name ?? row.ref, state: row.active ? "active" : row.routable ? "routable" : "registered", relation: row.harness ?? "harness unknown", facts: { registered: row.registered, routable: row.routable, active: row.active }, source: row })),
    ...page.resources.hosts.map((row) => ({ kind: "host" as const, ref: row.ref, title: row.name ?? row.ref, state: row.online === true ? "online" : row.online === false ? "offline" : "unknown", relation: `${row.active_sessions} active · ${row.waiting_human} waiting`, facts: { status: row.status, active: row.active_sessions, waiting: row.waiting_human }, source: row })),
  ];
}

function CreateRunner({ busy, onQueue }: { readonly busy: boolean; readonly onQueue: (action: PendingAction) => void }) {
  const [draft, setDraft] = useState({ runner_ref: "", name: "", machine_ref: "", hand: "", profile: "", agent_ref: "" });
  const fields = [["runner_ref", "执行位 ID"], ["name", "显示名称"], ["machine_ref", "机器引用"], ["agent_ref", "Agent 引用"], ["hand", "兼容执行模板（高级）"], ["profile", "专属执行身份（可选）"]] as const;
  return <details className="oc-m9-create"><summary>＋ 新建自动执行位（高级）</summary><form onSubmit={(event) => { event.preventDefault(); event.currentTarget.closest("details")?.removeAttribute("open"); onQueue({ label: `创建自动执行位 ${draft.runner_ref}`, run: () => runtimeApi.runner({ action: "create", ...draft, max_concurrency: 1, status: "disabled" }) }); }}>
    {fields.map(([key, label]) => <label key={key}>{label}<input required={key !== "profile"} value={draft[key]} onChange={(event) => setDraft({ ...draft, [key]: event.target.value.trimStart() })} /></label>)}
    <p>这是底层运行配置。新执行位先保持停用，核实机器与 Agent 后再启用。</p><button disabled={busy}>预览写入</button>
  </form></details>;
}

function workspaceEligible(row: WorkspaceInstanceView): boolean {
  return row.eligible === true && row.verification === "bound"
    && row.lifecycle_state === "active" && row.availability === "available";
}

function workspaceStatus(row: WorkspaceInstanceView): string {
  if (row.lifecycle_state === "revoked" || row.availability === "revoked") return "绑定已撤销";
  if (row.verification !== "bound") return "已登记，尚未完成绑定";
  if (row.availability === "stale") return "绑定有效，等待 Agent 刷新";
  return "当前不可用";
}

function ProjectControls({ policy, page, busy, onQueue }: { readonly policy: ProjectAutomationPolicyView; readonly page: RuntimeCenterPage; readonly busy: boolean; readonly onQueue: (action: PendingAction) => void }) {
  const [runnerRef, setRunnerRef] = useState(policy.default_runner_ref ?? "");
  const machine = policy.workspace?.machine_ref ?? "";
  const candidates = page.runners.filter((runner) => runner.machine_ref === machine && runner.status === "enabled");
  useEffect(() => { setRunnerRef(policy.default_runner_ref ?? ""); }, [policy.project, policy.default_runner_ref]);
  const revision = policy.revision > 0 ? { expected_revision: policy.revision } : {};
  const readyToEnable = policy.workspace?.verification === "confirmed" && policy.workspace.lifecycle_state === "active" && Boolean(policy.default_runner_ref);
  return <section className="oc-m9-resource-actions"><h3>项目自动执行</h3><ol className="oc-m9-setup-steps"><li data-done={Boolean(policy.default_runner_ref)}>选择默认执行身份</li><li data-done={policy.enabled}>开启自动执行</li></ol>
    {policy.workspace ? <p>固定目录：<code>{policy.workspace.workspace}</code> · {policy.workspace.machine_ref.replace(/^machine:\/\//, "")}</p> : <p>这个旧 Project 尚无固定目录，请在 Agent 中完成绑定。</p>}
    <form onSubmit={(event) => { event.preventDefault(); onQueue({ label: `设置 ${policy.project} 默认执行身份`, run: () => runtimeApi.automation(policy.project, { enabled: policy.enabled, max_concurrency: policy.max_concurrency, default_runner_ref: runnerRef, ...revision }) }); }}><label>默认执行身份<select required value={runnerRef} onChange={(event) => setRunnerRef(event.target.value)}><option value="">选择这个项目自动使用的执行身份</option>{candidates.map((runner) => <option key={runner.runner_ref} value={runner.runner_ref}>{runner.name}{runner.profile ? ` · ${runner.profile}` : " · 通用"}{runner.availability === "ready" ? " · 可用" : " · 当前不可用"}</option>)}</select></label><button disabled={busy || !runnerRef || runnerRef === policy.default_runner_ref}>预览设置默认执行身份</button></form>
    <button type="button" aria-label={policy.enabled ? "停用自动化" : "开启自动化"} disabled={busy || (!policy.enabled && !readyToEnable)} onClick={() => onQueue({ label: `${policy.enabled ? "停用" : "开启"} ${policy.project} 自动化`, run: () => runtimeApi.automation(policy.project, { enabled: !policy.enabled, max_concurrency: policy.max_concurrency, ...revision }) })}>{policy.enabled ? "停用自动执行" : "开启自动执行"}</button>
  </section>;
}

function ResourceDetail({ resource, page, busy, onQueue }: { readonly resource: RuntimeResource | undefined; readonly page: RuntimeCenterPage; readonly busy: boolean; readonly onQueue: (action: PendingAction) => void }) {
  if (!resource) return <aside className="oc-m9-detail"><span>RUNTIME CONFIGURATION</span><h2>选择一项运行配置</h2><p>这里是管理员配置；机器与 Agent 的日常连接状态请到“系统 → 接入与权限”查看。</p></aside>;
  const runner = resource.kind === "runner" ? resource.source as RuntimeCenterPage["runners"][number] : null;
  const project = resource.kind === "project" ? resource.source as ProjectAutomationPolicyView : null;
  return <aside className="oc-m9-detail"><span>{kindLabel[resource.kind]} · {resource.state}</span><h2>{resource.title}</h2><code>{resource.ref}</code><p>{resource.relation}</p><dl>{Object.entries(resource.facts).map(([key, value]) => <div key={key}><dt>{key}</dt><dd>{value == null ? "unknown" : String(value)}</dd></div>)}</dl>
    {runner ? <section className="oc-m9-resource-actions"><h3>自动执行位（高级）</h3>{(["enabled", "draining", "disabled"] as const).map((status) => <button type="button" key={status} disabled={busy || runner.status === status} onClick={() => onQueue({ label: `${runner.runner_ref} → ${status}`, run: () => runtimeApi.runner({ action: "update", runner_ref: runner.runner_ref, expected_revision: runner.revision, status }) })}>{status === "enabled" ? "启用" : status === "draining" ? "排空" : "停用"}</button>)}</section> : null}
    {project ? <ProjectControls policy={project} page={page} busy={busy} onQueue={onQueue} /> : null}
  </aside>;
}

function RuntimeTabs({ current, onNavigate }: { readonly current: string; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="运行中心工作视角" current={current} onNavigate={onNavigate} items={[
    { id: "live", label: "全部现场", href: "/?v=workbench" },
    { id: "schedules", label: "自动化现场", href: "/?v=workbench&runtime_view=schedules" },
    { id: "resources", label: "运行配置", href: "/?v=workbench&runtime_view=resources" },
  ]} />;
}

function RuntimeSummary({ page }: { readonly page: RuntimeCenterPage }) {
  return <dl className="oc-m9-summary">{(["automation_projects", "available_runners", "online_hosts", "running_sessions", "waiting_human", "failed"] as const).map((key) => <div key={key} data-alert={Number(page.summary[key]) > 0 && (key === "waiting_human" || key === "failed") || undefined}><dt>{key.replaceAll("_", " ")}</dt><dd>{page.summary[key]}</dd></div>)}</dl>;
}

function RuntimeTable({ rows, limit, selected, onSelect, onMore }: { readonly rows: readonly RuntimeResource[]; readonly limit: number; readonly selected: RuntimeResource | undefined; readonly onSelect: (row: RuntimeResource) => void; readonly onMore: () => void }) {
  return <div className="oc-m9-table-scroll"><table><caption>Runtime resource index</caption><thead><tr><th>类型</th><th>资源</th><th>状态</th><th>承载关系</th></tr></thead><tbody>{rows.slice(0, limit).map((row) => <tr key={`${row.kind}:${row.ref}`} data-selected={selected?.ref === row.ref || undefined}><td>{kindLabel[row.kind]}</td><th scope="row"><button type="button" onClick={() => onSelect(row)}>{row.title}<small>{row.ref}</small></button></th><td>{row.state}</td><td>{row.relation}</td></tr>)}</tbody></table>{limit < rows.length ? <button type="button" className="oc-m9-load" onClick={onMore}>继续载入 250 个</button> : null}</div>;
}

function ProjectAutomationIndex({ page, selected, onSelect }: { readonly page: RuntimeCenterPage; readonly selected: RuntimeResource | undefined; readonly onSelect: (row: RuntimeResource) => void }) {
  const rows = resourcesOf(page).filter((row) => row.kind === "project");
  return <section className="oc-m9-project-automation"><header><span>PROJECT ROUTES</span><h3>项目自动执行入口</h3><small>每个项目只选择一台机器和一个默认 Agent</small></header><div>{rows.map((row) => { const policy = row.source as ProjectAutomationPolicyView; const runner = page.runners.find((item) => item.runner_ref === policy.default_runner_ref); const routeReady = policy.workspace?.verification === "confirmed" && policy.workspace.lifecycle_state === "active"; const reason = !policy.workspace ? "未设置工作区" : policy.workspace.lifecycle_state === "retired" ? "工作区绑定已撤销" : policy.workspace.verification !== "confirmed" ? "工作区待确认" : !runner ? "未选择默认 Agent" : runner.availability !== "ready" ? "默认 Agent 不可用" : policy.enabled ? "自动执行已开启" : "配置就绪，尚未开启"; return <button type="button" key={policy.project} aria-label={`${policy.project} · project:${policy.project}`} aria-current={selected?.ref === row.ref || undefined} data-ready={policy.enabled && routeReady && runner?.availability === "ready" || undefined} onClick={() => onSelect(row)}><span>{policy.enabled ? "AUTO" : "OFF"}</span><strong>{policy.project}</strong><small>{policy.workspace?.machine_ref.replace(/^machine:\/\//, "") ?? "机器未设置"} → {runner?.resolved_agent_harness ?? runner?.name ?? "Agent 未设置"}</small><em>{reason}</em></button>; })}</div></section>;
}

function AutomatedWork({ page, selected, onSelect, onNavigate, hasMore, loadingMore, onMore }: { readonly page: RuntimeCenterPage; readonly selected: RuntimeResource | undefined; readonly onSelect: (row: RuntimeResource) => void; readonly onNavigate: (href: string) => void; readonly hasMore: boolean; readonly loadingMore: boolean; readonly onMore: () => void }) {
  const automationBindings = new Set((page.attempts ?? []).map((attempt) => attempt.task_session_binding_id).filter(Boolean));
  const sessions = page.sessions.filter((session) => session.context.origin === "automation" || session.binding?.origin === "automation" || automationBindings.has(session.binding?.binding_id ?? ""));
  const active = sessions.filter((session) => session.category !== "completed");
  const recent = sessions.filter((session) => session.category === "completed");
  const bound = new Set(sessions.map((session) => session.binding?.binding_id).filter(Boolean));
  const assigning = (page.attempts ?? []).filter((attempt) => (attempt.outcome ?? "active") === "active" && (!attempt.task_session_binding_id || !bound.has(attempt.task_session_binding_id)));
  const blocked = (page.attempts ?? []).filter((attempt) => attempt.outcome === "blocked" && (!attempt.task_session_binding_id || !bound.has(attempt.task_session_binding_id)));
  return <div className="oc-m9-automated-work oc-m9-live"><ProjectAutomationIndex page={page} selected={selected} onSelect={onSelect} />
    {assigning.length ? <AutomationAttemptGroup title="正在建立执行现场" label="ASSIGNING" attempts={assigning} onNavigate={onNavigate} /> : null}
    {blocked.length ? <AutomationAttemptGroup title="自动执行已停止" label="ATTENTION" attempts={blocked} onNavigate={onNavigate} /> : null}
    <SessionGroup title="运行中与需处理" label="AUTOMATION NOW" entry="runtime.automation" sessions={active} empty="当前没有运行中或需要处理的自动化现场。" onNavigate={onNavigate} />
    {recent.length ? <SessionGroup title="自动执行历史" label="AUTOMATION HISTORY" entry="runtime.automation" sessions={recent} empty="还没有自动执行历史。" onNavigate={onNavigate} /> : null}
    {hasMore ? <button type="button" className="oc-m9-load-more" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载…" : "加载更多自动化历史"}</button> : null}
  </div>;
}

type RuntimeSession = RuntimeCenterPage["sessions"][number];
type RuntimeAttempt = RuntimeCenterPage["attempts"][number];
type RuntimeEntry = "runtime.live" | "runtime.automation";

const categoryLabel: Record<RuntimeSession["category"], string> = {
  failed: "运行失败", waiting_human: "等你处理", running: "进行中",
  resumable: "可继续", completed: "最近完成",
};

function sessionStateLabel(session: RuntimeSession): string {
  if (session.category === "completed" && session.attempt?.outcome === "blocked") return "历史失败";
  if (session.category === "completed" && session.attempt?.outcome === "succeeded") return "已完成";
  if (session.category === "completed" && session.attempt) return "历史现场";
  return categoryLabel[session.category];
}

function shortRef(ref: string | null, prefix: string): string {
  return ref ? ref.replace(new RegExp(`^${prefix}:\\/\\/`), "") : "尚未关联";
}

function agentLabel(session: RuntimeSession): string {
  const value = session.agent_name ?? shortRef(session.agent_ref, "agent");
  const normalized = value.toLowerCase();
  if (normalized.includes("claude")) return "Claude";
  if (normalized.includes("codex")) return "Codex";
  if (normalized.includes("pi")) return "Pi";
  return value;
}

function machineLabel(session: RuntimeSession): string {
  return session.machine_name ?? (session.machine_ref ? shortRef(session.machine_ref, "machine") : "机器尚未关联");
}

function workspaceKey(session: RuntimeSession): string | null {
  if (session.workspace_ref) return session.workspace_ref;
  return session.workspace_name
    ? `legacy:${session.machine_ref ?? machineLabel(session)}:${session.workspace_name}`
    : null;
}

function workspaceLabel(session: RuntimeSession): string {
  return `${session.workspace_name ?? "未命名目录"} · ${machineLabel(session)}`;
}

function contextLabel(session: RuntimeSession): string {
  if (session.context.kind === "task") return `${session.context.project} · Task #${session.context.task_id}`;
  if (session.context.kind === "project") return session.context.project ?? "Project 现场";
  return "临时现场";
}

function updatedLabel(value: number | null): string {
  if (value == null) return "活动时间未知";
  return new Date(value * 1000).toLocaleString("zh-CN", { hour12: false });
}

function updatedIsoLabel(value: string): string {
  const instant = Date.parse(value);
  return Number.isNaN(instant) ? "活动时间未知" : new Date(instant).toLocaleString("zh-CN", { hour12: false });
}

function taskRoute(project: string, task: string): string {
  return `/?${new URLSearchParams({ v: "map", kind: "projects", obj: `project:${project}`, ptab: "work", task }).toString()}`;
}

function taskHref(session: RuntimeSession): string | null {
  if (!session.binding) return null;
  return taskRoute(session.binding.project, session.binding.task_id);
}

function AutomationAttemptCard({ attempt, onNavigate }: { readonly attempt: RuntimeAttempt; readonly onNavigate: (href: string) => void }) {
  const relatedTask = taskRoute(attempt.project, attempt.task_id);
  const blocked = attempt.outcome === "blocked";
  const sceneState = attempt.task_session_binding_id ? "现场暂不可用" : "现场建立中";
  const status = blocked ? "自动执行已停止" : attempt.control_mode === "human_control" ? "人工已接管" : "自动分配中";
  return <article data-state={blocked ? "failed" : "running"}>
    <div className="oc-m9-session-state"><i aria-hidden /><span>{status}</span><small>{updatedIsoLabel(attempt.updated_at)}</small></div>
    <div className="oc-m9-session-title"><span>Attempt</span><strong>{attempt.project} · Task #{attempt.task_id}</strong><small>{blocked ? attempt.outcome_reason ?? "执行未形成可验收结果" : attempt.attempt_id.slice(-8)}</small></div>
    <dl className="oc-m9-session-facts">
      <div><dt>机器</dt><dd>{attempt.resolved_machine_ref?.replace(/^machine:\/\//, "") ?? "正在选择"}</dd></div>
      <div><dt>Agent</dt><dd>{attempt.resolved_agent_harness ?? attempt.resolved_agent_ref?.replace(/^agent:\/\//, "") ?? "正在选择"}</dd></div>
      <div><dt>Project</dt><dd>{attempt.project}</dd></div>
      <div><dt>Task</dt><dd>#{attempt.task_id}</dd></div>
    </dl>
    <div className="oc-m9-session-actions">
      <button type="button" disabled title={attempt.task_session_binding_id ? "Session 尚未出现在运行服务中" : "Session 建立后即可进入现场"}>{sceneState}</button>
      <a href={relatedTask} onClick={(event) => { event.preventDefault(); onNavigate(relatedTask); }}>查看 Task #{attempt.task_id} →</a>
    </div>
  </article>;
}

function AutomationAttemptGroup({ title, label, attempts, onNavigate }: { readonly title: string; readonly label: string; readonly attempts: readonly RuntimeAttempt[]; readonly onNavigate: (href: string) => void }) {
  return <section className="oc-m9-live-group oc-m9-attempt-group">
    <header><span>{label}</span><h3>{title}</h3><small>{attempts.length} 个 Attempt</small></header>
    <div>{attempts.map((attempt) => <AutomationAttemptCard key={attempt.attempt_id} attempt={attempt} onNavigate={onNavigate} />)}</div>
  </section>;
}

function SessionCard({ session, entry, onNavigate, onEnd }: { readonly session: RuntimeSession; readonly entry: RuntimeEntry; readonly onNavigate: (href: string) => void; readonly onEnd?: (session: RuntimeSession) => void }) {
  const binding = session.binding;
  const relatedTask = taskHref(session);
  const execution = currentPatch({
    workbench: "execution", session: session.ref,
    project: session.binding?.project ?? null, task: session.binding?.task_id ?? null,
    origin: session.binding?.origin ?? null, entry,
    runtime_view: null, runtime_resource: null,
  });
  return <article data-state={session.category}>
    <div className="oc-m9-session-state"><i aria-hidden /><span>{sessionStateLabel(session)}</span><small>{updatedLabel(session.updated_at)}</small></div>
    <div className="oc-m9-session-title"><span>Session</span><strong>{session.title ?? "新现场"}</strong><small>{session.context.kind === "temporary" ? "临时现场" : "工作现场"} · {session.ref.slice(-8)}</small></div>
    <dl className="oc-m9-session-facts">
      <div><dt>机器</dt><dd>{machineLabel(session)}</dd></div>
      <div><dt>Agent</dt><dd>{agentLabel(session)}</dd></div>
      <div><dt>工作目录</dt><dd>{session.workspace_name ?? "—"}</dd></div>
      <div><dt>Project</dt><dd>{session.context.project ?? "—"}</dd></div>
      <div><dt>Task</dt><dd>{session.context.task_id ? `#${session.context.task_id}` : "—"}</dd></div>
    </dl>
    <div className="oc-m9-session-actions">
      <button type="button" data-restoration-key={`session:${session.ref}`} onClick={() => onNavigate(execution)}>进入现场</button>
      {relatedTask && binding ? <a href={relatedTask} onClick={(event) => { event.preventDefault(); onNavigate(relatedTask); }}>查看 Task #{binding.task_id} →</a> : null}
      {onEnd ? <button type="button" className="oc-m9-end-session" onClick={() => onEnd(session)}>结束现场</button> : null}
    </div>
  </article>;
}

function SessionGroup({ title, label, entry, sessions, empty, onNavigate, onEnd }: { readonly title: string; readonly label: string; readonly entry: RuntimeEntry; readonly sessions: readonly RuntimeSession[]; readonly empty: string; readonly onNavigate: (href: string) => void; readonly onEnd?: (session: RuntimeSession) => void }) {
  return <section className="oc-m9-live-group">
    <header><span>{label}</span><h3>{title}</h3><small>{sessions.length} 个现场</small></header>
    {sessions.length ? <div>{sessions.map((session) => <SessionCard key={session.ref} session={session} entry={entry} onNavigate={onNavigate} {...(onEnd ? { onEnd } : {})} />)}</div> : <p>{empty}</p>}
  </section>;
}

function shortMachine(ref: string): string {
  return ref.replace(/^machine:\/\//, "");
}

function projectLabel(slug: string): string {
  return slug.split(/[-_]/).filter(Boolean).map((part) => `${part[0]?.toUpperCase() ?? ""}${part.slice(1)}`).join(" ");
}

function sourceProblem(source: RuntimeCenterPage["sources"][string] | undefined): string | null {
  if (!source || source.availability === "available") return null;
  if (source.error?.message.includes("auth file has no usable credential")) return "运行凭证不可用，Agent 与历史现场暂时无法读取。";
  return source.error?.message ?? `服务状态：${source.availability}`;
}

function StartWorkDialog({ open, page, onClose, onNavigate }: { readonly open: boolean; readonly page: RuntimeCenterPage; readonly onClose: () => void; readonly onNavigate: (href: string) => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [project, setProject] = useState("");
  const [workspaceRef, setWorkspaceRef] = useState("");
  const [agentRef, setAgentRef] = useState("");
  const [requestId, setRequestId] = useState(() => crypto.randomUUID());
  const workspaces = useQuery({ ...runtimeQueries.workspaces(project), enabled: Boolean(project) });
  const rows = workspaces.data?.workspaces ?? [];
  const eligibleWorkspaces = rows.filter(workspaceEligible);
  const selectedWorkspace = eligibleWorkspaces.find((row) => row.workspace_ref === workspaceRef);
  const selectedAgent = page.resources.agents.find((row) => row.ref === agentRef);
  const agentSourceProblem = sourceProblem(page.sources.omnigent);
  const noAgents = page.resources.agents.length === 0;
  const machineName = page.sessions.find((row) => row.machine_ref === selectedWorkspace?.machine_ref)?.machine_name;
  const start = useMutation({
    mutationFn: () => runtimeApi.startProjectSession({
      project, workspace_ref: workspaceRef,
      provider_agent_ref: agentRef, idempotency_key: requestId,
    }),
    onSuccess: async (value) => {
      onClose();
      onNavigate(`/?${new URLSearchParams({
        v: "workbench", workbench: "execution", session: value.session.ref,
        project: value.context.project, entry: "runtime.live",
      }).toString()}`);
    },
  });
  const resetStart = start.reset;
  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) {
      setRequestId(crypto.randomUUID());
      resetStart();
      node.showModal();
    } else if (!open && node.open) node.close();
  }, [open, resetStart]);
  useEffect(() => {
    const eligible = (workspaces.data?.workspaces ?? []).filter(workspaceEligible);
    setWorkspaceRef(eligible.length === 1 ? eligible[0]!.workspace_ref : "");
  }, [project, workspaces.data]);
  useEffect(() => {
    if (page.resources.agents.length === 1) setAgentRef(page.resources.agents[0]!.ref);
  }, [page.resources.agents]);
  const submit = (event: FormEvent) => { event.preventDefault(); start.mutate(); };
  if (!open) return null;
  return <dialog ref={dialog} className="oc-m9-start-dialog" aria-labelledby="start-work-title" onCancel={(event) => { event.preventDefault(); onClose(); }} onClose={onClose}>
    <form onSubmit={submit}>
      <header><div><span>PROJECT SESSION</span><h2 id="start-work-title">开始新工作</h2><p>先进入现场。需要持续追踪时，再从当前现场生成 Task。</p></div><button type="button" className="oc-m9-dialog-close" aria-label="关闭开始新工作" onClick={onClose}>×</button></header>
      <div className="oc-m9-start-fields">
        <label><span>Project</span><select aria-label="Project" required value={project} onChange={(event) => { setProject(event.target.value); setWorkspaceRef(""); }}><option value="">{page.projects.length ? "选择要推进的项目" : "还没有 Project"}</option>{page.projects.map((row) => <option value={row.project} key={row.project}>{projectLabel(row.project)}</option>)}</select></label>
        <label><span>Workspace</span><select aria-label="Workspace" required disabled={!project || workspaces.isPending || !eligibleWorkspaces.length} value={workspaceRef} onChange={(event) => setWorkspaceRef(event.target.value)}><option value="">{!project ? "先选择 Project" : workspaces.isPending ? "正在读取 Workspace…" : eligibleWorkspaces.length ? "选择本次工作的 Workspace" : "没有可用 Workspace"}</option>{eligibleWorkspaces.map((row) => <option value={row.workspace_ref} key={row.workspace_ref}>{row.workspace.split("/").filter(Boolean).at(-1) ?? "/"} · {shortMachine(row.machine_ref)}</option>)}</select></label>
        <label><span>Agent</span><select aria-label="Agent" required disabled={Boolean(agentSourceProblem) || noAgents} value={agentRef} onChange={(event) => setAgentRef(event.target.value)}><option value="">{agentSourceProblem ? "Agent 运行服务暂不可用" : noAgents ? "还没有可用 Agent" : "选择协作 Agent"}</option>{page.resources.agents.map((row) => <option value={row.ref} key={row.ref}>{row.name ?? row.ref}{row.harness ? ` · ${row.harness}` : ""}</option>)}</select></label>
      </div>
      {!page.projects.length ? <aside className="oc-m9-start-blocker" role="status"><strong>还没有 Project</strong><p>请先在目标机器的目录中通过 Agent 创建 Project。</p></aside> : null}
      {project && !workspaces.isPending && !workspaces.isError && !eligibleWorkspaces.length ? <aside className="oc-m9-start-blocker" role="status"><strong>这个 Project 暂无可用 Workspace</strong><p>{rows.length ? "已登记的目录尚未完成有效绑定，或需要由 Agent 刷新。" : "请通过目标机器上的 Agent 为这个 Project 绑定目录。"}</p>{rows.length ? <ul className="oc-m9-workspace-observations">{rows.map((row) => <li key={row.workspace_ref}><strong>{workspaceStatus(row)}</strong><span>{row.workspace}</span><small>{shortMachine(row.machine_ref)}</small></li>)}</ul> : null}</aside> : null}
      {project && workspaces.isError ? <aside className="oc-m9-start-blocker" role="alert"><strong>Workspace 暂时无法读取</strong><p>{workspaces.error instanceof Error ? workspaces.error.message : "请稍后重试。"}</p></aside> : null}
      {agentSourceProblem || noAgents ? <aside className="oc-m9-start-blocker" role="status"><strong>{agentSourceProblem ? "Agent 运行服务暂不可用" : "还没有可用 Agent"}</strong><p>{agentSourceProblem ?? "请先接入至少一个 Agent，再开始新的工作现场。"}</p></aside> : null}
      {selectedWorkspace && selectedAgent ? <div className="oc-m9-start-route" aria-label="即将创建的工作现场"><span>{projectLabel(project)}</span><i aria-hidden>→</i><span>{selectedWorkspace.workspace.split("/").filter(Boolean).at(-1) ?? "/"} · {machineName ?? shortMachine(selectedWorkspace.machine_ref)}</span><i aria-hidden>→</i><span>{selectedAgent.name ?? selectedAgent.ref}</span><em>本次使用所选 Workspace · 不创建 Task</em></div> : null}
      {start.isError ? <p className="oc-m9-start-error" role="alert">{start.error instanceof Error ? start.error.message : "无法创建工作现场"}</p> : null}
      <footer><button type="button" onClick={onClose}>取消</button><button type="submit" className="oc-m9-start-submit" disabled={start.isPending || !project || !workspaceRef || !agentRef}>{start.isPending ? "正在建立现场…" : "进入工作现场"}</button></footer>
    </form>
  </dialog>;
}

function LiveSessions({ page, onNavigate, onEnd, hasMore, loadingMore, onMore }: { readonly page: RuntimeCenterPage; readonly onNavigate: (href: string) => void; readonly onEnd: (session: RuntimeSession) => void; readonly hasMore: boolean; readonly loadingMore: boolean; readonly onMore: () => void }) {
  const [query, setQuery] = useState("");
  const [machine, setMachine] = useState("all");
  const [agent, setAgent] = useState("all");
  const [workspace, setWorkspace] = useState("all");
  const [project, setProject] = useState("all");
  const order = { failed: 0, waiting_human: 1, running: 2, resumable: 3, completed: 4 } as Record<string, number>;
  const machines = [...new Set(page.sessions.map(machineLabel))].sort();
  const agents = [...new Set(page.sessions.map(agentLabel))].sort();
  const workspaces = [...page.sessions.reduce((values, session) => {
    const key = workspaceKey(session);
    if (key) values.set(key, workspaceLabel(session));
    return values;
  }, new Map<string, string>()).entries()].sort((left, right) => left[1].localeCompare(right[1], "zh-CN"));
  const projects = [...new Set(page.sessions.map((row) => row.context.project).filter((value): value is string => Boolean(value)))].sort();
  const needle = query.trim().toLocaleLowerCase();
  const sessions = page.sessions.filter((session) => {
    const searchable = `${session.title ?? ""} ${session.ref} ${machineLabel(session)} ${agentLabel(session)} ${session.workspace_name ?? ""} ${contextLabel(session)}`.toLocaleLowerCase();
    return (!needle || searchable.includes(needle))
      && (machine === "all" || machineLabel(session) === machine)
      && (agent === "all" || agentLabel(session) === agent)
      && (workspace === "all" || (workspace === "unassigned" ? workspaceKey(session) === null : workspaceKey(session) === workspace))
      && (project === "all" || (project === "temporary" ? session.context.kind === "temporary" : session.context.project === project));
  }).sort((a, b) => (order[a.category] ?? 9) - (order[b.category] ?? 9) || (b.updated_at ?? 0) - (a.updated_at ?? 0));
  const needsTakeover = sessions.filter((session) => ["failed", "waiting_human"].includes(session.category));
  const collaborating = sessions.filter((session) => session.category === "running");
  const resumable = sessions.filter((session) => session.category === "resumable");
  const recent = sessions.filter((session) => session.category === "completed");
  return <section className="oc-m9-live"><div className="oc-m9-session-filters"><label>查找现场<input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="标题、机器、Agent、Workspace、Project…" /></label>
      <label>机器<select value={machine} onChange={(event) => setMachine(event.target.value)}><option value="all">全部机器</option>{machines.map((value) => <option key={value}>{value}</option>)}</select></label>
      <label>Agent<select value={agent} onChange={(event) => setAgent(event.target.value)}><option value="all">全部 Agent</option>{agents.map((value) => <option key={value}>{value}</option>)}</select></label>
      <label>Workspace<select value={workspace} onChange={(event) => setWorkspace(event.target.value)}><option value="all">全部 Workspace</option><option value="unassigned">未识别 Workspace</option>{workspaces.map(([value, label]) => <option value={value} key={value}>{label}</option>)}</select></label>
      <label>项目<select value={project} onChange={(event) => setProject(event.target.value)}><option value="all">全部项目</option><option value="temporary">未关联项目</option>{projects.map((value) => <option key={value}>{value}</option>)}</select></label>
    </div>
    {needsTakeover.length ? <SessionGroup title="需要接管" label="NEEDS YOU" entry="runtime.live" sessions={needsTakeover} empty="" onNavigate={onNavigate} onEnd={onEnd} /> : null}
    {collaborating.length ? <SessionGroup title="正在协作" label="IN PROGRESS" entry="runtime.live" sessions={collaborating} empty="" onNavigate={onNavigate} onEnd={onEnd} /> : null}
    {resumable.length ? <SessionGroup title="可以继续" label="RESUMABLE" entry="runtime.live" sessions={resumable} empty="" onNavigate={onNavigate} onEnd={onEnd} /> : null}
    {recent.length ? <SessionGroup title="最近完成" label="COMPLETED" entry="runtime.live" sessions={recent} empty="" onNavigate={onNavigate} onEnd={onEnd} /> : null}
    {hasMore ? <button type="button" className="oc-m9-load-more" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载…" : "加载更多历史现场"}</button> : null}
    {!sessions.length ? <p className="oc-m9-filter-empty">{page.sessions.length ? "没有符合当前筛选的现场。" : "还没有工作现场。可以从右上角开始新工作。"}</p> : null}
  </section>;
}

export function RuntimeCenterSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const center = useInfiniteQuery(runtimeQueries.centerPages()); const client = useQueryClient(); const [query, setQuery] = useState(""); const [kind, setKind] = useState<"all" | ResourceKind>("all"); const [limit, setLimit] = useState(250); const [pending, setPending] = useState<PendingAction | null>(null); const [lastReceipt, setLastReceipt] = useState(""); const [startOpen, setStartOpen] = useState(false);
  const mutation = useMutation({ mutationFn: (action: PendingAction) => action.run(), onSuccess: async (value) => {
    setLastReceipt(receipt(value)); setPending(null);
    const reconcile = (next: Record<string, unknown>) => client.setQueryData<InfiniteData<RuntimeCenterPage, string>>(
      queryKeys.runtime.centerPages(), (current) => reconcileRuntimeReceipt(current, next),
    );
    reconcile(value);
    await client.invalidateQueries({ queryKey: queryKeys.runtime.all, refetchType: "none" });
    const runner = record(value.runner);
    if (runner?.status === "enabled" && typeof runner.runner_ref === "string") {
      try { reconcile(await runtimeApi.runnerProbe(runner.runner_ref)); } catch { /* The conservative unavailable state remains visible. */ }
    }
  } });
  const page = useMemo(() => { const data = center.data; const first = data?.pages[0]; if (!data || !first) return undefined; const sessions = [...new Map(data.pages.flatMap((item) => item.sessions).map((item) => [item.ref, item])).values()]; return { ...first, sessions, session_next_cursor: data.pages.at(-1)?.session_next_cursor ?? null }; }, [center.data]);
  const resources = useMemo(() => page ? resourcesOf(page) : [], [page]);
  const filtered = useMemo(() => { const q = query.trim().toLocaleLowerCase(); return resources.filter((row) => (kind === "all" || row.kind === kind) && (!q || `${row.title} ${row.ref} ${row.state} ${row.relation}`.toLocaleLowerCase().includes(q))); }, [resources, kind, query]);
  const selected = resources.find((row) => sameRef(row.ref, route.params.runtime_resource ?? ""));
  if (center.isPending) return <section className="oc-m9-state" aria-busy="true"><span>WORKPLACES</span><h1>正在读取你的现场</h1><p>OC 正在汇合机器、Agent 与工作归属。</p></section>;
  if (center.isError) return <section className="oc-m9-state" role="alert"><span>RUNTIME UNAVAILABLE</span><h1>运行中心不可达</h1><p>{center.error instanceof Error ? center.error.message : "读取失败"}</p><button type="button" onClick={() => void center.refetch()}>重试</button></section>;
  if (!page) return null;
  const sourceFailures = Object.entries(page.sources).filter(([, source]) => source.availability !== "available");
  const view = route.params.runtime_view ?? "live";
  const viewLabel = view === "schedules" ? "自动化现场" : view === "resources" ? "运行配置" : "全部现场";
  const sourceLabel = (name: string) => name === "omnigent" ? "Agent 运行服务" : name === "prefect" ? "自动执行服务" : name === "automation" ? "自动化配置" : name;
  const notices = <>{sourceFailures.length ? <p className="oc-m9-source-warning" role="status">{sourceFailures.map(([name, source]) => `${sourceLabel(name)}：${sourceProblem(source) ?? source.availability}`).join(" · ")} 未读取到的部分不会显示为正常。</p> : null}{pending ? <section className="oc-m9-confirm" role="alertdialog" aria-label="确认运行操作"><strong>{pending.label}</strong><p>确认后会执行该操作；如果现场状态已经变化，本次操作会安全停止。</p><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending)}>确认执行</button></section> : null}{mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "操作失败"}</p> : null}{lastReceipt ? <p className="oc-m9-receipt" role="status">操作完成 · {lastReceipt}</p> : null}</>;
  const resourceRows = filtered;
  const configuredView = view === "schedules" ? <><RuntimeSummary page={page} /><AutomatedWork page={page} selected={selected} onSelect={(row) => onNavigate(currentPatch({ runtime_view: "schedules", runtime_resource: row.ref }))} onNavigate={onNavigate} hasMore={Boolean(center.hasNextPage)} loadingMore={center.isFetchingNextPage} onMore={() => void center.fetchNextPage()} /></> : <><RuntimeSummary page={page} /><RuntimeTable rows={resourceRows} limit={limit} selected={selected} onSelect={(row) => onNavigate(currentPatch({ runtime_view: "resources", runtime_resource: row.ref }))} onMore={() => setLimit((value) => value + 250)} /></>;
  return <F5DenseOperations label="Workbench Runtime Center" state={page.partial ? "partial" : "normal"} route={{ canonicalHref: "/?v=workbench", detailParam: "runtime_resource", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "runtime-center-title" }}
    identity={<IdentityBand eyebrow="Workbench · Runtime Center" title={viewLabel} meta={<span>{page.sessions.length} 个现场 · {page.summary.online_hosts} 台机器在线</span>} />}
    tertiaryNavigation={<RuntimeTabs current={view} onNavigate={onNavigate} />}
    toolbar={view === "live" ? <div className="oc-m9-tools"><span>{page.summary.waiting_human + page.summary.failed} 个现场需要处理</span><button type="button" onClick={() => void center.refetch()}>刷新现场</button><button type="button" className="oc-m9-start-work" onClick={() => setStartOpen(true)}>＋ 开始新工作</button></div> : view === "schedules" ? <div className="oc-m9-tools"><span>{page.sessions.filter((session) => session.context.origin === "automation").length} 个自动化现场 · {page.projects.filter((item) => item.enabled).length} 个项目已开启</span><button type="button" onClick={() => void center.refetch()}>刷新自动化</button></div> : <div className="oc-m9-tools"><label>搜索运行配置<input type="search" value={query} onChange={(event) => { setQuery(event.target.value); setLimit(250); }} placeholder="Project、自动执行位、Agent、机器…" /></label><label>类型<select value={kind} onChange={(event) => { setKind(event.target.value as typeof kind); setLimit(250); }}><option value="all">全部类型</option>{(Object.keys(kindLabel) as ResourceKind[]).map((item) => <option value={item} key={item}>{kindLabel[item]}</option>)}</select></label><span>{resourceRows.length} / {resources.length}</span><CreateRunner busy={mutation.isPending} onQueue={setPending} /></div>}
    primary={<div className="oc-m9-center" id="runtime-center-title" tabIndex={-1}>{notices}<StartWorkDialog open={startOpen} page={page} onClose={() => setStartOpen(false)} onNavigate={onNavigate} />{view === "live" ? <LiveSessions page={page} onNavigate={onNavigate} hasMore={Boolean(center.hasNextPage)} loadingMore={center.isFetchingNextPage} onMore={() => void center.fetchNextPage()} onEnd={(session) => setPending({ label: `结束现场 ${session.title ?? session.ref.slice(-8)}`, run: () => runtimeApi.archiveSession(session.ref) })} /> : configuredView}</div>}
    detail={view === "live" ? null : <ResourceDetail resource={selected} page={page} busy={mutation.isPending} onQueue={setPending} />}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Worker", value: page.summary.automation_worker }, { label: "Prefect", value: page.summary.prefect }, { label: "Authority", value: "Runtime Center" }]} />} />;
}
