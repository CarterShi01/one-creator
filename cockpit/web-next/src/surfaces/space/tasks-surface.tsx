import { useMemo, useState } from "react";
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectTask, TaskMutationRequest } from "@oc/contract/task";
import { F6BoardTaskObject } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { invalidateAfterReceipt, queryKeys, spaceApi, spaceQueries } from "@/query";
import { CreateTask, statusLabel, TaskDetail } from "./space-surface";

interface TaskSurfaceProps {
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
}

function href(project?: string, task?: string, query?: string): string {
  const params = new URLSearchParams({ v: "map", kind: "tasks" });
  if (query) params.set("q", query);
  if (project) params.set("project", project);
  if (task) params.set("task", task);
  return `/?${params.toString()}`;
}

function projectTaskHref(project: string, task: string): string {
  return `/?${new URLSearchParams({ v: "map", kind: "projects", obj: `project:${project}`, ptab: "work", task }).toString()}`;
}

function allProjects(groups: readonly { readonly projects: readonly ProjectCard[] }[]): ProjectCard[] {
  return groups.flatMap((group) => group.projects);
}

function Loading() {
  return <section className="oc-m5-state" aria-busy="true"><span>COMPOSING</span><h1>正在汇总跨项目任务</h1><p>每个项目仍由自己的 Kanboard 看板提供事实。</p></section>;
}

function Failure({ message, retry }: { readonly message: string; readonly retry: () => void }) {
  return <section className="oc-m5-state" role="alert"><span>TASK AUTHORITY</span><h1>任务总览没有完整到达</h1><p>{message}</p><button type="button" onClick={retry}>重新读取</button></section>;
}

export function SpaceTasksSurface({ route, onNavigate }: TaskSurfaceProps) {
  const page = useQuery(spaceQueries.page());
  const projects = useMemo(() => allProjects(page.data?.projects ?? []), [page.data?.projects]);
  const taskQueries = useQueries({ queries: projects.map((project) => spaceQueries.tasks(project.slug)) });
  const [creating, setCreating] = useState(false);
  const [createProject, setCreateProject] = useState("");
  const mutation = useMutation({
    mutationFn: ({ project, request }: { project: string; request: TaskMutationRequest }) => spaceApi.mutateTask(project, request),
    onSuccess: async (_, input) => invalidateAfterReceipt([
      queryKeys.space.tasks(input.project),
      queryKeys.space.resource("project", input.project),
    ]),
  });

  const tasks = taskQueries.flatMap((query) => query.data?.tasks ?? []);
  const query = route.params.q ?? "";
  const normalized = query.trim().toLocaleLowerCase();
  const projectNames = new Map(projects.map((project) => [project.slug, project.title]));
  const visible = tasks.filter((task) => !normalized || [task.title, task.description, task.assignee ?? "", task.project, projectNames.get(task.project) ?? ""]
    .join(" ").toLocaleLowerCase().includes(normalized));
  const selected = tasks.find((task) => task.project === route.params.project && task.id === route.params.task);
  const columns = (["todo", "ready", "running", "blocked", "done"] as const).map((status) => ({
    status,
    tasks: visible.filter((task) => task.status === status),
  }));
  const failed = taskQueries.filter((taskQuery) => taskQuery.isError).length;
  const pending = taskQueries.some((taskQuery) => taskQuery.isPending);
  const activeProject = createProject || projects[0]?.slug || "";
  const refresh = () => { void page.refetch(); for (const taskQuery of taskQueries) void taskQuery.refetch(); };

  if (page.isPending || (projects.length > 0 && pending && tasks.length === 0)) return <Loading />;
  if (page.isError) return <Failure message={page.error instanceof Error ? page.error.message : "空间索引不可达。"} retry={() => void page.refetch()} />;
  if (failed === projects.length && projects.length > 0) return <Failure message="所有项目任务源都不可达；不会用项目计数伪造任务。" retry={refresh} />;

  return <F6BoardTaskObject label="空间任务" state={failed ? "partial" : "normal"} route={{ canonicalHref: href(undefined, undefined, query), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "space-tasks-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Space · Tasks" title="全部任务" meta={<span>{tasks.length} 个任务 · {projects.length} 个项目{failed ? ` · ${failed} 个项目不可达` : ""}</span>} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-global-task-toolbar"><label><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(href(undefined, undefined, event.target.value))} placeholder="标题、项目或负责人" /></label><button type="button" onClick={() => setCreating((value) => !value)}>＋ 新建 Task</button><button type="button" onClick={refresh}>刷新</button></div>}
    primary={<div className="oc-m5-board" id="space-tasks-title" tabIndex={-1}>
      {creating ? <section className="oc-m5-global-task-create"><label>归属项目<select value={activeProject} onChange={(event) => setCreateProject(event.target.value)}>{projects.map((project) => <option key={project.slug} value={project.slug}>{project.title}</option>)}</select></label><CreateTask project={activeProject} busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request) => mutation.mutate({ project: activeProject, request }, { onSuccess: () => setCreating(false) })} /></section> : null}
      {mutation.isError ? <p role="alert" className="oc-m5-mutation-error">{mutation.error instanceof Error ? mutation.error.message : "写入失败"}</p> : null}
      {columns.map((column) => <section key={column.status}><header><strong>{statusLabel[column.status]}</strong><span>{column.tasks.length}</span></header>{column.tasks.map((task) => <TaskCard key={`${task.project}:${task.id}`} task={task} projectTitle={projectNames.get(task.project) ?? task.project} selected={selected} query={query} onNavigate={onNavigate} />)}</section>)}
    </div>}
    detail={selected ? <TaskDetail task={selected} project={selected.project} busy={mutation.isPending} onMutate={(request) => mutation.mutate({ project: selected.project, request })} onNavigate={onNavigate} onOpenProject={() => onNavigate(projectTaskHref(selected.project, selected.id))} /> : <aside className="oc-m5-task-empty"><span>TASK OBJECT</span><h2>选择一个任务</h2><p>这里跨项目汇总任务；项目内部的三级任务页继续保留完整项目上下文。</p></aside>}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "Boards", value: `${projects.length} project authorities` }, { label: "Tasks", value: String(tasks.length) }, { label: "Scope", value: "cross-project index" }]} />}
  />;
}

function TaskCard({ task, projectTitle, selected, query, onNavigate }: { readonly task: ProjectTask; readonly projectTitle: string; readonly selected: ProjectTask | undefined; readonly query: string; readonly onNavigate: (href: string) => void }) {
  return <button type="button" data-restoration-key={`task:${task.project}:${task.id}`} aria-current={selected?.project === task.project && selected.id === task.id || undefined} onClick={() => onNavigate(href(task.project, task.id, query))}>
    <small>{projectTitle} · #{task.id} · {task.execution.mode === "automatic" ? "自动" : "人工"}</small><strong>{task.title}</strong><span>{task.assignee ?? "未指派"}</span>
  </button>;
}
