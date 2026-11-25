import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQueries, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import { TASK_STATUS_LABEL, type ProjectTask, type TaskContextDocument, type TaskMutationRequest, type TaskStatus } from "@oc/contract/task";
import { AccessibleTree, ComboBox, Skeleton, VirtualList, type AccessibleTreeRow } from "@/ui/primitives";
import { ViewNavigation } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";
import {
  buildWorkTree, instantLabel, invalidateAfterReceipt, queryKeys, spaceQueries, taskFacts, taskProjectLabel, useAfterPrimary, useReadsSettled, useSeen,
  workApi, workQueries,
} from "@/query";
import type { ActionTarget, WorkTreeRow } from "@/query";
import { confirmAndCall, registerDirectActions, ResourceEmpty, ResourcePage, scrollerOf, useCollectionMemory, useReportView } from "../resource";
import type { DirectActionContext, DirectActionHandler, ExplorerSpec } from "../resource";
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

/** Why a card stands where it does, from what the board knows about it (status and size). */
function cardTrace(task: ProjectTask): { readonly heat: "hot" | "warm" | "cold"; readonly reason: string } {
  const size = task.dag.size && task.dag.size > 1 ? ` · ${task.dag.size} 个任务` : "";
  if (task.status === "blocked") return { heat: "hot", reason: `卡住了${size}` };
  if (task.status === "running") return { heat: "warm", reason: `${task.execution.unattended ? "托管中" : "正在执行"}${size}` };
  if (task.status === "ready") return { heat: "warm", reason: `可以开始${size}` };
  if (task.status === "todo") return { heat: "cold", reason: `${task.dependencies.length ? "等前置完成" : "待办"}${size}` };
  return { heat: "cold", reason: `已完成${size}` };
}

function TaskCard({ task, filtered, onOpen }: {
  readonly task: ProjectTask; readonly filtered: boolean; readonly onOpen: () => void;
}) {
  const trace = cardTrace(task);
  return <button type="button" className="oc-work-card" data-task-row={task.id} data-card-id={task.id} data-dag-role={task.dag.role}
    data-restoration-key={`task:${task.id}`} onClick={onOpen}>
    <strong>{task.title}</strong>
    <small>{filtered ? `#${task.id}` : `${taskProjectLabel(task.project)} · #${task.id}`}</small>
    <span className="oc-card__trace" data-heat={trace.heat}><span className="oc-card__trace-line" aria-hidden /><span>{trace.reason}</span></span>
  </button>;
}

/** 看板: the first screen of 工作. Each column loads on its own; coming back restores pages and scroll (spec 6.2). */
function Board({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const project = route.params.project ?? "";
  const query = route.params.q ?? "";
  const columns = useTaskBoard(project, query);
  const memory = useCollectionMemory(`work:board:${project}:${query}`);
  const [remembered] = useState(() => memory.read());
  const initial = useRef(remembered);
  const root = useRef<HTMLDivElement>(null);
  const restored = useRef(false);
  // Batches first: fetch the pages each column had, then scroll, then focus.
  useEffect(() => {
    const wanted = initial.current?.pages ?? {};
    for (const { status, query: column } of columns) {
      const loaded = column.data?.pages.length ?? 0;
      if (loaded && loaded < (wanted[status] ?? 0) && column.hasNextPage && !column.isFetchingNextPage) void column.fetchNextPage();
    }
  });
  const settled = columns.every(({ status, query: column }) => column.isError || (column.data && (column.data.pages.length >= (initial.current?.pages?.[status] ?? 0) || !column.hasNextPage)));
  useLayoutEffect(() => {
    if (restored.current || !settled) return;
    restored.current = true;
    const remembered = initial.current;
    if (!remembered) return;
    const scroller = scrollerOf(root.current);
    if (scroller && remembered.scrollTop !== undefined) scroller.scrollTop = remembered.scrollTop;
    if (root.current && remembered.scrollLeft !== undefined) root.current.scrollLeft = remembered.scrollLeft;
    if (remembered.focus) root.current?.querySelector<HTMLElement>(`[data-card-id="${CSS.escape(remembered.focus)}"]`)?.focus({ preventScroll: true });
    memory.write({ focus: "" });
  });
  const remember = (id: string) => memory.write({
    focus: id, scrollTop: scrollerOf(root.current)?.scrollTop ?? 0, scrollLeft: root.current?.scrollLeft ?? 0,
    pages: Object.fromEntries(columns.map(({ status, query: column }) => [status, column.data?.pages.length ?? 1])),
  });
  const empty = columns.every((column) => column.query.data && !column.query.data.pages[0]?.tasks.length) && !query;
  if (empty) return <div className="oc-collection"><ResourceEmpty title="还没有任务" /></div>;
  return <div ref={root} className="oc-m5-board" id="tasks-title" tabIndex={-1}>
    {columns.map(({ status, query: column }) => {
      const rows = column.data?.pages.flatMap((value) => value.tasks) ?? [], total = column.data?.pages[0]?.total ?? rows.length;
      const card = (task: ProjectTask) => <TaskCard key={task.id} task={task} filtered={Boolean(project)}
        onOpen={() => { remember(task.id); onNavigate(workHref({ project: project || undefined, q: query || undefined, task: task.id })); }} />;
      return <section key={status} data-column={status} aria-label={statusLabel[status]}>
        <header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>
        {column.isPending ? <Skeleton rows={3} label="正在读取本列…" /> : column.isError ? <p role="alert">本列暂时读不到。</p> : null}
        {rows.length > 100 ? <VirtualList items={rows} itemKey={(task) => task.id} label="任务" estimateSize={100} restorationKey={`work:${status}`}>{card}</VirtualList> : rows.map(card)}
        {column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage}
          onClick={() => { void column.fetchNextPage().then(() => memory.write({ pages: { [status]: (column.data?.pages.length ?? 1) + 1 } })); }}>
          {column.isFetchingNextPage ? "正在加载…" : `加载本列更多${total > rows.length ? ` · 尚有 ${total - rows.length} 项` : ""}`}</button> : null}
      </section>;
    })}
  </div>;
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

const TREE_ICON: Readonly<Record<WorkTreeRow["kind"], "folder" | "target" | "circle-dot" | "dot">> = { project: "folder", root: "target", task: "circle-dot", loose: "circle-dot" };

/**
 * The explorer of an opened Task (spec 7.4): 项目 → 一件完整工作 → what must be
 * done first. A family is read in full when its root is opened (always for the
 * opened Task's own); the board's loaded cards fill the rest.
 */
function WorkTree({ route, view, selected, task, projects, query, onNavigate }: {
  readonly route: RouteSnapshot; readonly view: WorkView; readonly selected: string; readonly task: ProjectTask | undefined;
  readonly projects: readonly ProjectCard[]; readonly query: string; readonly onNavigate: (href: string) => void;
}) {
  const project = route.params.project ?? "";
  const q = route.params.q ?? "";
  const columns = useTaskBoard(project, q);
  const [toggled, setToggled] = useState<ReadonlyMap<string, boolean>>(() => new Map());
  const loaded = columns.flatMap(({ query: column }) => column.data?.pages.flatMap((value) => value.tasks) ?? []);
  const tasks = task && !loaded.some((item) => item.id === task.id) ? [...loaded, task] : loaded;
  const roots = [...new Set([...(task?.dag.root_ids.length ? task.dag.root_ids : task ? [task.dag.root_id ?? task.id] : []),
    ...[...toggled].filter(([id, open]) => open && id.startsWith("root:")).map(([id]) => id.slice("root:".length))])];
  const dags = useQueries({ queries: roots.map((root) => ({ ...workQueries.dag(root), enabled: /^\d+$/.test(root) })) });
  const families = new Map(roots.flatMap((root, index) => dags[index]?.data ? [[root, dags[index]!.data!] as const] : []));
  const titles = useMemo(() => new Map(projects.map((item) => [item.slug, item.title] as const)), [projects]);
  const built = buildWorkTree({ tasks, families, selected, toggled, projectTitles: titles });
  const needle = query.trim().toLocaleLowerCase();
  const matching = needle ? built.filter((row) => row.kind === "project" || row.label.toLocaleLowerCase().includes(needle) || row.taskId.includes(needle)) : built;
  const rows: AccessibleTreeRow[] = matching.map((row) => ({
    id: row.id, depth: row.depth, label: row.label, expandable: row.expandable, expanded: row.expanded,
    selected: Boolean(row.taskId) && row.taskId === selected, current: row.taskId && row.taskId === selected ? "page" : undefined,
    icon: <ActionIcon name={TREE_ICON[row.kind]} size={15} />,
    ...(row.kind !== "project" ? { title: `#${row.taskId} · ${statusLabel[row.status ?? "todo"]}${row.alsoBefore.length
      ? ` · 也是 ${row.alsoBefore.map((item) => `#${item.id} ${item.title}`).join("、")} 的前置` : ""}` } : {}),
    metadata: row.alsoBefore.length ? <span className="oc-tree-meta" data-tone="also">⤴ 也在 #{row.alsoBefore[0]!.id}{row.alsoBefore.length > 1 ? ` 等 ${row.alsoBefore.length} 处` : ""}</span>
      : row.shared ? <span className="oc-tree-meta">共用</span>
      : row.kind !== "project" ? <span className="oc-tree-meta" data-status={row.status}>{statusLabel[row.status ?? "todo"]}</span> : undefined,
    className: `oc-work-tree__${row.kind}`, restorationKey: row.id, dataAttributes: { "data-task-row": row.taskId, "data-explorer-row": row.id },
  }));
  const open = (id: string) => {
    const row = built.find((item) => item.id === id);
    if (!row?.taskId) { if (row) setToggled((current) => new Map(current).set(row.id, !row.expanded)); return; }
    onNavigate(view === "dag"
      ? workHref({ view: "dag", project: project || undefined, q: q || undefined, task: route.params.task, sel: row.taskId })
      : workHref({ project: project || undefined, q: q || undefined, task: row.taskId }));
  };
  if (!rows.length) return <p className="oc-explorer__note">{needle ? "没有匹配的任务。" : "正在读取任务…"}</p>;
  return <AccessibleTree rows={rows} label="工作" onSelect={open} onToggle={(id, expanded) => setToggled((current) => new Map(current).set(id, expanded))} />;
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

/** A Task's state as the shared dot: moving is green, stuck is amber, the rest grey. */
const STATUS_TONE: Readonly<Record<string, string>> = { running: "ok", done: "ok", blocked: "attention" };

function TaskMaterials({ taskId }: { readonly taskId: string }) {
  const query = useQuery(workQueries.context(taskId));
  return <section className="oc-object__section oc-work-section" aria-labelledby="task-materials-title">
    <h2 id="task-materials-title">内容 <small>协作材料，随执行自动流转</small></h2>
    {query.isPending ? <p className="oc-resource-muted">正在读取协作材料…</p>
      : query.isError && !query.data ? <p role="alert">{failure(query.error, "协作材料暂时读不到。")}</p>
      : <div className="oc-object-list oc-m5-task-context">{query.data.documents.map((document) => {
        const labels = contextLabels[document.name];
        return <details key={document.name} open={document.name === "acceptance.md" && document.present}>
          <summary className="oc-object-row"><span className="oc-object-row__main"><strong>{labels.title}</strong><small>{labels.description}</small></span>
            <span className="oc-status oc-object-row__end" data-tone={document.present ? "ok" : "idle"}>{document.present ? "已有内容" : "等待产生"}</span></summary>
          <div className="oc-object-row__body">
            {document.present ? <pre>{document.content}</pre> : <p>这份材料会在相关执行阶段自动产生。</p>}
            {document.truncated ? <p>内容太长，只显示了前一部分。</p> : null}
          </div>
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
  return <article className="oc-object oc-work-object" aria-labelledby="task-object-title">
    <header className="oc-object__head">
      <div className="oc-object__title">
        <h1 id="task-object-title" tabIndex={-1} data-restoration-key="surface-title">{task.title}</h1>
        <span className="oc-status" data-tone={open?.state === "waiting_human" ? "attention" : STATUS_TONE[task.status] ?? "idle"}>
          {open?.state === "waiting_human" ? "等你回答" : statusLabel[task.status]}</span>
        <small>#{task.id}{relation?.root || task.dag.role === "root" ? " · 整件事" : ""}</small>
      </div>
      <dl className="oc-object__facts oc-work-facts">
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
    <section className="oc-object__section oc-work-section" aria-labelledby="task-description-title">
      <h2 id="task-description-title">说明</h2>
      <p>{task.description || "这件任务还没有补充说明。"}</p>
      {task.execution.mode === "automatic" && task.status !== "done" ? <small className="oc-resource-muted">自动任务会在产出执行发现并明确全部验收通过后完成。</small> : null}
    </section>
    <TaskMaterials taskId={task.id} />
    <section className="oc-object__section oc-work-section" aria-labelledby="task-progress-title">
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
  const viewKind: WorkView = surfaceId === "work.dag" ? "dag" : "board";
  const objectId = viewKind === "board" ? route.params.task ?? "" : route.params.sel ?? "";
  const object = useQuery({ ...workQueries.task(objectId), enabled: Boolean(objectId) });
  // The Project list only fills the filter: on a first open the board (or the open
  // Task) is read first, and the list follows once that has answered.
  const boardSettled = useReadsSettled(queryKeys.work.board());
  const primarySettled = objectId ? !object.isPending : viewKind === "board" ? boardSettled : true;
  const projects = useProjectOptions(useAfterPrimary(primarySettled));
  const dag = useQuery({ ...workQueries.dag(route.params.task ?? ""), enabled: viewKind === "dag" && Boolean(objectId) && /^\d+$/.test(route.params.task ?? "") });
  const task = object.data;
  const target: ActionTarget | undefined = objectId ? { kind: "task", id: objectId, title: task?.title ?? `#${objectId}` } : undefined;
  useReportView(task ? `work://task/${task.id}` : null);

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
          confirm: () => ({ title: `归档「${task.title}」？`, body: "归档后它不再出现在看板上，也不再派给 Agent；它的记录还在，可以从依赖图的历史链接重新打开查看。", confirmLabel: "归档", danger: true }),
          call: async () => {
            await workApi.mutate({ action: "archive", task_id: task.id });
            await invalidateAfterReceipt([queryKeys.work.all, queryKeys.space.all]);
            const at = live.current.route;
            onNavigate(workHref({ view: viewKind === "dag" ? "dag" : "board", project: at.params.project || undefined, q: at.params.q || undefined, task: viewKind === "dag" ? at.params.task : undefined }));
          },
          done: "已归档。",
        })(context);
      },
    };
    return registerDirectActions("work", handlers);
  }, [onNavigate, viewKind]);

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

  // The loaded Task's own id: the address may name it differently (a redirected or renumbered link).
  const leaseId = task?.id ?? objectId;
  const lease = useQuery({ ...workQueries.lease(leaseId), enabled: Boolean(leaseId) });
  const [treeQuery, setTreeQuery] = useState("");
  // 工作's view area: the project filter and the board's search. They change what is shown, never what an action acts on (spec 9.6).
  const view = objectId ? undefined : <>
    <ProjectFilter route={route} view={viewKind} projects={projects} onNavigate={onNavigate} />
    {viewKind === "board" ? <input type="search" aria-label="查找任务" placeholder="查找任务" value={route.params.q ?? ""}
      onChange={(event) => onNavigate(workHref({ project: route.params.project || undefined, q: event.target.value || undefined }))} /> : null}
  </>;
  const tabs = <WorkTabs route={route} current={viewKind} task={viewKind === "dag" ? route.params.task : objectId || undefined} onNavigate={onNavigate} />;
  const collection = viewKind === "dag" ? <Dag route={route} onNavigate={onNavigate} /> : <Board route={route} onNavigate={onNavigate} />;
  const backHref = viewKind === "dag"
    ? workHref({ view: "dag", project: route.params.project || undefined, q: route.params.q || undefined, task: route.params.task })
    : workHref({ project: route.params.project || undefined, q: route.params.q || undefined });
  const explorer: ExplorerSpec | undefined = objectId ? {
    back: { label: viewKind === "dag" ? "返回依赖图" : "返回看板", href: backHref }, label: "工作",
    search: { value: treeQuery, onChange: setTreeQuery, placeholder: "查找任务…", label: "在工作树里查找任务" },
    tree: <WorkTree route={route} view={viewKind} selected={task?.id ?? objectId} task={task} projects={projects} query={treeQuery} onNavigate={onNavigate} />,
  } : undefined;
  const relation = viewKind === "dag" && dag.data ? {
    downstream: dag.data.links.filter((link) => link.parent === objectId).map((link) => link.child),
    root: objectId === dag.data.root_id,
  } : undefined;
  const opened = !objectId ? null
    : object.isPending ? <Skeleton variant="page" label="正在读取任务" />
    : object.isError && !task ? <div className="oc-work-state" role="alert"><h1>这件任务没有读到</h1><p>{failure(object.error, "请检查任务是否仍然存在。")}</p></div>
    : task ? <TaskObject task={task} mode={viewKind === "dag" ? "dag" : "board"} relation={relation} filter={route.params.project || undefined} onNavigate={onNavigate} /> : null;
  const filtered = route.params.project ? `看板只显示「${route.params.project === "none" ? "无项目" : projects.find((item) => item.slug === route.params.project)?.title ?? route.params.project}」` : "";
  return <ResourcePage module="work" target={target} label="工作" onNavigate={onNavigate} primaryPending={!primarySettled}
    facts={task ? taskFacts(task, lease.data?.lease ?? null) : undefined}
    heading={{ title: "工作", summary: filtered }}
    tabs={tabs} view={view}
    scope={task?.title ?? (objectId ? `#${objectId}` : "全部工作")}
    scopeMeta={task ? `#${task.id} · ${lease.data?.lease?.state === "waiting_human" ? "等你回答" : statusLabel[task.status]}` : filtered || undefined}
    collection={collection} explorer={explorer} object={opened} />;
}
