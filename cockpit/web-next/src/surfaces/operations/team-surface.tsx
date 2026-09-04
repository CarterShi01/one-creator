import { useMemo, useState, type FormEvent, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { patchRoute, type RoutePatch, type RouteSnapshot } from "@cockpit/frontend-core";
import type { TeamOpsRun, TeamResource, TeamResourceDraft, TeamRole } from "@oc/contract/cockpit";
import type { ResourcePage, SpacePage } from "@oc/contract/experience";
import { F2ObjectWorkspace, F5DenseOperations, F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand, PageTabs } from "@/ui";
import { operationsApi, operationsQueries, queryKeys, spaceQueries } from "@/query";
import { buildTeamGraph, TeamGraphCanvas, type TeamGraphKind, type TeamGraphNode } from "./team-graph";

interface TeamSurfaceProps { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; }

function currentPatch(patch: RoutePatch): string { return patchRoute(window.location.href, patch).href; }
function replacePatch(patch: RoutePatch): void { window.history.replaceState(null, "", currentPatch(patch)); window.dispatchEvent(new Event("cockpit-route-change")); }
function pushHref(href: string): void { window.history.pushState(null, "", href); window.dispatchEvent(new Event("cockpit-route-change")); }
function sourceState(page: SpacePage): "normal" | "partial" { return ["team", "team_resources", "team_drafts", "team_ops"].some((key) => page.sources[key] && !page.sources[key]!.ok) ? "partial" : "normal"; }
function errorText(value: unknown): string { return value instanceof Error ? value.message : "Authority 没有完成这次操作。"; }
function receiptText(action: string, value: Record<string, unknown>): string {
  const audit = value.audit && typeof value.audit === "object" ? value.audit as Record<string, unknown> : null;
  return `${action} · ${String(audit?.receipt_id ?? value.run_id ?? value.taskset_id ?? value.routine_id ?? "Authority confirmed")}`;
}

function TeamTabs({ current, onNavigate }: { readonly current: string; readonly onNavigate: (href: string) => void }) {
  const rows = [["panorama", "能力全景", "/?v=map&kind=team"], ["build", "构建", "/?v=map&kind=team&lens=build"], ["review", "审核", "/?v=map&kind=team&lens=review"], ["run", "运行", "/?v=map&kind=team&lens=run"]] as const;
  return <PageTabs label="团队工作面" current={current} items={rows.map(([id, label, href]) => ({ id, label, href }))} onNavigate={onNavigate} />;
}

function TeamIdentity({ page, lens }: { readonly page: SpacePage; readonly lens: string }) {
  const portal = page.team.portal;
  const issues = (portal?.health.length ?? 0) + (portal?.stats.pending_drafts ?? 0);
  return <IdentityJudgementBand eyebrow={`Space · Team / ${lens}`} title="团队能力系统" meta={<span>{portal?.stats.roles ?? page.team.roles} Role · {portal?.stats.resources ?? "—"} 资源 · {page.team.divisions.length} 职能</span>}
    judgement={<><strong>{issues ? `${issues} 个结构判断待处理` : "能力关系没有已知异常"}</strong><p>先看能力复用与承重路径，再决定构建、审核或运行。</p></>} />;
}

function TeamUnavailable({ onRetry }: { readonly onRetry: () => void }) {
  return <section className="oc-m8-state" role="alert"><span>TEAM AUTHORITY</span><h1>团队声明没有到达</h1><p>不会用 Role 计数伪造资源门户。</p><button type="button" onClick={onRetry}>重新读取</button></section>;
}

function nodeMatches(node: TeamGraphNode, query: string): boolean {
  const q = query.trim().toLocaleLowerCase();
  return !q || `${node.label} ${node.ref} ${node.description} ${node.uses.join(" ")}`.toLocaleLowerCase().includes(q);
}

function TeamStatsStrip({ page, model }: { readonly page: SpacePage; readonly model: ReturnType<typeof buildTeamGraph> }) {
  const portal = page.team.portal!;
  const skills = model.nodes.filter((node) => node.kind === "skill");
  const tools = model.nodes.filter((node) => node.kind === "tool");
  const bindings = model.edges.filter((edge) => model.nodes.some((node) => node.id === edge.target && (node.kind === "skill" || node.kind === "tool"))).length;
  const items = [
    ["ROLES", portal.stats.roles, `${page.team.divisions.length} divisions`],
    ["SKILLS", skills.length, `${skills.reduce((sum, node) => sum + node.instances, 0)} instances`],
    ["TOOLS", tools.length, `${tools.reduce((sum, node) => sum + node.instances, 0)} instances`],
    ["BINDINGS", bindings, "role → capability"],
    ["SOURCES", portal.stats.marketplaces, portal.stats.by_kind.map((item) => `${item.kind} ${item.count}`).join(" · ")],
    ["ATTENTION", (portal.stats.pending_drafts ?? portal.drafts?.length ?? 0) + portal.health.length, `${portal.stats.pending_drafts ?? portal.drafts?.length ?? 0} drafts · ${portal.health.length} health`],
  ] as const;
  return <section className="oc-m8-team-stats" aria-label="团队能力读数">{items.map(([label, value, note]) => <div key={label} data-tone={label === "ATTENTION" && value > 0 ? "attention" : undefined}><span>{label}</span><strong>{value}</strong><small title={note}>{note}</small></div>)}</section>;
}

function TeamNodeDetail({ page, model, selected, onOpen }: { readonly page: SpacePage; readonly model: ReturnType<typeof buildTeamGraph>; readonly selected: TeamGraphNode | undefined; readonly onOpen: () => void }) {
  const portal = page.team.portal!;
  const role = selected?.kind === "role" ? portal.roster.find((item) => item.name === selected.label) : undefined;
  const resource = selected && (selected.kind === "skill" || selected.kind === "tool") ? portal.resources.find((item) => item.name === selected.label) : undefined;
  const parents = selected?.parentIds.map((id) => model.nodes.find((node) => node.id === id)?.label ?? id) ?? [];
  const children = selected?.childIds.map((id) => model.nodes.find((node) => node.id === id)?.label ?? id) ?? [];
  return <aside className="oc-m8-node-detail"><span>{selected?.kind ?? "NODE"}</span><h2>{selected?.label ?? "选择一个节点"}</h2><p>{selected?.description || role?.does || resource?.does || "从图或键盘索引打开节点。"}</p>
    {selected?.instructions ? <section className="oc-m8-node-instructions"><h3>职责与边界</h3><p>{selected.instructions}</p></section> : null}
    {selected ? <dl><div><dt>Refs / 实际地址</dt><dd>{selected.refs.length ? selected.refs.map((ref) => <code key={ref}>{ref}</code>) : selected.ref}</dd></div>{role ? <><div><dt>职能 / Hand</dt><dd>{role.division} · {role.hand}</dd></div><div><dt>项目 / 编排</dt><dd>{role.project ?? "未绑定"} · {role.is_orchestrator ? "orchestrator" : "member"}</dd></div></> : null}{resource ? <><div><dt>来源</dt><dd>{resource.source ?? "未声明"}</dd></div><div><dt>消费方式</dt><dd>{resource.inherited.length ? `继承自 ${resource.inherited.join("、")}` : "直接绑定"}</dd></div></> : null}<div><dt>上游 / 下游</dt><dd>{parents.join("、") || "—"} / {children.join("、") || "—"}</dd></div><div><dt>Uses / 复用</dt><dd>{selected.uses.join("、") || "无"} · {selected.instances} 实例</dd></div>{selected.kind === "tool" ? <div><dt>权限边界</dt><dd>{selected.readOnly === true ? "只读" : selected.readOnly === false ? "包含写能力" : "未声明"}</dd></div> : null}</dl> : null}
    {role ? <section className="oc-m8-node-relations"><h3>能力绑定</h3>{role.resources.map((group) => <p key={group.kind}><strong>{group.kind}</strong>{group.names.join(" · ")}</p>)}</section> : resource ? <section className="oc-m8-node-relations"><h3>直接消费者</h3><p>{resource.consumers.join(" · ") || "孤儿资源"}</p></section> : null}
    {selected?.sources.length ? <details><summary>声明来源 · {selected.sources.length}</summary>{selected.sources.map((source) => <code key={source}>{source}</code>)}</details> : null}
    {selected?.objectRef ? <button type="button" onClick={onOpen}>打开团队对象 →</button> : null}<small>节点位置写入 URL；画布位置只保存在当前浏览器 Session。</small></aside>;
}

function TeamPanorama({ page, route, onNavigate }: { readonly page: SpacePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const roleMap = useQuery(operationsQueries.roleMap());
  const model = useMemo(() => roleMap.data ? buildTeamGraph(roleMap.data) : { nodes: [], edges: [] }, [roleMap.data]);
  const layer = (route.params.team_layer ?? "all") as "all" | TeamGraphKind;
  const query = route.params.q ?? "";
  const matches = model.nodes.filter((node) => (layer === "all" || node.kind === layer || node.kind === "team") && nodeMatches(node, query));
  const visibleIds = useMemo(() => {
    const ids = new Set(matches.map((node) => node.id));
    for (const edge of model.edges) if (ids.has(edge.target)) ids.add(edge.source);
    ids.add("team-root"); return ids;
  }, [matches, model.edges]);
  const selectedId = model.nodes.some((node) => node.id === route.params.team_node) ? route.params.team_node! : "team-root";
  const selected = model.nodes.find((node) => node.id === selectedId);
  const [limit, setLimit] = useState(250);
  const indexRows = matches.slice(0, limit);
  const select = (id: string) => onNavigate(currentPatch({ team_node: id }));
  if (roleMap.isPending) return <section className="oc-m8-state" aria-busy="true"><span>GRAPH ENGINE</span><h1>正在读取能力声明</h1><p>Cytoscape 只会在这条 Team 路由载入。</p></section>;
  if (roleMap.isError) return <section className="oc-m8-state" role="alert"><span>ROLE MAP</span><h1>能力图不可达</h1><p>{errorText(roleMap.error)}</p><button type="button" onClick={() => void roleMap.refetch()}>重试</button></section>;
  return <F7GraphObjectDetail label="团队能力全景" state={sourceState(page)} route={{ canonicalHref: "/?v=map&kind=team", detailParam: "team_node", restorationKey: "team-panorama-title" }}
    identity={<TeamIdentity page={page} lens="panorama" />}
    tertiaryNavigation={<TeamTabs current="panorama" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m8-graph-tools"><label>搜索能力<input type="search" value={query} onChange={(event) => replacePatch({ q: event.target.value || null })} placeholder="Role、Skill、Tool…" /></label><label>图层<select value={layer} onChange={(event) => replacePatch({ team_layer: event.target.value === "all" ? null : event.target.value })}><option value="all">全部关系</option><option value="role">Role</option><option value="skill">Skill</option><option value="tool">Tool</option></select></label><span>{visibleIds.size} / {model.nodes.length} 节点</span></div>}
    primary={<div id="team-panorama-title" tabIndex={-1}><TeamStatsStrip page={page} model={model} /><div className="oc-m8-graph-legend" aria-label="图例"><span data-kind="team">Team 根</span><span data-kind="role">Role 职责</span><span data-kind="skill">Skill 能力</span><span data-kind="tool">Tool 边界</span><small>×N 表示多个 Role 复用同一能力</small></div><TeamGraphCanvas model={model} visibleIds={visibleIds} selectedId={selectedId} onSelect={select} /></div>}
    detail={<div className="oc-m8-team-inspector"><TeamNodeDetail page={page} model={model} selected={selected} onOpen={() => selected?.objectRef && onNavigate(currentPatch({ obj: selected.objectRef, team_node: null }))} /><section className="oc-m8-access-index"><header><span>ACCESSIBLE INDEX</span><strong>键盘节点索引</strong></header>{indexRows.map((node) => <button type="button" key={node.id} aria-current={node.id === selectedId || undefined} onClick={() => select(node.id)}><span>{node.label}</span><small>{node.kind} · {node.refs.length} ref · {node.instances} instance</small></button>)}{limit < matches.length ? <button type="button" onClick={() => setLimit((value) => value + 250)}>继续载入 250 个</button> : null}</section></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations" }, { label: "Nodes", value: `${visibleIds.size} / ${model.nodes.length}` }]} />} />;
}

function OperationShell({ page, lens, children }: { readonly page: SpacePage; readonly lens: string; readonly children: ReactNode }) {
  return <F5DenseOperations label={`团队${lens}`} state={sourceState(page)} route={{ canonicalHref: `/?v=map&kind=team&lens=${lens}`, restorationKey: `team-${lens}-title` }} identity={<TeamIdentity page={page} lens={lens} />} tertiaryNavigation={<TeamTabs current={lens} onNavigate={pushHref} />} primary={<div className="oc-m8-ops" id={`team-${lens}-title`} tabIndex={-1}>{children}</div>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Authority", value: "Team declarations + operations" }, { label: "Writes", value: "receipt-bound" }]} />} />;
}

function useTeamAction() {
  const client = useQueryClient(); const [receipt, setReceipt] = useState("");
  const mutation = useMutation({ mutationFn: async (input: { label: string; run: () => Promise<Record<string, unknown>> }) => ({ label: input.label, value: await input.run() }), onSuccess: async ({ label, value }) => { setReceipt(receiptText(label, value)); await client.invalidateQueries({ queryKey: queryKeys.space.page() }); } });
  return { mutation, receipt, setReceipt };
}

function BuildLens({ page }: { readonly page: SpacePage }) {
  const { mutation, receipt } = useTeamAction(); const ops = page.team.portal?.ops;
  const [skill, setSkill] = useState(ops?.tasksets[0]?.skill ?? ""); const [tasks, setTasks] = useState("[\n  {\"prompt\": \"评测当前能力边界\"}\n]"); const [taskset, setTaskset] = useState(ops?.tasksets[0]?.taskset_id ?? "");
  const [reviewed, setReviewed] = useState(true); const [backend, setBackend] = useState("mock"); const [model, setModel] = useState("");
  const submitTasks = (event: FormEvent) => { event.preventDefault(); let parsed: unknown; try { parsed = JSON.parse(tasks); } catch { return; } if (!Array.isArray(parsed)) return; mutation.mutate({ label: "taskset recorded", run: () => operationsApi.submitTaskset({ skill, tasks: parsed, reviewed, note: "Cockpit Next reviewed evidence" }) }); };
  return <OperationShell page={page} lens="build"><header><span>EVIDENCE → CANDIDATE</span><h2>把评测事实交给能力优化</h2><p>评测证据先经人工确认，再进入受限 Provider；产物只成为候选，不直接修改 Team 声明。</p></header>{ops ? <div className="oc-m8-provider-strip">{ops.providers.map((provider) => <article key={provider.name} data-state={provider.status}><span>{provider.kind} · PROVIDER</span><strong>{provider.name}</strong><small>{provider.status} · {provider.capabilities.join(" · ")}</small><em>{provider.authority_ceiling} · {provider.adopt_exposed ? "adopt exposed" : "no direct adopt"}</em></article>)}</div> : null}<div className="oc-m8-op-grid"><form onSubmit={submitTasks}><h3>01 · 导入评测任务</h3><label>Skill<input required value={skill} onChange={(event) => setSkill(event.target.value)} /></label><label>任务 JSON<textarea rows={7} value={tasks} onChange={(event) => setTasks(event.target.value)} /></label><label className="oc-m8-reviewed"><input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} /><span>我已检查任务内容与敏感信息，允许进入评测证据库</span></label><button disabled={mutation.isPending || !skill.trim() || !reviewed}>记录已审核 Taskset</button></form><form onSubmit={(event) => { event.preventDefault(); mutation.mutate({ label: "evolution started", run: () => operationsApi.runEvolution({ skill, taskset_id: taskset, backend, ...(model ? { model } : {}), max_tasks: 8, edit_budget: 2, dry_run: true }) }); }}><h3>02 · 发起受限优化</h3><label>Taskset<select required value={taskset} onChange={(event) => setTaskset(event.target.value)}><option value="">选择 Taskset</option>{ops?.tasksets.filter((item) => item.reviewed).map((item) => <option value={item.taskset_id} key={item.taskset_id}>{item.taskset_id} · {item.skill} · {item.task_count} tasks</option>)}</select></label><div><label>Backend<select value={backend} onChange={(event) => setBackend(event.target.value)}><option value="mock">mock · 链路预演</option><option value="codex">codex · 真实评测</option></select></label><label>Model<input value={model} onChange={(event) => setModel(event.target.value)} placeholder="Provider 默认" /></label></div><p>dry-run · 最多 8 个任务 · 编辑预算 2。Authority ceiling 不由浏览器提升。</p><button disabled={mutation.isPending || !taskset || !skill}>发起 dry-run</button></form></div>{ops?.tasksets.length ? <section className="oc-m8-taskset-ledger"><header><h3>已登记 Tasksets</h3><span>{ops.tasksets.filter((item) => item.reviewed).length} reviewed</span></header>{ops.tasksets.map((item) => <article key={item.taskset_id}><strong>{item.skill}</strong><code>{item.taskset_id}</code><span>{item.task_count} tasks · {item.n_sessions} sessions</span><small>{item.reviewed ? `reviewed by ${item.reviewed_by ?? "authority"}` : "not reviewed"}</small></article>)}</section> : null}{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}{receipt ? <p className="oc-m8-receipt" role="status">{receipt}</p> : null}</OperationShell>;
}

function DraftCard({ draft, busy, onDecide }: { readonly draft: TeamResourceDraft; readonly busy: boolean; readonly onDecide: (decision: "approve" | "dismiss" | "revise") => void }) {
  return <article><span>{draft.kind} · {draft.status}</span><h3>{draft.title}</h3><p>{draft.reason}</p>{draft.effect ? <small>{draft.effect}</small> : null}<details><summary>证据与目标</summary>{draft.targets.map((target, index) => <code key={index}>{target.object_ref ?? target.path ?? target.layer ?? "unspecified"}</code>)}</details><footer>{(["approve", "revise", "dismiss"] as const).map((decision) => <button type="button" key={decision} disabled={busy} onClick={() => onDecide(decision)}>{decision === "approve" ? "批准进入应用" : decision === "revise" ? "要求修订" : "驳回"}</button>)}</footer></article>;
}

function ReviewLens({ page }: { readonly page: SpacePage }) {
  const portal = page.team.portal!; const { mutation, receipt } = useTeamAction(); const [pending, setPending] = useState<{ label: string; run: () => Promise<Record<string, unknown>> } | null>(null);
  const candidates = portal.ops?.runs.filter((run) => run.accepted && run.has_proposal && !run.draft_id) ?? [];
  return <OperationShell page={page} lens="review"><header><span>JUDGEMENT QUEUE</span><h2>审核候选与结构异常</h2><p>批准只授权后续应用；不会把候选结果伪装成已生效声明。</p></header>{pending ? <section className="oc-m8-confirm" role="alertdialog" aria-label="确认团队治理动作"><strong>确认 {pending.label}？</strong><p>这会写入 Team Authority，并返回审计结果。</p><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending, { onSuccess: () => setPending(null) })}>确认写入</button></section> : null}<div className="oc-m8-review-grid"><section><h3>Drafts · {portal.drafts?.length ?? 0}</h3>{portal.drafts?.length ? portal.drafts.map((draft) => <DraftCard key={draft.draft_id} draft={draft} busy={mutation.isPending} onDecide={(decision) => setPending({ label: `${decision} ${draft.draft_id}`, run: () => operationsApi.decideDraft(draft.draft_id, decision, "Cockpit Next review") })} />) : <p>没有待审核 Draft。</p>}</section><section><h3>结构体检 · {portal.health.length}</h3>{portal.health.map((item) => <article key={`${item.kind}:${item.name}`} data-severity={item.severity}><span>{item.kind} · {item.severity}</span><h3>{item.name}</h3><p>{item.detail}</p></article>)}{candidates.map((run) => <article key={run.run_id}><span>CANDIDATE · {run.provider}</span><h3>{run.skill}</h3><p>{run.baseline ?? "—"} → {run.candidate ?? "—"} · {run.n_tasks ?? 0} tasks</p><button type="button" disabled={mutation.isPending} onClick={() => setPending({ label: `promote ${run.run_id}`, run: () => operationsApi.promoteRun(run.run_id, "Founder reviewed evidence") })}>批准候选晋级</button></article>)}</section></div>{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}{receipt ? <p className="oc-m8-receipt" role="status">{receipt}</p> : null}</OperationShell>;
}

function RunRow({ run }: { readonly run: TeamOpsRun }) { return <article><span>{run.status} · {run.provider}</span><h3>{run.skill}</h3><p>{run.operation} · {run.taskset_id ?? "no taskset"}</p><strong>{run.baseline ?? "—"} → {run.candidate ?? "—"}</strong><small>{run.n_tasks ?? 0} tasks · {run.n_sessions ?? 0} sessions · {run.gate_action ?? "no gate"}</small><small>{run.started_at ?? "尚未开始"} → {run.ended_at ?? "进行中"} · {run.requested_by ?? "system"}</small></article>; }

function RunLens({ page }: { readonly page: SpacePage }) {
  const ops = page.team.portal!.ops; const { mutation, receipt } = useTeamAction(); const [pending, setPending] = useState<{ label: string; run: () => Promise<Record<string, unknown>> } | null>(null); const first = ops?.tasksets[0];
  const [name, setName] = useState("每日能力检查"); const [skill, setSkill] = useState(first?.skill ?? ""); const [taskset, setTaskset] = useState(first?.taskset_id ?? ""); const [hour, setHour] = useState(9); const [minute, setMinute] = useState(30);
  if (!ops) return <OperationShell page={page} lens="run"><p role="status">当前身份没有 Team Operations 投影，或该来源不可达。</p></OperationShell>;
  return <OperationShell page={page} lens="run"><header><span>PROVIDER CLOCK</span><h2>运行能力优化日程</h2><p>Provider、调度器、评测预算和 Authority ceiling 在同一运行账本内可核对。</p></header>{pending ? <section className="oc-m8-confirm" role="alertdialog" aria-label="确认团队运行动作"><strong>确认 {pending.label}？</strong><button type="button" onClick={() => setPending(null)}>取消</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending, { onSuccess: () => setPending(null) })}>确认运行</button></section> : null}<div className="oc-m8-provider-strip">{ops.providers.map((provider) => <article key={provider.name} data-state={provider.status}><span>{provider.kind}</span><strong>{provider.name}</strong><small>{provider.status} · {provider.scheduler_available ? provider.scheduler : "scheduler unavailable"}</small><em>{provider.authority_ceiling} · {provider.capabilities.join(" · ")}</em></article>)}</div><div className="oc-m8-op-grid"><section><h3>后台日程 · {ops.routines.length}</h3>{ops.routines.map((routine) => <article key={routine.routine_id}><span>{routine.status} · {String(routine.schedule.hour).padStart(2, "0")}:{String(routine.schedule.minute).padStart(2, "0")}</span><h3>{routine.name}</h3><p>{routine.skill} · {routine.taskset_id}</p><small>{routine.backend}{routine.model ? ` / ${routine.model}` : ""} · {routine.max_tasks} tasks · edit {routine.edit_budget} · {routine.authority_ceiling}</small><footer><button type="button" disabled={mutation.isPending} onClick={() => setPending({ label: `run ${routine.name}`, run: () => operationsApi.changeRoutine(routine.routine_id, "run", true) })}>dry-run</button><button type="button" disabled={mutation.isPending} onClick={() => setPending({ label: `${routine.status === "active" ? "disable" : "restore"} ${routine.name}`, run: () => operationsApi.changeRoutine(routine.routine_id, routine.status === "active" ? "disable" : "restore") })}>{routine.status === "active" ? "停用" : "恢复"}</button></footer></article>)}</section><form onSubmit={(event) => { event.preventDefault(); setPending({ label: `create ${name}`, run: () => operationsApi.createRoutine({ name, skill, taskset_id: taskset, hour, minute, max_tasks: 8, edit_budget: 2 }) }); }}><h3>创建每日优化</h3><label>名称<input required value={name} onChange={(event) => setName(event.target.value)} /></label><label>Skill<input required value={skill} onChange={(event) => setSkill(event.target.value)} /></label><label>Taskset<select required value={taskset} onChange={(event) => setTaskset(event.target.value)}>{ops.tasksets.filter((item) => item.reviewed).map((item) => <option key={item.taskset_id} value={item.taskset_id}>{item.taskset_id} · {item.task_count} tasks</option>)}</select></label><div><label>时<input type="number" min={0} max={23} value={hour} onChange={(event) => setHour(Number(event.target.value))} /></label><label>分<input type="number" min={0} max={59} value={minute} onChange={(event) => setMinute(Number(event.target.value))} /></label></div><button disabled={mutation.isPending || !name || !skill || !taskset}>预览创建</button></form></div><section className="oc-m8-run-ledger"><h3>最近运行 · {ops.runs.length}</h3>{ops.runs.map((run) => <RunRow run={run} key={run.run_id} />)}</section>{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}{receipt ? <p className="oc-m8-receipt" role="status">{receipt}</p> : null}</OperationShell>;
}

function TeamObject({ page, route, onNavigate }: { readonly page: ResourcePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const raw = route.params.obj ?? ""; const [kind, ...rest] = raw.split(":"); const id = rest.join(":"); const portal = page.team.portal;
  const role = kind === "role" ? portal?.roster.find((item) => item.name === id) : undefined; const resource = kind === "team-resource" ? portal?.resources.find((item) => item.name === id) : undefined;
  const value: TeamRole | TeamResource | undefined = role ?? resource;
  if (!value) return <section className="oc-m8-state" role="alert"><span>TEAM OBJECT</span><h1>对象不存在或不可见</h1><button type="button" onClick={() => onNavigate("/?v=map&kind=team")}>返回能力全景</button></section>;
  const title = value.name; const description = "does" in value ? value.does : value.does ?? "没有说明";
  return <F2ObjectWorkspace label="团队对象" state={sourceState(page)} route={{ canonicalHref: currentPatch({}), restorationKey: "team-object-title" }} identity={<IdentityJudgementBand eyebrow={`Team · ${kind}`} title={title} meta={<span>{kind === "role" ? role?.division : resource?.kind}</span>} judgement={<><strong>{description || "尚未声明职责"}</strong><p>关系来自 Team Authority，不从文件名推断。</p></>} />} primary={<article className="oc-m8-team-object" id="team-object-title" tabIndex={-1}><span>CAPABILITY RELATION</span>{role ? <>{role.resources.map((group) => <section key={group.kind}><h2>{group.kind}</h2>{group.names.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `team-resource:${name}` }))}>{name}</button>)}</section>)}</> : <><section><h2>消费者</h2>{resource?.consumers.map((name) => <button type="button" key={name} onClick={() => onNavigate(currentPatch({ obj: `role:${name}` }))}>{name}</button>)}</section><section><h2>继承来源</h2><p>{resource?.inherited.join(" · ") || "直接绑定"}</p></section></>}</article>} detail={<aside className="oc-m8-node-detail"><span>OBJECT FACTS</span><dl>{Object.entries(role ? { hand: role.hand, project: role.project ?? "—", orchestrator: String(role.is_orchestrator), resources: role.resource_count } : { source: resource?.source ?? "—", division: resource?.division ?? "—", orphan: String(resource?.orphan), consumers: resource?.consumers.length }).map(([key, fact]) => <div key={key}><dt>{key}</dt><dd>{fact}</dd></div>)}</dl><button type="button" onClick={() => onNavigate("/?v=map&kind=team")}>回到能力全景</button></aside>} evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: raw }, { label: "Truth", value: "Team declarations" }]} />} />;
}

export function M8TeamSurface({ surfaceId, route, onNavigate }: TeamSurfaceProps) {
  const objectRaw = route.params.obj ?? ""; const objectKind = objectRaw.startsWith("role:") ? "role" : "team-resource"; const objectId = objectRaw.split(":").slice(1).join(":");
  const page = useQuery({ ...spaceQueries.page(), enabled: surfaceId !== "space.team.object" });
  const objectPage = useQuery({ ...spaceQueries.resource(objectKind, objectId), enabled: surfaceId === "space.team.object" && Boolean(objectId) });
  const query = surfaceId === "space.team.object" ? objectPage : page;
  if (query.isPending) return <section className="oc-m8-state" aria-busy="true"><span>TEAM COMPOSITION</span><h1>正在组合团队工作面</h1></section>;
  if (query.isError) return <section className="oc-m8-state" role="alert"><span>TEAM FAILURE</span><h1>团队工作面没有载入</h1><p>{errorText(query.error)}</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></section>;
  if (!query.data!.team.portal) return <TeamUnavailable onRetry={() => void query.refetch()} />;
  if (surfaceId === "space.team.object") return <TeamObject page={objectPage.data!} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.team.build") return <BuildLens page={page.data!} />;
  if (surfaceId === "space.team.review") return <ReviewLens page={page.data!} />;
  if (surfaceId === "space.team.run") return <RunLens page={page.data!} />;
  return <TeamPanorama page={page.data!} route={route} onNavigate={onNavigate} />;
}
