import { useEffect, useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectTask, TaskMutationRequest, TaskStatus } from "@oc/contract/task";
import { F6BoardTaskObject, F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { invalidateAfterReceipt, queryKeys, spaceApi, spaceQueries } from "@/query";
import { CreateTask, statusLabel, TaskDetail } from "./space-surface";
import { TaskDagCanvas } from "./task-dag";

interface TaskSurfaceProps { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; }
type BoardStatus = Exclude<TaskStatus, "archived">;

function href(view: "board" | "dag", project?: string, task?: string, query?: string, selected?: string): string {
  const params = new URLSearchParams({ v: "map", kind: "tasks", task_view: view });
  if (query) params.set("q", query);
  if (project) params.set("project", project);
  if (task) params.set("task", task);
  if (selected) params.set("sel", selected);
  return `/?${params.toString()}`;
}
function projectTaskHref(project: string, task: string): string {
  return `/?${new URLSearchParams({ v: "map", kind: "projects", obj: `project:${project}`, ptab: "work", task }).toString()}`;
}
function TaskTabs({ current, project, onNavigate }: {
  readonly current: "board" | "dag";
  readonly project: string;
  readonly onNavigate: (href: string) => void;
}) {
  return <PageTabs label="任务工作视角" current={current} onNavigate={onNavigate} items={[
    { id: "board", label: "任务看板", href: href("board", project) },
    { id: "dag", label: "任务 DAG", href: href("dag", project) },
  ]} />;
}
function useColumn(status: BoardStatus, project: string, query: string) {
  return useInfiniteQuery({
    queryKey: queryKeys.space.taskColumn(status, project, query), initialPageParam: "",
    queryFn: ({ pageParam, signal }) => spaceApi.taskColumn(status, project, query, pageParam, signal),
    getNextPageParam: (last) => last.next_cursor ?? undefined, staleTime: 10_000,
  });
}

function BoardView({ route, projects, moreProjects, onMoreProjects, onNavigate }: TaskSurfaceProps & { readonly projects: ProjectCard[]; readonly moreProjects: boolean; readonly onMoreProjects: () => void }) {
  const project = route.params.project ?? ""; const query = route.params.q ?? "";
  const todo = useColumn("todo", project, query); const ready = useColumn("ready", project, query);
  const running = useColumn("running", project, query); const blocked = useColumn("blocked", project, query);
  const done = useColumn("done", project, query);
  const columns = [{ status: "todo", query: todo }, { status: "ready", query: ready },
    { status: "running", query: running }, { status: "blocked", query: blocked },
    { status: "done", query: done }] as const;
  const tasks = columns.flatMap((column) => column.query.data?.pages.flatMap((page) => page.tasks) ?? []);
  const selected = tasks.find((task) => task.project === project && task.id === route.params.task);
  const [creating, setCreating] = useState(false); const [createProject, setCreateProject] = useState(project);
  const mutation = useMutation({
    mutationFn: ({ project: slug, request }: { project: string; request: TaskMutationRequest }) => spaceApi.mutateTask(slug, request),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.space.taskBoard()]),
  });
  const projectNames = new Map(projects.map((row) => [row.slug, row.title]));
  const activeProject = createProject || projects[0]?.slug || "";
  if (columns.every((column) => column.query.isPending)) return <section className="oc-m5-state" aria-busy="true"><span>TASK BOARD</span><h1>正在读取任务看板</h1><p>按状态分段读取，不再一次载入全部历史。</p></section>;
  return <F6BoardTaskObject label="任务看板" state={columns.some((column) => column.query.isError) ? "partial" : "normal"} route={{ canonicalHref: href("board", project, undefined, query), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "space-tasks-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Space · Tasks" title="任务看板" meta={<span>{project ? `${projectNames.get(project) ?? project} · ` : "全部项目 · "}每列独立加载</span>} />}
    tertiaryNavigation={<TaskTabs current="board" project={project} onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-global-task-toolbar"><label><span>项目范围</span><select value={project} onChange={(event) => onNavigate(href("board", event.target.value, undefined, query))}><option value="">全部项目</option>{projects.map((row) => <option key={row.slug} value={row.slug}>{row.title}</option>)}</select></label>{moreProjects ? <button className="oc-m5-more-projects" type="button" onClick={onMoreProjects}>加载更多项目</button> : null}<label data-grow="true"><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(href("board", project, undefined, event.target.value))} placeholder="标题、项目或负责人" /></label><button className="oc-m5-new-task" type="button" onClick={() => setCreating((value) => !value)}>{creating ? "收起新建" : "＋ 新建 Task"}</button></div>}
    primary={<div className="oc-m5-board" id="space-tasks-title" tabIndex={-1}>{creating && activeProject ? <section className="oc-m5-global-task-create"><label>归属项目<select value={activeProject} onChange={(event) => setCreateProject(event.target.value)}>{projects.map((row) => <option key={row.slug} value={row.slug}>{row.title}</option>)}</select></label><CreateTask project={activeProject} busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request) => mutation.mutate({ project: activeProject, request }, { onSuccess: () => setCreating(false) })} /></section> : null}
      {columns.map(({ status, query: column }) => { const rows = column.data?.pages.flatMap((page) => page.tasks) ?? []; const total = column.data?.pages[0]?.total ?? rows.length; return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{rows.length}{total > rows.length ? ` / ${total}` : ""}</span></header>{column.isError ? <p role="alert">本列暂不可达。</p> : null}{rows.map((task) => <TaskCard key={`${task.project}:${task.id}`} task={task} projectTitle={projectNames.get(task.project) ?? task.project} selected={selected} onNavigate={onNavigate} query={query} />)}{column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}</section>; })}</div>}
    detail={selected ? <aside className="oc-m5-task-detail-shell"><button type="button" className="oc-m5-open-dag" onClick={() => onNavigate(href("dag", selected.project, selected.id))}>查看这件事的完整 DAG →</button><TaskDetail task={selected} project={selected.project} busy={mutation.isPending} onMutate={(request) => mutation.mutate({ project: selected.project, request })} onNavigate={onNavigate} onOpenProject={() => onNavigate(projectTaskHref(selected.project, selected.id))} /></aside> : <aside className="oc-m5-task-empty"><span>TASK OBJECT</span><h2>选择一个任务</h2><p>卡片显示所属项目；只继续加载需要查看的列。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Scope", value: project || "all visible projects" }, { label: "Paging", value: "independent cursor per status" }, { label: "DAG", value: "loaded on demand" }]} />} />;
}

function DagView({ route, projects, moreProjects, onMoreProjects, onNavigate }: TaskSurfaceProps & { readonly projects: ProjectCard[]; readonly moreProjects: boolean; readonly onMoreProjects: () => void }) {
  const project = route.params.project ?? ""; const task = route.params.task ?? ""; const [draft, setDraft] = useState(task);
  useEffect(() => { setDraft(task); }, [task]);
  const dag = useQuery({ queryKey: queryKeys.space.taskDag(project, task), queryFn: ({ signal }) => spaceApi.taskDag(project, task, signal), enabled: Boolean(project && /^\d+$/.test(task)), staleTime: 15_000 });
  const selectedId = route.params.sel ?? dag.data?.selected_id ?? task;
  const selected = dag.data?.cards.find((card) => card.id === selectedId);
  const upstream = dag.data?.links.filter((link) => link.child === selectedId).map((link) => link.parent) ?? [];
  const downstream = dag.data?.links.filter((link) => link.parent === selectedId).map((link) => link.child) ?? [];
  const projectTitle = projects.find((row) => row.slug === project)?.title ?? project;
  return <F7GraphObjectDetail label="任务 DAG" state={dag.isError ? "partial" : "normal"} route={{ canonicalHref: href("dag", project, task, undefined, route.params.sel), detailParam: "sel", detailPresentation: "split", detailPersistent: true, selectionActive: Boolean(selected), restorationKey: "task-dag-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Space · Tasks" title="任务 DAG" meta={<span>{dag.data ? `${projectTitle} · 母 Task #${dag.data.root_id} · ${dag.data.cards.length} 个节点` : "选择一个项目和 Task，查看这一件事的协作关系"}</span>} />}
    tertiaryNavigation={<TaskTabs current="dag" project={project} onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-dag-toolbar"><label><span>项目范围</span><select value={project} onChange={(event) => onNavigate(href("dag", event.target.value))}><option value="">选择项目</option>{projects.map((row) => <option key={row.slug} value={row.slug}>{row.title}</option>)}</select></label>{moreProjects ? <button className="oc-m5-more-projects" type="button" onClick={onMoreProjects}>加载更多项目</button> : null}<form onSubmit={(event) => { event.preventDefault(); if (project && /^\d+$/.test(draft)) onNavigate(href("dag", project, draft)); }}><label><span>母 Task 或子 Task 编号</span><input inputMode="numeric" pattern="[0-9]+" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="例如 305" /></label><button disabled={!project || !/^\d+$/.test(draft)}>打开 DAG</button></form></div>}
    primary={<section className="oc-m5-dag-workspace" id="task-dag-title" tabIndex={-1}>{!project ? <div className="oc-m5-dag-empty"><strong>先选择项目</strong><p>DAG 是某个项目中一件完整工作的上下游关系。</p></div> : !task ? <div className="oc-m5-dag-empty"><strong>再指定一个 Task</strong><p>从任务看板进入会自动带入；也可以输入母 Task 或任一子 Task 编号。</p></div> : dag.isPending ? <div className="oc-m5-dag-empty"><strong>正在读取完整 DAG…</strong></div> : dag.isError ? <div className="oc-m5-dag-empty" role="alert"><strong>这件事的 DAG 未能完整读取</strong><p>{dag.error instanceof Error ? dag.error.message : "请核实 Task 编号。"}</p></div> : <TaskDagCanvas graph={dag.data} selectedId={selectedId} onSelect={(id) => onNavigate(href("dag", project, task, undefined, id))} />}</section>}
    detail={selected && dag.data ? <aside className="oc-m5-dag-detail"><span>{selected.id === dag.data.root_id ? "MOTHER TASK" : "SUB TASK"}</span><h2>{selected.title}</h2><p>{selected.description || "这个 Task 暂无补充说明。"}</p><dl><div><dt>编号</dt><dd>Task #{selected.id}</dd></div><div><dt>状态</dt><dd>{statusLabel[selected.status]}</dd></div><div><dt>直接上游</dt><dd>{upstream.length ? upstream.map((id) => `#${id}`).join("、") : "无"}</dd></div><div><dt>直接下游</dt><dd>{downstream.length ? downstream.map((id) => `#${id}`).join("、") : "无"}</dd></div>{selected.assignee ? <div><dt>负责人</dt><dd>{selected.assignee}</dd></div> : null}</dl><button type="button" onClick={() => onNavigate(projectTaskHref(project, selected.id))}>打开 Task 详情</button></aside> : <aside className="oc-m5-task-empty"><span>DAG OBJECT</span><h2>选择一个节点</h2><p>画布只表达依赖关系；具体 Task 信息在这里查看。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Scope", value: project || "choose a project" }, { label: "Contract", value: "one complete mother-Task DAG" }, { label: "Limit", value: "100, explicit overflow" }]} />} />;
}

export function SpaceTasksSurface({ route, onNavigate }: TaskSurfaceProps) {
  const page = useInfiniteQuery(spaceQueries.index("projects"));
  const projects = useMemo(() => page.data?.pages.flatMap((value) => value.projects) ?? [], [page.data]);
  if (page.isPending) return <section className="oc-m5-state" aria-busy="true"><span>PROJECT INDEX</span><h1>正在读取可见项目</h1></section>;
  if (page.isError) return <section className="oc-m5-state" role="alert"><span>PROJECT INDEX</span><h1>项目索引暂不可达</h1><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const paging = { moreProjects: Boolean(page.hasNextPage), onMoreProjects: () => void page.fetchNextPage() };
  return route.params.task_view === "dag" ? <DagView route={route} projects={projects} onNavigate={onNavigate} {...paging} /> : <BoardView route={route} projects={projects} onNavigate={onNavigate} {...paging} />;
}

function TaskCard({ task, projectTitle, selected, query, onNavigate }: { readonly task: ProjectTask; readonly projectTitle: string; readonly selected: ProjectTask | undefined; readonly query: string; readonly onNavigate: (href: string) => void }) {
  return <button type="button" aria-current={selected?.project === task.project && selected.id === task.id || undefined} onClick={() => onNavigate(href("board", task.project, task.id, query))}><span>{projectTitle}</span><strong>{task.title}</strong><small>Task #{task.id} · {task.execution.mode === "automatic" ? "自动执行" : "人工推进"}</small>{task.assignee ? <small>{task.assignee}</small> : null}</button>;
}
