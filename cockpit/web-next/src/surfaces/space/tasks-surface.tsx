import { useEffect, useMemo, useState } from "react";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectTask, TaskMutationRequest } from "@oc/contract/task";
import { F6BoardTaskObject, F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { invalidateAfterReceipt, queryKeys, spaceApi, spaceQueries } from "@/query";
import { AffairDetail, CreateTask, statusLabel, taskResourceHref, TaskDetail } from "./space-surface";
import { useTaskBoard } from "./task-board";
import { TaskDagCanvas } from "./task-dag";
import { ProjectDirectory } from "./project-directory";

interface TaskSurfaceProps { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; }
function href(view: "board" | "dag", project?: string, task?: string, query?: string,
              selected?: string, taskProject?: string, taskScope?: string): string {
  const params = new URLSearchParams({ v: "map", kind: "tasks", task_view: view });
  if (query) params.set("q", query);
  if (project) params.set("project", project);
  if (task) params.set("task", task);
  if (taskProject) params.set("task_project", taskProject);
  if (taskScope) params.set("task_scope", taskScope);
  if (selected) params.set("sel", selected);
  return `/?${params.toString()}`;
}
function projectTaskHref(project: string, task?: string, query?: string): string {
  const params = new URLSearchParams({ v: "map", kind: "projects", obj: `project:${project}`, ptab: "work" });
  if (task) params.set("task", task);
  if (query) params.set("q", query);
  return `/?${params.toString()}`;
}
function globalBoardScope(project: string): string {
  return project ? `filter:${project}` : "all";
}
function boardReturnHref(project: string, rootTask: string, query: string, scope?: string): string {
  if (scope?.startsWith("project:")) {
    return projectTaskHref(scope.slice("project:".length) || project, rootTask, query);
  }
  const filteredProject = scope?.startsWith("filter:")
    ? scope.slice("filter:".length)
    : scope && scope !== "all" ? scope : "";
  return href("board", filteredProject, rootTask, query, undefined, project);
}
function TaskTabs({ current, project, rootTask = "", query = "", boardScope, onNavigate }: {
  readonly current: "board" | "dag";
  readonly project: string;
  readonly rootTask?: string;
  readonly query?: string;
  readonly boardScope?: string | undefined;
  readonly onNavigate: (href: string) => void;
}) {
  return <PageTabs label="任务工作视角" current={current} onNavigate={onNavigate} items={[
    { id: "board", label: "任务看板", href: boardReturnHref(project, rootTask, query, boardScope) },
    { id: "dag", label: "执行 DAG", href: href("dag", project, rootTask, query, rootTask, undefined, boardScope) },
  ]} />;
}
function BoardView({ route, projects, moreProjects, onMoreProjects, onNavigate }: TaskSurfaceProps & { readonly projects: ProjectCard[]; readonly moreProjects: boolean; readonly onMoreProjects: () => void }) {
  const project = route.params.project ?? ""; const query = route.params.q ?? "";
  const columns = useTaskBoard(project, query);
  const tasks = columns.flatMap((column) => column.query.data?.pages.flatMap((page) => page.tasks) ?? []);
  const selectedProject = route.params.task_project ?? project;
  const loadedSelected = tasks.find((task) => task.project === selectedProject && task.id === route.params.task);
  const selectedQuery = useQuery({ ...spaceQueries.task(selectedProject, route.params.task ?? ""),
    enabled: Boolean(selectedProject && route.params.task && !loadedSelected) });
  const selectedCandidate = loadedSelected ?? selectedQuery.data;
  const selected = selectedCandidate?.dag.role === "root" ? selectedCandidate : undefined;
  const [creating, setCreating] = useState(false); const [createProject, setCreateProject] = useState(project);
  const mutation = useMutation({
    mutationFn: ({ project: slug, request }: { project: string; request: TaskMutationRequest }) => spaceApi.mutateTask(slug, request),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.space.taskBoard()]),
  });
  const projectNames = new Map(projects.map((row) => [row.slug, row.title]));
  const activeProject = createProject || projects[0]?.slug || "";
  if (columns.every((column) => column.query.isPending)) return <section className="oc-m5-state" aria-busy="true"><span>TASK BOARD</span><h1>正在读取任务看板</h1><p>按状态分段读取，不再一次载入全部历史。</p></section>;
  return <F6BoardTaskObject label="任务看板" state={columns.some((column) => column.query.isError) ? "partial" : "normal"} route={{ canonicalHref: href("board", project, undefined, query), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), secondarySelectionActive: Boolean(project), restorationKey: "space-tasks-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Space · Tasks" title="任务看板" meta={<span>{project ? `${projectNames.get(project) ?? project} · ` : "全部项目 · "}一张卡代表一件完整任务</span>} />}
    tertiaryNavigation={<TaskTabs current="board" project={project} query={query} boardScope={globalBoardScope(project)} onNavigate={onNavigate} />}
    secondary={<ProjectDirectory projects={projects} selected={project} label="工作的项目目录" includeAll onSelect={(slug) => onNavigate(href("board", slug, undefined, query))} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-global-task-toolbar"><span className="oc-m5-task-scope">{project ? projectNames.get(project) ?? project : "全部项目"}</span>{moreProjects ? <button className="oc-m5-more-projects" type="button" onClick={onMoreProjects}>加载更多项目</button> : null}<label data-grow="true"><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(href("board", project, undefined, event.target.value))} placeholder="任务目标或项目" /></label><button className="oc-m5-new-task" type="button" onClick={() => setCreating((value) => !value)}>{creating ? "收起新建" : "＋ 新建任务"}</button></div>}
    primary={<div className="oc-m5-board" id="space-tasks-title" tabIndex={-1}>{creating && activeProject ? <section className="oc-m5-global-task-create"><label>归属项目<select value={activeProject} onChange={(event) => setCreateProject(event.target.value)}>{projects.map((row) => <option key={row.slug} value={row.slug}>{row.title}</option>)}</select></label><CreateTask project={activeProject} busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request) => mutation.mutate({ project: activeProject, request }, { onSuccess: () => setCreating(false) })} /></section> : null}
      {columns.map(({ status, query: column }) => { const rows = column.data?.pages.flatMap((page) => page.tasks) ?? []; const total = column.data?.pages[0]?.total ?? rows.length; return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>{column.isPending ? <p aria-live="polite">正在读取本列…</p> : column.isError ? <p role="alert">本列暂不可达。</p> : null}{rows.map((task) => <TaskCard key={`${task.project}:${task.id}`} task={task} projectTitle={projectNames.get(task.project) ?? task.project} selected={selected} scopeProject={project} onNavigate={onNavigate} query={query} />)}{column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}</section>; })}</div>}
    detail={selected ? <AffairDetail task={selected} projectTitle={projectNames.get(selected.project) ?? selected.project} busy={mutation.isPending} onMutate={(request) => mutation.mutate({ project: selected.project, request })} onOpenDag={() => onNavigate(href("dag", selected.project, selected.id, query, selected.id, undefined, globalBoardScope(project)))} onOpenProject={() => onNavigate(projectTaskHref(selected.project, selected.id, query))} onOpenRecords={(specOnly) => onNavigate(taskResourceHref(selected.project, selected.id, selected.id, specOnly ? `${selected.context_ref}/spec.md` : undefined))} /> : <aside className="oc-m5-task-empty"><span>完整任务</span><h2>选择一件任务</h2><p>看板只展示每件事的最终目标；进入执行 DAG 后再查看具体 Task。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Project", value: project || "all visible projects" }, { label: "Card", value: "one Root Task per affair" }, { label: "Paging", value: "independent cursor per status" }]} />} />;
}

function DagView({ route, projects, moreProjects, onMoreProjects, onNavigate }: TaskSurfaceProps & { readonly projects: ProjectCard[]; readonly moreProjects: boolean; readonly onMoreProjects: () => void }) {
  const project = route.params.project ?? ""; const task = route.params.task ?? ""; const query = route.params.q ?? ""; const boardScope = route.params.task_scope; const [draft, setDraft] = useState(task);
  useEffect(() => { setDraft(task); }, [task]);
  const dag = useQuery({ queryKey: queryKeys.space.taskDag(project, task), queryFn: ({ signal }) => spaceApi.taskDag(project, task, signal), enabled: Boolean(project && /^\d+$/.test(task)), staleTime: 15_000 });
  const selectedId = route.params.sel ?? dag.data?.selected_id ?? task;
  const selected = dag.data?.cards.find((card) => card.id === selectedId);
  const upstream = dag.data?.links.filter((link) => link.child === selectedId).map((link) => link.parent) ?? [];
  const downstream = dag.data?.links.filter((link) => link.parent === selectedId).map((link) => link.child) ?? [];
  const projectTitle = projects.find((row) => row.slug === project)?.title ?? project;
  const rootTask = dag.data?.root_id ?? task;
  const returnHref = boardReturnHref(project, rootTask, query, boardScope);
  const mutation = useMutation({
    mutationFn: (request: TaskMutationRequest) => spaceApi.mutateTask(project, request),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.space.taskBoard(), queryKeys.space.taskDag(project, task)]),
  });
  return <F7GraphObjectDetail label="执行 DAG" state={dag.isError ? "partial" : "normal"} route={{ canonicalHref: href("dag", project, task, query, route.params.sel, undefined, boardScope), detailParam: "sel", detailPresentation: "split", detailPersistent: true, selectionActive: Boolean(selected), secondarySelectionActive: Boolean(project && task), restorationKey: "task-dag-title", parent: { href: returnHref, label: "返回任务看板", restorationKey: `task:${rootTask}` } }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Task execution" title="执行 DAG" meta={<span>{dag.data ? `${projectTitle} · 任务 #${dag.data.root_id} · ${dag.data.cards.length} 个执行节点` : "打开一件任务，查看它的执行拆解与协作关系"}</span>} />}
    tertiaryNavigation={<TaskTabs current="dag" project={project} rootTask={rootTask} query={query} boardScope={boardScope} onNavigate={onNavigate} />}
    secondary={<ProjectDirectory projects={projects} selected={project} label="工作的项目目录" onSelect={(slug) => onNavigate(href("dag", slug, undefined, query, undefined, undefined, globalBoardScope(slug)))} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-dag-toolbar"><span className="oc-m5-task-scope">{projectTitle || "从左侧选择项目"}</span>{moreProjects ? <button className="oc-m5-more-projects" type="button" onClick={onMoreProjects}>加载更多项目</button> : null}<form onSubmit={(event) => { event.preventDefault(); if (project && /^\d+$/.test(draft)) onNavigate(href("dag", project, draft, query, undefined, undefined, boardScope)); }}><label><span>任务编号</span><input inputMode="numeric" pattern="[0-9]+" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="例如 305" /></label><button disabled={!project || !/^\d+$/.test(draft)}>打开执行 DAG</button></form></div>}
    primary={<section className="oc-m5-dag-workspace" id="task-dag-title" tabIndex={-1}>{!project ? <div className="oc-m5-dag-empty"><strong>先选择项目</strong><p>DAG 是某个项目中一件完整工作的上下游关系。</p></div> : !task ? <div className="oc-m5-dag-empty"><strong>再指定一个 Task</strong><p>从任务看板进入会自动带入；也可以输入根 Task 或任一普通 Task 编号。</p></div> : dag.isPending ? <div className="oc-m5-dag-empty"><strong>正在读取完整 DAG…</strong></div> : dag.isError ? <div className="oc-m5-dag-empty" role="alert"><strong>这件事的 DAG 未能完整读取</strong><p>{dag.error instanceof Error ? dag.error.message : "请核实 Task 编号。"}</p></div> : <TaskDagCanvas graph={dag.data} selectedId={selectedId} onSelect={(id) => onNavigate(href("dag", project, task, query, id, undefined, boardScope))} />}</section>}
    detail={selected && dag.data ? <TaskDetail task={selected} project={project} busy={mutation.isPending} onMutate={(request) => mutation.mutate(request)} onNavigate={onNavigate} relation={{ upstream, downstream, root: selected.id === dag.data.root_id }} /> : <aside className="oc-m5-task-empty"><span>执行 TASK</span><h2>选择一个执行节点</h2><p>这里查看依赖、协作材料、Session 和自动执行现场。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Project", value: project || "choose a project" }, { label: "Contract", value: "one Root Task dependency closure" }, { label: "Limit", value: "100, explicit overflow" }]} />} />;
}

export function SpaceTasksSurface({ route, onNavigate }: TaskSurfaceProps) {
  const page = useInfiniteQuery(spaceQueries.index());
  const projects = useMemo(() => page.data?.pages.flatMap((value) => value.projects) ?? [], [page.data]);
  if (page.isPending) return <section className="oc-m5-state" aria-busy="true"><span>PROJECT INDEX</span><h1>正在读取可见项目</h1></section>;
  if (page.isError) return <section className="oc-m5-state" role="alert"><span>PROJECT INDEX</span><h1>项目索引暂不可达</h1><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const paging = { moreProjects: Boolean(page.hasNextPage), onMoreProjects: () => void page.fetchNextPage() };
  return route.params.task_view === "dag" ? <DagView route={route} projects={projects} onNavigate={onNavigate} {...paging} /> : <BoardView route={route} projects={projects} onNavigate={onNavigate} {...paging} />;
}

function TaskCard({ task, projectTitle, selected, scopeProject, query, onNavigate }: { readonly task: ProjectTask; readonly projectTitle: string; readonly selected: ProjectTask | undefined; readonly scopeProject: string; readonly query: string; readonly onNavigate: (href: string) => void }) {
  return <button type="button" data-dag-role={task.dag.role} aria-current={selected?.project === task.project && selected.id === task.id || undefined} onClick={() => onNavigate(href("board", scopeProject, task.id, query, undefined, task.project))}><span>{projectTitle}</span><strong>{task.title}</strong><small>任务 #{task.id} · {task.dag.size ?? 1} 个执行 Task</small>{task.assignee ? <small>{task.assignee}</small> : null}</button>;
}
