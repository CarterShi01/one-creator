import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { registerCommands } from "@/app/commands";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectTask, TaskContextDocument, TaskMutationRequest, TaskStatus } from "@oc/contract/task";
import { F2ObjectWorkspace, F6BoardTaskObject, F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter, IdentityBand, ViewNavigation } from "@/ui";
import { ComboBox, ContextMenu, VirtualList } from "@/ui/primitives";
import {
  agentApi, agentQueries, instantLabel, invalidateAfterReceipt, machineLoadLabel, queryKeys, spaceApi, spaceQueries,
  taskProjectLabel, unattendedMachines, workApi, workQueries,
} from "@/query";
import { useTaskBoard } from "./task-board";
import { ModuleActions } from "../actions";
import { TaskDagCanvas } from "./task-dag";
import { LeasePanel } from "./lease-panel";
import { DispatchSurface } from "./dispatch-surface";
import "../space/space-surface.css";
import "./work-surface.css";

export type WorkView = "board" | "dag" | "dispatch" | "automation";

export const statusLabel: Record<TaskStatus, string> = {
  todo: "待办", ready: "就绪", running: "进行中", blocked: "阻塞", done: "完成", archived: "归档",
};

/**
 * A Work route. `project` is a list filter: absent = every visible Task,
 * `none` = Tasks without a Project, otherwise one Project slug (ADR 0156).
 */
export function workHref(input: {
  readonly view?: WorkView; readonly project?: string | undefined; readonly q?: string | undefined;
  readonly task?: string | undefined; readonly sel?: string | undefined;
} = {}): string {
  const params = new URLSearchParams({ v: "work" });
  if (input.view && input.view !== "board") params.set("work_view", input.view);
  if (input.project) params.set("project", input.project);
  if (input.q) params.set("q", input.q);
  if (input.task) params.set("task", input.task);
  if (input.sel) params.set("sel", input.sel);
  return `/cockpit?${params.toString()}`;
}

function projectFilterLabel(project: string, projects: readonly ProjectCard[]): string {
  if (!project) return "全部项目";
  if (project === "none") return "无项目";
  return projects.find((item) => item.slug === project)?.title ?? project;
}

/** Every visible Project, for the filter and the create form. */
function useProjectOptions(): { readonly projects: readonly ProjectCard[]; readonly pending: boolean } {
  const index = useInfiniteQuery(spaceQueries.index("", ""));
  const { hasNextPage, isFetchingNextPage, fetchNextPage } = index;
  useEffect(() => {
    if (hasNextPage && !isFetchingNextPage) void fetchNextPage();
  }, [hasNextPage, isFetchingNextPage, fetchNextPage]);
  return { projects: index.data?.pages.flatMap((page) => page.projects) ?? [], pending: index.isPending };
}

function WorkNavigation({ route, current, task, onNavigate }: {
  readonly route: RouteSnapshot; readonly current: WorkView; readonly task?: string | undefined; readonly onNavigate: (href: string) => void;
}) {
  const project = route.params.project;
  const q = route.params.q;
  return <ViewNavigation label="工作视图" current={current} onNavigate={onNavigate} items={[
    { id: "board", label: "看板", href: workHref({ project, q, task }) },
    { id: "dag", label: "依赖图", href: workHref({ view: "dag", project, q, task }) },
    { id: "dispatch", label: "任务派发", href: workHref({ view: "dispatch", project }) },
    ...(project && project !== "none" ? [{ id: "automation", label: "自动化", href: workHref({ view: "automation", project }) }] : []),
  ]} />;
}

function ProjectFilter({ route, view, projects, onNavigate }: {
  readonly route: RouteSnapshot; readonly view: WorkView; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void;
}) {
  const current = route.params.project ?? "";
  const known = !current || current === "none" || projects.some((item) => item.slug === current);
  return <label className="oc-work-filter"><span>项目</span>
    <ComboBox label="项目" value={current} onChange={(value) => onNavigate(workHref({
      view: view === "automation" && (!value || value === "none") ? "board" : view,
      project: value || undefined,
      q: view === "board" || view === "dag" ? route.params.q : undefined,
    }))} options={[{ value: "", label: "全部项目" }, { value: "none", label: "无项目" },
      ...(!known ? [{ value: current, label: current }] : []), ...projects.map((item) => ({ value: item.slug, label: item.title }))]} /></label>;
}

function WorkIdentity({ route, view, projects, onNavigate, actions }: {
  readonly route: RouteSnapshot; readonly view: WorkView; readonly projects: readonly ProjectCard[];
  readonly onNavigate: (href: string) => void; readonly actions?: ReactNode;
}) {
  const project = route.params.project ?? "";
  const title = { board: "工作", dag: "依赖图", dispatch: "任务派发", automation: "项目自动化" }[view];
  return <IdentityBand eyebrow="Work" title={title} meta={<span>{projectFilterLabel(project, projects)} · 任务可以属于一个项目，也可以不属于任何项目</span>}
    actions={<div className="oc-work-identity-actions"><ProjectFilter route={route} view={view} projects={projects} onNavigate={onNavigate} />{actions}{view === "board" ? <ModuleActions module="work" /> : null}</div>} />;
}

function taskActionLabel(task: ProjectTask, status: "todo" | "running" | "blocked" | "done"): string {
  return task.execution.mode === "automatic" && task.status === "blocked" && status === "todo"
    ? "重新执行" : statusLabel[status];
}

// ---- Create -----------------------------------------------------------------

type CreateMode = "manual" | "automatic" | "autopilot";

/** OC Autopilot (ADR 0155): which machine and Agent run it; a pointer to add a machine when none is online. */
function AutopilotChoice({ project, machine, agent, onMachine, onAgent }: {
  readonly project: string | null; readonly machine: string; readonly agent: string;
  readonly onMachine: (value: string) => void; readonly onAgent: (value: string) => void;
}) {
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.autopilotSetup());
  const machines = unattendedMachines(dispatch.data, project);
  const labels = new Map((setup.data?.agents ?? []).map((row) => [row.id, row.label] as const));
  const chosen = machines.find((row) => row.machine === machine);
  const agents = [...new Set((chosen ? [chosen] : machines).flatMap((row) => row.agents))].sort();
  if (dispatch.isPending) return <section className="oc-m5-create-readiness"><span>自动驾驶</span><p>正在查看你的机器…</p></section>;
  if (!machines.length) {
    return <section className="oc-m5-create-readiness"><span>自动驾驶 · 还没有在线的机器</span>
      <p>自动驾驶需要在跑 Agent 的机器上装一次 OC 自动驾驶。<a href="/cockpit?v=agent&agent_view=autopilot">去添加机器 →</a></p>
      <small>也可以先创建，任务会等机器上线后被领走。</small></section>;
  }
  return <section className="oc-m5-create-readiness" data-ready="true"><span>自动驾驶</span>
    <label>在哪台机器上<select value={machine} onChange={(event) => { onMachine(event.target.value); onAgent(""); }}>
      <option value="">任意在线的机器</option>
      {machines.map((row) => <option key={row.machine} value={row.machine}>{row.label} · {machineLoadLabel(row)}</option>)}
    </select></label>
    <label>用哪个 Agent<select value={agent} onChange={(event) => onAgent(event.target.value)}>
      <option value="">任意就绪的 Agent</option>
      {agents.map((id) => <option key={id} value={id}>{labels.get(id) ?? id}</option>)}
    </select></label>
    <p>机器上的 Agent 会一轮轮推进到提交通过验收；卡住会自动重开，叫停几秒内生效。</p></section>;
}

/** A new whole affair; the Project is optional ("无项目"). */
export function CreateTask({ defaultProject, projects, busy, onCancel, onCreate }: {
  readonly defaultProject: string;
  readonly projects: readonly ProjectCard[];
  readonly busy: boolean;
  readonly onCancel: () => void;
  readonly onCreate: (request: Extract<TaskMutationRequest, { action: "create" }>, project: string | null) => void;
}) {
  const [title, setTitle] = useState(""); const [description, setDescription] = useState(""); const [acceptance, setAcceptance] = useState("");
  const [requestId] = useState(() => crypto.randomUUID());
  const [project, setProject] = useState(defaultProject);
  const [brief, setBrief] = useState(""); const [mode, setMode] = useState<CreateMode>("manual");
  const [machine, setMachine] = useState(""); const [agent, setAgent] = useState("");
  const automatic = mode !== "manual";
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const objective = description.trim() || title.trim();
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({ action: "create", request_id: requestId, title: title.trim(), description, acceptance: criteria, dependencies: [], execution_mode: automatic ? "automatic" : "manual", ...(automatic ? { use_project_default_agent: true as const } : {}), ...(mode === "autopilot" ? { unattended: true as const, ...(machine ? { machine } : {}), ...(agent ? { agent } : {}) } : {}), ...(brief.trim() ? { brief: brief.trim() } : {}), spec: { objective, desired_outcomes: [objective], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] } }, project || null); }}>
    <span>新建完整任务 · {taskProjectLabel(project)}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>所属项目<select value={project} onChange={(event) => setProject(event.target.value)}><option value="">无项目</option>{projects.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>推进方式<select value={mode} onChange={(event) => setMode(event.target.value as CreateMode)}><option value="manual">我来推进</option><option value="automatic">交给 Agent（它来领取）</option><option value="autopilot">自动驾驶（在你的机器上持续执行到通过）</option></select></label>
    <label className="oc-m5-create-acceptance">完成标准 <small>每行一条，Agent 会据此提交验收证据</small><textarea required rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：变更已部署到测试环境"} /></label>
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "autopilot" ? <AutopilotChoice project={project || null} machine={machine} agent={agent} onMachine={setMachine} onAgent={setAgent} /> : null}
    {mode === "automatic" ? <section className="oc-m5-create-readiness" data-ready="true"><span>AGENT 领取</span><p>Task 就绪后，{project ? "服务这个项目的" : "已接入的"} Agent 会在下一次查看时领取并执行；可在“工作 / 任务派发”里看到它的进展。</p></section> : null}
    <div><button disabled={busy || !title.trim() || criteria.length === 0}>{busy ? "正在创建…" : "创建 Task"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}

// ---- Board ------------------------------------------------------------------

function AffairDetail({ task, busy, onMutate, onOpenDag, onOpenProject }: {
  readonly task: ProjectTask;
  readonly busy: boolean;
  readonly onMutate: (request: TaskMutationRequest) => void;
  readonly onOpenDag: () => void;
  readonly onOpenProject: (project: string) => void;
}) {
  return <aside className="oc-m5-task-detail oc-m5-affair-detail"><span>完整任务 · #{task.id}</span><h2>{task.title}</h2><p>{task.description || "这件任务还没有补充目标说明。"}</p>
    <ModuleActions inline module="work" target={{ kind: "task", id: task.id, title: task.title }} />
    <button type="button" className="oc-m5-open-dag" onClick={onOpenDag}>进入依赖图 · {task.dag.size ?? 1} 个 Task →</button>
    <dl><div><dt>所属项目</dt><dd>{task.project ? <button type="button" className="oc-work-project-link" onClick={() => onOpenProject(task.project!)}>{task.project}</button> : "无项目"}</dd></div><div><dt>整件事状态</dt><dd>{statusLabel[task.status]}</dd></div><div><dt>执行拆解</dt><dd>{task.dag.size ?? 1} 个 Task</dd></div></dl>
    <section className="oc-m5-affair-actions"><header><span>整件事</span><strong>推进状态</strong></header><div>{(["todo", "running", "blocked", "done"] as const).map((status) => <button type="button" key={status} disabled={busy || task.status === status || status === "done" && task.execution.mode === "automatic"} title={status === "todo" && task.execution.mode === "automatic" && task.status === "blocked" ? "保留之前的领取记录，让 Agent 按当前 Task 内容重新领取" : status === "done" && task.execution.mode === "automatic" ? "自动任务由领取它的 Agent 提交执行发现并通过全部验收后完成" : undefined} onClick={() => onMutate({ action: "move", task_id: task.id, status, expected_revision: task.revision })}>{taskActionLabel(task, status)}</button>)}</div></section>
  </aside>;
}

function projectHref(slug: string): string {
  return `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${slug}` }).toString()}`;
}

function TaskCards({ tasks, selectedId, filtered, open, openDag, column }: {
  readonly tasks: readonly ProjectTask[]; readonly selectedId: string; readonly filtered: boolean;
  readonly open: (id: string) => void; readonly openDag: (id: string) => void;
  readonly column: string;
}) {
  const card = (task: ProjectTask) => <ContextMenu key={task.id} label="任务操作" items={[
    { id: "open", label: "打开任务", onSelect: () => open(task.id) },
    { id: "dag", label: "查看依赖图", onSelect: () => openDag(task.id) },
  ]}><button type="button" className="oc-work-card" data-dag-role={task.dag.role} data-restoration-key={`task:${task.id}`}
    aria-current={selectedId === task.id || undefined} onClick={() => open(task.id)}>
    <small>任务 #{task.id}{filtered ? "" : ` · ${taskProjectLabel(task.project)}`}</small><strong>{task.title}</strong>
    <small>{task.dag.size ?? 1} 个执行 Task</small>
  </button></ContextMenu>;
  return tasks.length > 100 ? <VirtualList items={tasks} itemKey={(task) => task.id} label="任务" estimateSize={100} restorationKey={`work:${column}`}>{card}</VirtualList> : <>{tasks.map(card)}</>;
}

function WorkBoard({ route, projects, onNavigate }: { readonly route: RouteSnapshot; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project ?? "";
  const query = route.params.q ?? "";
  const selectedId = route.params.task ?? "";
  // A direct Task route is an object read, not a five-column board read. Load
  // the complete Task first, then hydrate the board in the background.
  const selectedQuery = useQuery({ ...workQueries.task(selectedId), enabled: Boolean(selectedId) });
  const columns = useTaskBoard(project, query, !selectedId || !selectedQuery.isPending);
  const loaded = columns.flatMap((column) => column.query.data?.pages.flatMap((value) => value.tasks) ?? []);
  const selectedCandidate = selectedQuery.data ?? loaded.find((task) => task.id === selectedId);
  const selected = selectedCandidate?.dag.role === "root" ? selectedCandidate : undefined;
  const mutation = useMutation({
    mutationFn: ({ request, project: target }: { readonly request: TaskMutationRequest; readonly project?: string | null }) => workApi.mutate(request, target),
    onSuccess: () => invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]),
  });
  const [creating, setCreating] = useState(false);
  useEffect(() => registerCommands("work-board", [{
    id: "work.new-task", label: "新建任务", group: "surface",
    run: () => setCreating(true),
  }]), []);
  const boardPending = columns.every((column) => column.query.isPending) && !selected;
  const firstError = columns.find((column) => column.query.isError)?.query.error;
  const filtered = Boolean(project);
  return <F6BoardTaskObject label="工作 · 看板" state={boardPending ? "loading" : firstError ? "partial" : "normal"} route={{ canonicalHref: workHref({ project: project || undefined }), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "tasks-title" }} onNavigate={onNavigate}
    identity={<WorkIdentity route={route} view="board" projects={projects} onNavigate={onNavigate} actions={<button type="button" onClick={() => setCreating((value) => !value)}>＋ 新建任务</button>} />}
    tertiaryNavigation={<WorkNavigation route={route} current="board" task={selected?.id} onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-project-task-toolbar"><label data-grow="true"><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(workHref({ project: project || undefined, q: event.target.value || undefined }))} placeholder="任务目标" /></label><button type="button" onClick={() => columns.forEach((column) => void column.query.refetch())}>刷新</button></div>}
    primary={<div className="oc-m5-board" id="tasks-title" tabIndex={-1}>{creating ? <CreateTask defaultProject={project && project !== "none" ? project : ""} projects={projects} busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request, target) => mutation.mutate({ request, project: target }, { onSuccess: () => setCreating(false) })} /> : null}
      {mutation.isError ? <p role="alert" className="oc-m5-mutation-error">{mutation.error instanceof Error ? mutation.error.message : "写入失败"}</p> : null}
      {columns.map(({ status, query: column }) => {
        const rows = column.data?.pages.flatMap((value) => value.tasks) ?? [], total = column.data?.pages[0]?.total ?? rows.length;
        return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>
          {column.isPending ? <p aria-live="polite">正在读取本列…</p> : column.isError ? <p role="alert">本列暂不可达。</p> : null}
          <TaskCards tasks={rows} selectedId={selected?.id ?? ""} filtered={filtered} column={status}
            open={(task) => onNavigate(workHref({ project: project || undefined, q: query || undefined, task }))}
            openDag={(task) => onNavigate(workHref({ view: "dag", project: project || undefined, q: query || undefined, task }))} />
          {column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}
        </section>;
      })}</div>}
    detail={selected ? <AffairDetail task={selected} busy={mutation.isPending} onMutate={(request) => mutation.mutate({ request })} onOpenProject={(slug) => onNavigate(projectHref(slug))} onOpenDag={() => onNavigate(workHref({ view: "dag", project: project || undefined, q: query || undefined, task: selected.id }))} /> : route.params.task && (selectedQuery.isError && selectedQuery.data === undefined) ? <aside className="oc-m5-task-empty"><span>完整任务</span><h2>这件任务无法读取</h2><p>{selectedQuery.error instanceof Error ? selectedQuery.error.message : "请检查任务是否仍然存在。"}</p></aside> : <aside className="oc-m5-task-empty"><span>完整任务</span><h2>选择一件任务</h2><p>看板只展示完整任务；进入依赖图后再处理具体 Task。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Filter", value: projectFilterLabel(project, projects) }, { label: "Card", value: "one Root Task per affair" }, { label: "State", value: firstError ? "partial" : "authority confirmed" }]} />} />;
}

// ---- Dependency graph ---------------------------------------------------------

function executionLabel(task: ProjectTask): string {
  if (task.execution.mode !== "automatic") return "人工推进";
  if (!task.execution.unattended) return "交给 Agent";
  const where = task.execution.machine ? task.execution.machine.replace(/^machine:\/\//, "") : "任意机器";
  return `自动驾驶 · ${where}${task.execution.agent ? ` · ${task.execution.agent}` : ""}`;
}

const contextLabels: Record<TaskContextDocument["name"], { readonly title: string; readonly description: string }> = {
  "spec.md": { title: "事项说明", description: "整件事的目标、范围、约束与成功标准" },
  "brief.md": { title: "任务约定", description: "目标、范围与完成标准" },
  "inherited.md": { title: "上游交接", description: "依赖 Task 自动汇入的执行发现" },
  "notes.md": { title: "续做笔记", description: "同一 Task 内留给下一次继续工作的现场说明" },
  "findings.md": { title: "执行发现", description: "提供给用户和下游 Task 的可靠结论" },
  "acceptance.md": { title: "验收证据", description: "逐项验证结果和最终通过结论" },
};

function TaskContextPanel({ taskId }: { readonly taskId: string }) {
  const query = useQuery({ ...workQueries.context(taskId), enabled: Boolean(taskId) });
  return <section className="oc-m5-task-context"><header><span>协作材料</span><strong>随执行自动流转</strong></header>{query.isPending ? <p>正在读取 Task 协作材料…</p> : (query.isError && query.data === undefined) ? <p role="alert">{query.error instanceof Error ? query.error.message : "协作材料不可达"}</p> : <div>{query.data?.documents.map((document) => { const labels = contextLabels[document.name]; return <details key={document.name} open={document.name === "acceptance.md" && document.present}><summary><span><strong>{labels.title}</strong><small>{labels.description}</small></span><em>{document.present ? "已有内容" : "等待产生"}</em></summary>{document.present ? <pre>{document.content}</pre> : <p>这份材料会在相关执行阶段自动产生。</p>}{document.truncated ? <small>内容已按读取预算截断。</small> : null}</details>; })}</div>}</section>;
}

export function TaskDetail({ task, busy, onMutate, relation }: { readonly task: ProjectTask; readonly busy: boolean; readonly onMutate: (request: TaskMutationRequest) => void; readonly relation?: { readonly upstream: string[]; readonly downstream: string[]; readonly root: boolean } }) {
  const [dependency, setDependency] = useState("");
  return <aside className="oc-m5-task-detail"><span>执行 TASK #{task.id}{relation?.root ? " · 最终集成" : ""}</span><h2>{task.title}</h2><p>{task.description || "没有执行说明。"}</p>
    <ModuleActions inline module="work" target={{ kind: "task", id: task.id, title: task.title }} />
    <dl><div><dt>所属项目</dt><dd>{taskProjectLabel(task.project)}</dd></div><div><dt>状态</dt><dd>{statusLabel[task.status]}</dd></div><div><dt>推进方式</dt><dd>{executionLabel(task)}</dd></div>{task.execution.mode === "automatic" ? <div><dt>执行材料</dt><dd>{task.execution.materials_committed ? "已发布，可派发" : "待补齐，不会派发"}</dd></div> : null}{task.assignee ? <div><dt>兼容执行身份</dt><dd>{task.assignee}</dd></div> : null}<div><dt>协作上下文</dt><dd>{task.context_ref ? "已建立" : "未建立"}</dd></div></dl>
    {relation ? <dl className="oc-m5-task-relation"><div><dt>直接上游</dt><dd>{relation.upstream.length ? relation.upstream.map((id) => `#${id}`).join("、") : "无"}</dd></div><div><dt>直接下游</dt><dd>{relation.downstream.length ? relation.downstream.map((id) => `#${id}`).join("、") : relation.root ? "最终汇点" : "无"}</dd></div></dl> : null}
    <div className="oc-m5-task-actions">{(["todo", "running", "blocked", "done"] as const).map((status) => <button type="button" key={status} disabled={busy || task.status === status || status === "done" && task.execution.mode === "automatic"} title={status === "todo" && task.execution.mode === "automatic" && task.status === "blocked" ? "保留之前的领取记录，让 Agent 按当前 Task 内容重新领取" : status === "done" && task.execution.mode === "automatic" ? "自动 Task 由领取它的 Agent 提交执行发现并通过全部验收后完成" : undefined} onClick={() => onMutate({ action: "move", task_id: task.id, status, expected_revision: task.revision })}>{taskActionLabel(task, status)}</button>)}<button type="button" disabled={busy} onClick={() => onMutate({ action: "archive", task_id: task.id })}>归档</button></div>
    {task.execution.mode === "automatic" && task.status !== "done" ? <p className="oc-m5-task-completion-note">自动 Task 会在产出执行发现并明确全部验收通过后完成。</p> : null}
    <section className="oc-m5-task-dependencies"><header><span>上游协作</span><strong>{task.dependencies.length ? `${task.dependencies.length} 个 Task` : "没有依赖"}</strong></header>{task.dependencies.length ? <div>{task.dependencies.map((id) => <span key={id}>Task #{id}<button type="button" aria-label={`移除 Task ${id} 依赖`} disabled={busy} onClick={() => onMutate({ action: "remove_dependency", task_id: task.id, depends_on: id })}>×</button></span>)}</div> : <p>连接上游 Task 后，执行前会自动汇入它的“执行发现”。</p>}<form onSubmit={(event) => { event.preventDefault(); const id = dependency.trim().replace(/^#/, ""); if (!/^\d+$/.test(id)) return; onMutate({ action: "add_dependency", task_id: task.id, depends_on: id }); setDependency(""); }}><input aria-label="上游 Task 编号" inputMode="numeric" pattern="#?[0-9]+" value={dependency} onChange={(event) => setDependency(event.target.value)} placeholder="Task 编号" /><button disabled={busy || !/^#?\d+$/.test(dependency.trim())}>添加上游</button></form></section>
    <TaskContextPanel taskId={task.id} />
    <LeasePanel task={task} />
  </aside>;
}

function WorkDag({ route, projects, onNavigate }: { readonly route: RouteSnapshot; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project || undefined;
  const q = route.params.q || undefined;
  const task = route.params.task ?? "";
  const [draft, setDraft] = useState(task);
  useEffect(() => setDraft(task), [task]);
  const dag = useQuery({ ...workQueries.dag(task), enabled: /^\d+$/.test(task) });
  const selectedId = route.params.sel ?? dag.data?.selected_id ?? task;
  const selected = dag.data?.cards.find((card) => card.id === selectedId);
  const upstream = dag.data?.links.filter((link) => link.child === selectedId).map((link) => link.parent) ?? [];
  const downstream = dag.data?.links.filter((link) => link.parent === selectedId).map((link) => link.child) ?? [];
  const rootTask = dag.data?.root_id || task;
  const mutation = useMutation({ mutationFn: (request: TaskMutationRequest) => workApi.mutate(request), onSuccess: async () => invalidateAfterReceipt([queryKeys.work.board(), queryKeys.work.dag(task)]) });
  return <F7GraphObjectDetail label="工作 · 依赖图" state={(dag.isError && dag.data === undefined) ? "partial" : "normal"} route={{ canonicalHref: workHref({ view: "dag", project, q, task: task || undefined, sel: route.params.sel }), detailParam: "sel", detailPresentation: "split", detailPersistent: true, selectionActive: Boolean(selected), restorationKey: "task-dag-title", parent: { href: workHref({ project, q, task: rootTask || undefined }), label: "返回看板", restorationKey: `task:${rootTask}` } }} onNavigate={onNavigate}
    identity={<WorkIdentity route={route} view="dag" projects={projects} onNavigate={onNavigate} />}
    tertiaryNavigation={<WorkNavigation route={route} current="dag" task={rootTask || undefined} onNavigate={onNavigate} />}
    toolbar={<form className="oc-m5-task-toolbar oc-m5-dag-toolbar" onSubmit={(event) => { event.preventDefault(); if (/^\d+$/.test(draft)) onNavigate(workHref({ view: "dag", project, q, task: draft })); }}><label><span>任务编号</span><input inputMode="numeric" pattern="[0-9]+" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="例如 305" /></label><button disabled={!/^\d+$/.test(draft)}>打开依赖图</button></form>}
    primary={<section className="oc-m5-dag-workspace" id="task-dag-title" tabIndex={-1}>{!task ? <div className="oc-m5-dag-empty"><strong>从看板选择一件工作</strong><p>依赖图展示一件完整工作的上下游执行关系，无论它是否属于某个项目。</p></div> : dag.isPending ? <div className="oc-m5-dag-empty"><strong>正在读取完整依赖图…</strong></div> : (dag.isError && dag.data === undefined) ? <div className="oc-m5-dag-empty" role="alert"><strong>这件工作的依赖图未能完整读取</strong><p>{dag.error instanceof Error ? dag.error.message : "请核实 Task 编号。"}</p></div> : <TaskDagCanvas graph={dag.data} selectedId={selectedId} onSelect={(id) => onNavigate(workHref({ view: "dag", project, q, task, sel: id }))} />}</section>}
    detail={selected && dag.data ? <TaskDetail task={selected} busy={mutation.isPending} onMutate={(request) => mutation.mutate(request)} relation={{ upstream, downstream, root: selected.id === dag.data.root_id }} /> : <aside className="oc-m5-task-empty"><span>执行 TASK</span><h2>选择一个执行节点</h2><p>这里查看依赖、协作材料，以及 Agent 的领取、进展和问答。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Project", value: taskProjectLabel(dag.data?.project) }, { label: "Contract", value: "one Root Task dependency closure" }, { label: "Limit", value: "100, explicit overflow" }]} />} />;
}

// ---- Project automation note --------------------------------------------------

/** One Project's `resources/automation.md` plus its dispatch state; only offered under a Project filter. */
function WorkAutomation({ route, projects, onNavigate }: { readonly route: RouteSnapshot; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const slug = route.params.project ?? "";
  const title = projects.find((item) => item.slug === slug)?.title ?? slug;
  const dispatch = useQuery(agentQueries.projectDispatch(slug));
  const definitionRef = `project://${slug}/context/resources/automation.md`;
  const definition = useQuery(spaceQueries.resourceBody(slug, definitionRef));
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  useEffect(() => setDraft(definition.data?.content ?? `# ${title} 自动化\n\n## 触发条件\n\n## 执行动作\n\n## 验收与人工介入\n`), [definition.data?.content, title]);
  const saveDefinition = useMutation({
    mutationFn: () => spaceApi.writeResource(slug, definitionRef, draft, definition.data?.etag),
    onSuccess: async () => { setEditing(false); await client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(slug, definitionRef) }); },
  });
  const row = dispatch.data?.projects.find((item) => item.project === slug);
  const held = dispatch.data?.held.filter((lease) => lease.project === slug) ?? [];
  // Schedules live on OC Autopilot machines; OC only shows what they report (ADR 0155).
  const schedules = (dispatch.data?.machines ?? []).flatMap((machine) => machine.schedules
    .filter((schedule) => schedule.project === slug)
    .map((schedule) => ({ ...schedule, machine: machine.label, online: machine.online })));
  const pause = useMutation({
    mutationFn: (paused: boolean) => agentApi.pause({ paused, project: slug }),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.agent.all]),
  });
  return <F2ObjectWorkspace label="工作 · 自动化" state={(dispatch.isError && dispatch.data === undefined) ? "partial" : "normal"} route={{ canonicalHref: workHref({ view: "automation", project: slug }), restorationKey: "project-automation-title" }} onNavigate={onNavigate}
    identity={<WorkIdentity route={route} view="automation" projects={projects} onNavigate={onNavigate} />}
    tertiaryNavigation={<WorkNavigation route={route} current="automation" onNavigate={onNavigate} />}
    primary={<section className="oc-project-automation" id="project-automation-title" tabIndex={-1}>
      <header><h2>{title} 如何持续运行</h2><p>定义留在项目资料中。就绪的自动 Task 由服务这个项目的 Agent 自己领取；OC 只记录，不调度也不启动 Agent。</p></header>
      <article className="oc-project-automation__definition"><header><div><span>项目内定义</span><strong>resources/automation.md</strong></div>{!editing ? <button type="button" onClick={() => setEditing(true)}>{definition.data ? "编辑说明" : "创建说明"}</button> : null}</header>
        {editing ? <><textarea aria-label="自动化说明" rows={16} value={draft} onChange={(event) => setDraft(event.target.value)} /><div><button type="button" disabled={saveDefinition.isPending || !draft.trim()} onClick={() => saveDefinition.mutate()}>保存项目定义</button><button type="button" onClick={() => { setEditing(false); setDraft(definition.data?.content ?? draft); }}>取消</button></div></> : definition.isPending ? <p>正在读取项目定义…</p> : definition.data ? <pre>{definition.data.content}</pre> : <p>尚未定义。这里先用普通项目文本描述触发条件、动作、验收与人工介入，不引入新的自动化模型。</p>}
        {saveDefinition.isError ? <p role="alert">{saveDefinition.error instanceof Error ? saveDefinition.error.message : "自动化说明保存失败"}</p> : null}
      </article>
      {schedules.length ? <article className="oc-project-automation__definition"><header><div><span>机器上的定时</span><strong>由 OC 自动驾驶在各自机器上运行，这里只显示</strong></div></header>
        <ul>{schedules.map((schedule) => <li key={`${schedule.machine}:${schedule.id}`}><strong>{schedule.title}</strong> · {schedule.every} · {schedule.machine}{schedule.online ? "" : "（离线）"}<small>上次 {instantLabel(schedule.last_run_at)} · 下次 {instantLabel(schedule.next_run_at)}</small></li>)}</ul>
        <p>改定时请在那台机器上用 <code>oc-autopilot schedule</code>。到点时自动驾驶会在本项目建一张自动驾驶任务并自己领走。</p></article> : null}
    </section>}
    detail={<aside className="oc-project-automation__policy"><span>任务派发</span>{dispatch.isPending ? <p>正在读取派发状态…</p> : (dispatch.isError && dispatch.data === undefined) || !row ? <p role="alert">{dispatch.error instanceof Error ? dispatch.error.message : "派发状态暂不可达。"}</p> : <><strong>{row.paused ? "本项目已暂停派发" : row.accepting ? "正在接受领取" : "全局派发已暂停"}</strong><dl><div><dt>等待领取</dt><dd>{row.waiting} 个 Task</dd></div><div><dt>正在进行</dt><dd>{held.length} 个 Task</dd></div></dl><button type="button" disabled={pause.isPending} onClick={() => pause.mutate(!row.paused)}>{row.paused ? "恢复本项目派发" : "暂停本项目派发"}</button><p>暂停只影响新的领取；已经被领取的 Task 继续进行。</p></>}{pause.isError ? <p role="alert">{pause.error instanceof Error ? pause.error.message : "派发状态未能更新"}</p> : null}<button type="button" onClick={() => onNavigate(workHref({ view: "dispatch", project: slug }))}>查看本项目的任务派发 →</button></aside>}
    evidence={<EvidenceFooter {...(dispatch.data ? { observedAt: dispatch.data.observed_at } : {})} items={[{ label: "Definition", value: definitionRef }, { label: "Dispatch", value: row ? (row.paused ? "paused" : "accepting") : "unknown" }]} />} />;
}

// ---- Surface ------------------------------------------------------------------

export function WorkSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const { projects } = useProjectOptions();
  if (surfaceId === "work.dag") return <WorkDag route={route} projects={projects} onNavigate={onNavigate} />;
  if (surfaceId === "work.automation") return <WorkAutomation route={route} projects={projects} onNavigate={onNavigate} />;
  if (surfaceId === "work.dispatch") return <DispatchSurface project={route.params.project ?? ""}
    identity={<WorkIdentity route={route} view="dispatch" projects={projects} onNavigate={onNavigate} />}
    navigation={<WorkNavigation route={route} current="dispatch" onNavigate={onNavigate} />} onNavigate={onNavigate} />;
  return <WorkBoard route={route} projects={projects} onNavigate={onNavigate} />;
}
