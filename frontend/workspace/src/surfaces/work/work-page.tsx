import { useEffect, useRef, useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import { TASK_STATUS_LABEL, type ProjectTask, type TaskContextDocument, type TaskMutationRequest, type TaskStatus } from "@oc/contract/task";
import { ComboBox, Skeleton, VirtualList } from "@/ui/primitives";
import { ViewNavigation } from "@/ui";
import {
  instantLabel, invalidateAfterReceipt, queryKeys, spaceQueries, taskProjectLabel, useAfterPrimary, useReadsSettled, useSeen, workApi, workQueries,
} from "@/query";
import type { ActionTarget } from "@/query";
import { confirmAndCall, registerDirectActions, ResourceEmpty, ResourcePage } from "../resource";
import type { DirectActionContext, DirectActionHandler } from "../resource";
import { CreateTask } from "./create-task";
import { LeasePanel } from "./lease-panel";
import { useTaskBoard } from "./task-board";
import { TaskDagCanvas } from "./task-dag";
import "./work-board.css";
import "./work-page.css";

export type WorkView = "board" | "dag";

export const statusLabel: Readonly<Record<TaskStatus, string>> = TASK_STATUS_LABEL;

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

function failure(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

/** Every visible Project, for the filter and the create form. `enabled` holds the read back on a first open. */
export function useProjectOptions(enabled = true): readonly ProjectCard[] {
  const index = useQuery({ ...spaceQueries.index("", ""), enabled });
  return index.data?.projects ?? [];
}

export function WorkTabs({ route, current, task, onNavigate }: {
  readonly route: RouteSnapshot; readonly current: WorkView; readonly task?: string | undefined; readonly onNavigate: (href: string) => void;
}) {
  const project = route.params.project;
  const q = route.params.q;
  return <ViewNavigation label="工作视图" current={current} onNavigate={onNavigate} items={[
    { id: "board", label: "看板", href: workHref({ project, q, task }) },
    { id: "dag", label: "依赖图", href: workHref({ view: "dag", project, q, task }) },
  ]} />;
}

export function ProjectFilter({ route, view, projects, onNavigate }: {
  readonly route: RouteSnapshot; readonly view: WorkView; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void;
}) {
  const current = route.params.project ?? "";
  const known = !current || current === "none" || projects.some((item) => item.slug === current);
  return <label className="oc-work-filter"><span>项目</span>
    <ComboBox label="项目" value={current} onChange={(value) => onNavigate(workHref({
      view,
      project: value || undefined,
      q: route.params.q,
    }))} options={[{ value: "", label: "全部项目" }, { value: "none", label: "无项目" },
      ...(!known ? [{ value: current, label: current }] : []), ...projects.map((item) => ({ value: item.slug, label: item.title }))]} /></label>;
}

function executionLabel(task: ProjectTask): string {
  if (task.execution.mode !== "automatic") return "我来推进";
  if (!task.execution.unattended) return "交给 Agent";
  const where = task.execution.machine ? task.execution.machine.replace(/^machine:\/\//, "") : "任意机器";
  return `托管 · ${where}${task.execution.agent ? ` · ${task.execution.agent}` : ""}`;
}

function taskActionLabel(task: ProjectTask, status: "todo" | "running" | "blocked" | "done"): string {
  return task.execution.mode === "automatic" && task.status === "blocked" && status === "todo"
    ? "重新执行" : statusLabel[status];
}

// ---- collection ------------------------------------------------------------------

function TaskCard({ task, selected, filtered, onOpen }: {
  readonly task: ProjectTask; readonly selected: boolean; readonly filtered: boolean; readonly onOpen: () => void;
}) {
  return <button type="button" className="oc-work-card" data-task-row={task.id} data-dag-role={task.dag.role}
    data-restoration-key={`task:${task.id}`} aria-current={selected || undefined} onClick={onOpen}>
    <small>任务 #{task.id}{filtered ? "" : ` · ${taskProjectLabel(task.project)}`}</small><strong>{task.title}</strong>
    <small>{task.dag.size ?? 1} 个执行 Task</small>
  </button>;
}

function Board({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project ?? "";
  const query = route.params.q ?? "";
  const columns = useTaskBoard(project, query);
  const empty = columns.every((column) => column.query.data && !column.query.data.pages[0]?.tasks.length) && !query;
  if (empty) return <ResourceEmpty title="还没有任务" />;
  return <div className="oc-m5-board" id="tasks-title" tabIndex={-1}>
    {columns.map(({ status, query: column }) => {
      const rows = column.data?.pages.flatMap((value) => value.tasks) ?? [], total = column.data?.pages[0]?.total ?? rows.length;
      const card = (task: ProjectTask) => <TaskCard key={task.id} task={task} selected={false} filtered={Boolean(project)}
        onOpen={() => onNavigate(workHref({ project: project || undefined, q: query || undefined, task: task.id }))} />;
      return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>
        {column.isPending ? <Skeleton rows={3} label="正在读取本列…" /> : column.isError ? <p role="alert">本列暂时读不到。</p> : null}
        {rows.length > 100 ? <VirtualList items={rows} itemKey={(task) => task.id} label="任务" estimateSize={100} restorationKey={`work:${status}`}>{card}</VirtualList> : rows.map(card)}
        {column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}
      </section>;
    })}
  </div>;
}

/** The narrow column beside an opened Task: the same tasks, grouped by status. */
function TaskList({ groups, selected, onOpen, header }: {
  readonly groups: readonly { readonly status: TaskStatus; readonly tasks: readonly ProjectTask[] }[];
  readonly selected: string; readonly onOpen: (id: string) => void; readonly header?: ReactNode;
}) {
  return <nav className="oc-work-list" aria-label="任务">
    {header}
    {groups.filter((group) => group.tasks.length).map((group) => <section key={group.status}>
      <h2>{statusLabel[group.status]} · {group.tasks.length}</h2>
      {group.tasks.map((task) => <button type="button" key={task.id} data-task-row={task.id} aria-current={task.id === selected || undefined}
        onClick={() => onOpen(task.id)}>{task.title}</button>)}
    </section>)}
  </nav>;
}

function BoardList({ route, selected, onNavigate }: { readonly route: RouteSnapshot; readonly selected: string; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project ?? "";
  const query = route.params.q ?? "";
  const columns = useTaskBoard(project, query);
  const groups = columns.map(({ status, query: column }) => ({ status, tasks: column.data?.pages.flatMap((value) => value.tasks) ?? [] }));
  return <TaskList groups={groups} selected={selected}
    onOpen={(id) => onNavigate(workHref({ project: project || undefined, q: query || undefined, task: id }))} />;
}

function Dag({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project || undefined;
  const q = route.params.q || undefined;
  const task = route.params.task ?? "";
  const [draft, setDraft] = useState(task);
  useEffect(() => setDraft(task), [task]);
  const dag = useQuery({ ...workQueries.dag(task), enabled: /^\d+$/.test(task) });
  return <section className="oc-m5-dag-workspace" id="task-dag-title" tabIndex={-1}>
    <form className="oc-m5-task-toolbar oc-m5-dag-toolbar" onSubmit={(event) => { event.preventDefault(); if (/^\d+$/.test(draft)) onNavigate(workHref({ view: "dag", project, q, task: draft })); }}>
      <label><span>任务编号</span><input inputMode="numeric" pattern="[0-9]+" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="例如 305" /></label>
      <button disabled={!/^\d+$/.test(draft)}>打开依赖图</button></form>
    {!task ? <div className="oc-m5-dag-empty"><strong>从看板选择一件工作</strong><p>依赖图展示一件完整工作的上下游执行关系，无论它是否属于某个项目。</p></div>
      : dag.isPending ? <div className="oc-m5-dag-empty"><strong>正在读取依赖图…</strong></div>
      : dag.isError && !dag.data ? <div className="oc-m5-dag-empty" role="alert"><strong>这件工作的依赖图没有读到</strong><p>{failure(dag.error, "请核对任务编号。")}</p></div>
      : <TaskDagCanvas graph={dag.data} selectedId={route.params.sel ?? ""} onSelect={(id) => onNavigate(workHref({ view: "dag", project, q, task, sel: id }))} />}
  </section>;
}

function DagList({ route, selected, onNavigate }: { readonly route: RouteSnapshot; readonly selected: string; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project || undefined;
  const q = route.params.q || undefined;
  const task = route.params.task ?? "";
  const dag = useQuery({ ...workQueries.dag(task), enabled: /^\d+$/.test(task) });
  const cards = dag.data?.cards ?? [];
  const groups = (["blocked", "running", "ready", "todo", "done"] as const).map((status) => ({ status, tasks: cards.filter((card) => card.status === status) }));
  return <TaskList groups={groups} selected={selected}
    header={<button type="button" className="quiet oc-work-list__back" onClick={() => onNavigate(workHref({ view: "dag", project, q, task }))}>← 回到依赖图</button>}
    onOpen={(id) => onNavigate(workHref({ view: "dag", project, q, task, sel: id }))} />;
}

// ---- object ------------------------------------------------------------------------

const contextLabels: Record<TaskContextDocument["name"], { readonly title: string; readonly description: string }> = {
  "spec.md": { title: "事项说明", description: "整件事的目标、范围、约束与成功标准" },
  "brief.md": { title: "任务约定", description: "目标、范围与完成标准" },
  "inherited.md": { title: "上游交接", description: "依赖 Task 自动汇入的执行发现" },
  "notes.md": { title: "续做笔记", description: "同一 Task 内留给下一次继续工作的现场说明" },
  "findings.md": { title: "执行发现", description: "提供给你和下游 Task 的可靠结论" },
  "acceptance.md": { title: "验收", description: "逐项验证结果和最终通过结论" },
};

function TaskMaterials({ taskId }: { readonly taskId: string }) {
  const query = useQuery(workQueries.context(taskId));
  return <section className="oc-work-section" aria-labelledby="task-materials-title">
    <h2 id="task-materials-title">内容 <small>协作材料，随执行自动流转</small></h2>
    {query.isPending ? <p className="oc-resource-muted">正在读取协作材料…</p>
      : query.isError && !query.data ? <p role="alert">{failure(query.error, "协作材料暂时读不到。")}</p>
      : <div className="oc-m5-task-context">{query.data.documents.map((document) => {
        const labels = contextLabels[document.name];
        return <details key={document.name} open={document.name === "acceptance.md" && document.present}>
          <summary><span><strong>{labels.title}</strong><small>{labels.description}</small></span><em>{document.present ? "已有内容" : "等待产生"}</em></summary>
          {document.present ? <pre>{document.content}</pre> : <p>这份材料会在相关执行阶段自动产生。</p>}
          {document.truncated ? <small>内容太长，只显示了前一部分。</small> : null}
        </details>;
      })}</div>}
  </section>;
}

/** The Task's comments (补充说明); an Agent's comment names the Agent it came through. */
function TaskComments({ taskId }: { readonly taskId: string }) {
  const comments = useQuery({ queryKey: queryKeys.work.comments(taskId), queryFn: ({ signal }) => workApi.comments(taskId, signal), staleTime: 5_000 });
  if (!comments.data?.comments.length) return null;
  return <ol className="oc-work-notes" aria-label="补充说明">{comments.data.comments.map((comment) =>
    <li key={comment.comment_id}><small>{instantLabel(comment.created_at)} · {comment.via ? `Agent「${comment.via}」` : comment.author || "你"} · 补充说明</small><p>{comment.body}</p></li>)}</ol>;
}

function TaskObject({ task, relation, mode, filter, onNavigate }: {
  readonly task: ProjectTask; readonly mode: "board" | "dag"; readonly filter: string | undefined;
  readonly relation?: { readonly downstream: readonly string[]; readonly root: boolean } | undefined;
  readonly onNavigate: (href: string) => void;
}) {
  useSeen("work", `work://task/${task.id}`);
  const lease = useQuery(workQueries.lease(task.id));
  const open = lease.data?.lease && ["active", "waiting_human"].includes(lease.data.lease.state) ? lease.data.lease : null;
  const [dependency, setDependency] = useState("");
  const [error, setError] = useState("");
  const mutate = async (request: TaskMutationRequest) => {
    setError("");
    try {
      await workApi.mutate(request);
      await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
    } catch (reason) { setError(failure(reason, "没有保存，请重试。")); }
  };
  const projectHref = task.project ? `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${task.project}` }).toString()}` : "";
  const dagHref = workHref({ view: "dag", project: filter, task: task.dag.root_id || task.id });
  return <article className="oc-work-object" aria-labelledby="task-object-title">
    <header className="oc-work-object__head">
      <div className="oc-work-object__title">
        <h1 id="task-object-title" tabIndex={-1} data-restoration-key="surface-title">{task.title}</h1>
        <span className="oc-work-status" data-status={open?.state === "waiting_human" ? "waiting" : task.status}>
          {open?.state === "waiting_human" ? "等你回答" : statusLabel[task.status]}</span>
        <small>#{task.id}{relation?.root || task.dag.role === "root" ? " · 整件事" : ""}</small>
      </div>
      <dl className="oc-work-facts">
        <div><dt>项目</dt><dd>{projectHref ? <a href={projectHref} onClick={(event) => { event.preventDefault(); onNavigate(projectHref); }}>{task.project}</a> : "无项目"}</dd></div>
        <div><dt>谁在做</dt><dd>{open ? open.holder.machine ? `${open.holder.agent} · 托管 · ${open.holder.machine_label ?? open.holder.machine}` : open.holder.label || open.holder.agent : "还没人领"}</dd></div>
        <div><dt>推进方式</dt><dd>{executionLabel(task)}</dd></div>
        <div><dt>要先完成</dt><dd className="oc-work-deps">{task.dependencies.length ? task.dependencies.map((id) => <span key={id}>#{id}
          <button type="button" className="quiet" aria-label={`移除 Task ${id} 依赖`} onClick={() => void mutate({ action: "remove_dependency", task_id: task.id, depends_on: id })}>×</button></span>) : "无"}
          <form onSubmit={(event) => { event.preventDefault(); const id = dependency.trim().replace(/^#/, ""); if (!/^\d+$/.test(id)) return; void mutate({ action: "add_dependency", task_id: task.id, depends_on: id }); setDependency(""); }}>
            <input aria-label="上游 Task 编号" inputMode="numeric" pattern="#?[0-9]+" value={dependency} onChange={(event) => setDependency(event.target.value)} placeholder="加上游 #" />
          </form></dd></div>
        {relation ? <div><dt>做完后才能开始</dt><dd>{relation.downstream.length ? relation.downstream.map((id) => `#${id}`).join("、") : relation.root ? "这是最后一步" : "无"}</dd></div> : null}
        {mode === "board" && task.dag.role === "root" ? <div><dt>拆解</dt><dd><a href={dagHref} onClick={(event) => { event.preventDefault(); onNavigate(dagHref); }}>看依赖图 · {task.dag.size ?? 1} 个 Task</a></dd></div> : null}
      </dl>
      {error ? <p role="alert">{error}</p> : null}
    </header>
    <section className="oc-work-section" aria-labelledby="task-description-title">
      <h2 id="task-description-title">说明</h2>
      <p>{task.description || "这件任务还没有补充说明。"}</p>
      {task.execution.mode === "automatic" && task.status !== "done" ? <small className="oc-resource-muted">自动任务会在产出执行发现并明确全部验收通过后完成。</small> : null}
    </section>
    <TaskMaterials taskId={task.id} />
    <section className="oc-work-section" aria-labelledby="task-progress-title">
      <h2 id="task-progress-title">进展</h2>
      <TaskComments taskId={task.id} />
      <LeasePanel task={task} />
    </section>
  </article>;
}

// ---- direct actions --------------------------------------------------------------

function StatusForm({ task, onDone }: { readonly task: ProjectTask; readonly onDone: (text?: string) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const move = async (status: "todo" | "running" | "blocked" | "done") => {
    setBusy(true); setError("");
    try {
      await workApi.mutate({ action: "move", task_id: task.id, status, expected_revision: task.revision });
      await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
      onDone(`已改为「${statusLabel[status]}」。`);
    } catch (reason) { setError(failure(reason, "没有改成，请重试。")); setBusy(false); }
  };
  return <div className="oc-work-form">
    <p>现在是「{statusLabel[task.status]}」。</p>
    <div className="oc-resource-dialog__actions">{(["todo", "running", "blocked", "done"] as const).map((status) =>
      <button type="button" key={status} disabled={busy || task.status === status || status === "done" && task.execution.mode === "automatic"}
        title={status === "done" && task.execution.mode === "automatic" ? "自动任务由领取它的 Agent 提交执行发现并通过全部验收后完成" : undefined}
        onClick={() => void move(status)}>{taskActionLabel(task, status)}</button>)}</div>
    {task.execution.mode === "automatic" && task.status === "blocked" ? <p>「重新执行」保留之前的领取记录，让 Agent 按当前任务内容重新领取。</p> : null}
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="button" onClick={() => onDone()}>取消</button></div>
  </div>;
}

function NoteForm({ task, steer, onDone }: {
  readonly task: ProjectTask;
  /** The control revision of the Agent's open lease; absent when nobody holds the Task. */
  readonly steer: number | undefined;
  readonly onDone: (text?: string) => void;
}) {
  const [body, setBody] = useState("");
  const [direct, setDirect] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form className="oc-work-form" onSubmit={(event) => {
    event.preventDefault();
    if (!body.trim()) return;
    setBusy(true); setError("");
    void (async () => {
      await workApi.addComment(task.id, body.trim());
      // The Agent holding the Task can also take it as its new direction.
      if (direct && steer !== undefined) await workApi.controlLease(task.id, "steer", body.trim().slice(0, 1000), steer);
      await invalidateAfterReceipt([queryKeys.work.comments(task.id), queryKeys.work.lease(task.id)]);
    })().then(() => onDone(direct ? "已补充，并发给正在做的 Agent。" : "已补充。"), (reason: unknown) => { setError(failure(reason, "没有保存，请重试。")); setBusy(false); });
  }}>
    <label>补充说明<textarea autoFocus required rows={5} maxLength={4000} value={body} onChange={(event) => setBody(event.target.value)}
      placeholder="补充背景、改动的要求或注意事项" /></label>
    {steer !== undefined ? <label className="oc-work-form__check"><input type="checkbox" checked={direct} onChange={(event) => setDirect(event.target.checked)} />
      同时作为新方向发给正在做的 Agent（它下一次调用 OC 时收到）</label> : null}
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={busy || !body.trim()}>{busy ? "正在保存…" : "补充"}</button>
      <button type="button" onClick={() => onDone()}>取消</button></div>
  </form>;
}

function CreateTaskDialog({ project, projects: known, onDone, onCreated, onNavigate }: {
  readonly project: string; readonly projects: readonly ProjectCard[]; readonly onDone: () => void; readonly onCreated: (id: string) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  // The form needs the Project list even if the page has not read it yet.
  const read = useProjectOptions();
  const projects = read.length ? read : known;
  return <>
    <CreateTask defaultProject={project} projects={projects} busy={busy} onCancel={onDone} onNavigate={(href) => { onDone(); onNavigate(href); }} onCreate={(request, target) => {
      setBusy(true); setError("");
      void workApi.mutate(request, target).then(async (result) => {
        await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
        const row = (result ?? {}) as { id?: unknown; task?: { id?: unknown } };
        const id = row.id != null ? String(row.id) : row.task?.id != null ? String(row.task.id) : "";
        onDone();
        if (id) onCreated(id);
      }, (reason: unknown) => { setError(failure(reason, "没有建成，请重试。")); setBusy(false); });
    }} />
    {error ? <p role="alert">{error}</p> : null}
  </>;
}

// ---- page --------------------------------------------------------------------------

export function WorkPage({ surfaceId, route, onNavigate }: {
  readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const view: WorkView = surfaceId === "work.dag" ? "dag" : "board";
  const objectId = view === "board" ? route.params.task ?? "" : route.params.sel ?? "";
  const object = useQuery({ ...workQueries.task(objectId), enabled: Boolean(objectId) });
  // The Project list only fills the filter: on a first open the board (or the open
  // Task) is read first, and the list follows once that has answered.
  const boardSettled = useReadsSettled(queryKeys.work.board());
  const primarySettled = objectId ? !object.isPending : view === "board" ? boardSettled : true;
  const projects = useProjectOptions(useAfterPrimary(primarySettled));
  const dag = useQuery({ ...workQueries.dag(route.params.task ?? ""), enabled: view === "dag" && Boolean(objectId) && /^\d+$/.test(route.params.task ?? "") });
  const task = object.data;
  const target: ActionTarget | undefined = objectId ? { kind: "task", id: objectId, title: task?.title ?? `#${objectId}` } : undefined;

  const live = useRef({ task, route, projects });
  live.current = { task, route, projects };
  useEffect(() => {
    const current = async (context: DirectActionContext): Promise<ProjectTask | null> => {
      const id = context.target?.kind === "task" ? context.target.id : "";
      if (!id) return null;
      // A ribbon action needs one mutation-bound snapshot. Resource-stream
      // invalidation is allowed to cancel render queries, so using fetchQuery
      // here could surface TanStack's CancelledError after the person clicked
      // an action but before its confirmation dialog opened.
      return workApi.task(id);
    };
    const heldLease = async (id: string) => (await workApi.lease(id)).lease;
    const refresh = (id: string) => invalidateAfterReceipt([queryKeys.work.lease(id), queryKeys.work.task(id), queryKeys.work.board(), queryKeys.agent.all, queryKeys.hub.all]);
    const handlers: Record<string, DirectActionHandler> = {
      "work.new-task": (context) => {
        const { route: at, projects: options } = live.current;
        const project = at.params.project && at.params.project !== "none" ? at.params.project : "";
        context.open("新建任务", (close) => <CreateTaskDialog project={project} projects={options} onDone={close}
          onCreated={(id) => onNavigate(workHref({ project: at.params.project || undefined, task: id }))} onNavigate={onNavigate} />);
      },
      "work.add-note": async (context) => {
        const task = await current(context);
        if (!task) return;
        const lease = await heldLease(task.id).catch(() => null);
        const steer = lease && ["active", "waiting_human"].includes(lease.state) ? lease.control.revision : undefined;
        context.open("补充说明", (close) => <NoteForm task={task} steer={steer} onDone={(text) => { close(); if (text) context.notify(text); }} />);
      },
      "work.change-status": async (context) => {
        const task = await current(context);
        if (!task) return;
        context.open("改状态", (close) => <StatusForm task={task} onDone={(text) => { close(); if (text) context.notify(text); }} />);
      },
      "work.pause": async (context) => {
        const task = await current(context);
        if (!task) return;
        const lease = await heldLease(task.id);
        if (!lease || !["active", "waiting_human"].includes(lease.state)) { context.notify("现在没有 Agent 在做这个任务，没有可暂停的。", true); return; }
        const resume = lease.control.desired === "pause";
        await workApi.controlLease(task.id, resume ? "resume" : "pause", "", lease.control.revision);
        await refresh(task.id);
        context.notify(resume ? "已让它继续。" : lease.holder.machine ? "已要求暂停，托管电脑几秒内会把指令交给会话。" : "已要求暂停，Agent 下一次调用 OC 时停下。");
      },
      "work.stop": async (context) => {
        const task = await current(context);
        if (!task) return;
        const lease = await heldLease(task.id);
        if (!lease || !["active", "waiting_human"].includes(lease.state)) { context.notify("现在没有 Agent 在做这个任务，没有可停止的。", true); return; }
        await confirmAndCall({
          confirm: () => ({ title: "停止这次执行？", body: "租约立即结束，任务会被标记为卡住；Agent 在下一次调用 OC 时停下。之后可以把任务移回待办，让 Agent 重新领取。", confirmLabel: "确认停止", danger: true }),
          call: async () => { await workApi.controlLease(task.id, "stop", "", lease.control.revision); await refresh(task.id); },
          done: "已停止。",
        })(context);
      },
      "work.archive": async (context) => {
        const task = await current(context);
        if (!task) return;
        await confirmAndCall({
          confirm: () => ({ title: `归档「${task.title}」？`, body: "归档后它不再出现在看板上。", confirmLabel: "归档" }),
          call: async () => {
            await workApi.mutate({ action: "archive", task_id: task.id });
            await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
            const at = live.current.route;
            onNavigate(workHref({ view: view === "dag" ? "dag" : "board", project: at.params.project || undefined, q: at.params.q || undefined, task: view === "dag" ? at.params.task : undefined }));
          },
          done: "已归档。",
        })(context);
      },
    };
    return registerDirectActions("work", handlers);
  }, [onNavigate, view]);

  // 换到当前版本 exists only while the selected Task reports upgrade_required (R1-4).
  const upgradeRequired = task?.upgrade_required === true;
  useEffect(() => {
    if (!upgradeRequired) return undefined;
    return registerDirectActions("work-upgrade", {
      "work.upgrade-profiles": async (context) => {
        const selected = live.current.task;
        if (!selected) return;
        await confirmAndCall({
          confirm: () => ({ title: `把「${selected.title}」换到成员的当前版本？`, body: "这个任务的成员在规划后有了新版本。换过之后，Agent 按新版本领取和执行。", confirmLabel: "换到当前版本" }),
          call: async () => {
            await workApi.upgradeProfiles(selected.id, selected.revision);
            await invalidateAfterReceipt([queryKeys.work.task(selected.id), queryKeys.work.board(), queryKeys.work.lease(selected.id)]);
          },
          done: "已换到成员的当前版本。",
        })(context);
      },
    });
  }, [upgradeRequired]);

  // 工作's project filter and search: the right end of the operations row.
  const filters = objectId ? undefined : <>
    <ProjectFilter route={route} view={view} projects={projects} onNavigate={onNavigate} />
    {view === "board" ? <input type="search" aria-label="查找任务" placeholder="查找任务" value={route.params.q ?? ""}
      onChange={(event) => onNavigate(workHref({ project: route.params.project || undefined, q: event.target.value || undefined }))} /> : null}
  </>;
  const tabs = <WorkTabs route={route} current={view} task={view === "dag" ? route.params.task : objectId || undefined} onNavigate={onNavigate} />;
  const collection = objectId
    ? view === "dag" ? <DagList route={route} selected={objectId} onNavigate={onNavigate} /> : <BoardList route={route} selected={objectId} onNavigate={onNavigate} />
    : view === "dag" ? <Dag route={route} onNavigate={onNavigate} /> : <Board route={route} onNavigate={onNavigate} />;
  const relation = view === "dag" && dag.data ? {
    downstream: dag.data.links.filter((link) => link.parent === objectId).map((link) => link.child),
    root: objectId === dag.data.root_id,
  } : undefined;
  const opened = !objectId ? null
    : object.isPending ? <Skeleton variant="page" label="正在读取任务" />
    : object.isError && !task ? <div className="oc-work-state" role="alert"><h1>这件任务没有读到</h1><p>{failure(object.error, "请检查任务是否仍然存在。")}</p></div>
    : task ? <TaskObject task={task} mode={view === "dag" ? "dag" : "board"} relation={relation} filter={route.params.project || undefined} onNavigate={onNavigate} /> : null;
  return <ResourcePage module="work" target={target} label="工作" onNavigate={onNavigate} primaryPending={!primarySettled}
    heading={{ title: "工作", summary: route.params.project ? `只看 ${route.params.project === "none" ? "无项目" : route.params.project}` : "" }}
    tabs={tabs} filters={filters}
    scope={task?.title ?? (objectId ? `#${objectId}` : route.params.project ? `项目 ${route.params.project === "none" ? "无项目" : route.params.project}` : "全部任务")}
    collection={collection} object={opened} />;
}

