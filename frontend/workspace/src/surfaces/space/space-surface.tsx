import { useEffect, useRef, useState, type FormEvent } from "react";
import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { formatRoute, patchRoute, type RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectIntentGraph, ProjectIntentNode } from "@oc/contract/authority-read";
import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { ProjectTask, TaskContextDocument, TaskMutationRequest, TaskStatus } from "@oc/contract/task";
import type { TaskExecutionView } from "@oc/contract/task-execution";
import { PROJECT_DOCUMENT_GENRES, type ProjectDocumentEntry, type ProjectDocumentGenre,
  type ProjectDocumentPolicy } from "@oc/contract/project-documents";
import type { KnowledgePromotion } from "@oc/contract/project-knowledge";
import { F2ObjectWorkspace, F3IndexReader, F4HierarchyBrowser, F6BoardTaskObject, F7GraphObjectDetail } from "@/floorplans";
import { EvidenceFooter, IdentityBand, SectionNavigation, ViewNavigation } from "@/ui";
import { invalidateAfterReceipt, queryKeys, runtimeApi, runtimeQueries, spaceApi, spaceQueries } from "@/query";
import { useTaskBoard } from "./task-board";
import { TaskDagCanvas } from "./task-dag";
import { ProjectWorkspace } from "./project-directory";
import "./space-surface.css";

export interface M5SpaceSurfaceProps {
  readonly surfaceId: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
}

export const statusLabel: Record<TaskStatus, string> = {
  todo: "待办", ready: "就绪", running: "进行中", blocked: "阻塞", done: "完成", archived: "归档",
};
function taskActionLabel(task: ProjectTask, status: "todo" | "running" | "blocked" | "done"): string {
  return task.execution.mode === "automatic" && task.status === "blocked" && status === "todo"
    ? "重新执行" : statusLabel[status];
}
const intentKind: Record<ProjectIntentNode["kind"], string> = {
  intent: "意图", constraint: "约束", assumption: "假设", decision: "决定", evidence: "证据",
};
const intentState: Record<ProjectIntentNode["state"], string> = {
  proposed: "待确认", accepted: "已确认", rejected: "已否决", superseded: "已替代", archived: "已归档",
};
const intentTruth: Record<NonNullable<ProjectIntentNode["truth"]>, string> = {
  unknown: "未验证", supported: "证据支持", refuted: "证据反驳",
};
function objectId(route: RouteSnapshot, prefix: string): string {
  const raw = route.params.obj ?? "";
  return raw.startsWith(`${prefix}:`) ? raw.slice(prefix.length + 1) : "";
}

function replaceSurfaceHref(href: string): void {
  window.history.replaceState(null, "", href);
  window.dispatchEvent(new Event("cockpit-route-change"));
}

function projectHref(slug: string, tab?: "content" | "work", detail?: Record<string, string>, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects", obj: `project:${slug}` });
  for (const key of ["tag", "dim", "group", "q"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  if (tab) params.set("ptab", tab);
  for (const [key, value] of Object.entries(detail ?? {})) if (value) params.set(key, value);
  return `/cockpit?${params.toString()}`;
}

function projectIntentHref(slug: string, detail?: Record<string, string>, context?: RouteSnapshot): string {
  return projectHref(slug, undefined, { extension: "intent", ...detail }, context);
}

function agentExecutionHref(session: string, project: string, task: string, origin: string): string {
  return `/cockpit?${new URLSearchParams({ v: "agent", agent_view: "execution", session, project, task, origin, entry: "project.task" }).toString()}`;
}

function projectIndexHref(context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects" });
  for (const key of ["tag", "dim", "group", "q"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  return `/cockpit?${params.toString()}`;
}

function projectParent(route: RouteSnapshot, slug: string) {
  return { href: projectIndexHref(route), label: "返回项目", restorationKey: `project:${slug}` } as const;
}

function projectTagHref(tag: string, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects", tag });
  if (context?.params.q) params.set("q", context.params.q);
  return `/cockpit?${params.toString()}`;
}

function allProjects(page: Pick<SpacePage, "projects">): ProjectCard[] {
  return page.projects.flatMap((group) => group.projects);
}

function findProject(page: ResourcePage, slug: string): ProjectCard | undefined {
  return allProjects(page).find((project) => project.slug === slug);
}

function sourceState(page: Pick<SpacePage, "sources">): "normal" | "partial" {
  return Object.values(page.sources).some((source) => !source.ok) ? "partial" : "normal";
}

function valueOrUnknown(value: number | null): string {
  return value == null ? "—" : String(value);
}

function PageFailure({ error, onRetry }: { readonly error: unknown; readonly onRetry: () => void }) {
  return <section className="oc-m5-state" role="alert"><span>READ FAILURE</span><h1>权威数据没有到达</h1>
    <p>{error instanceof Error ? error.message : "无法读取这个工作面。"}</p><button type="button" onClick={onRetry}>重新读取</button></section>;
}

// Cold entry only. Route-to-route loading belongs to the active Floorplan so
// navigation, identity and directory context remain mounted.
function ColdPageLoading() {
  return <section className="oc-m5-state" aria-busy="true"><span>COMPOSING</span><h1>正在组合工作面</h1><p>等待各权威返回，不提前填入猜测值。</p></section>;
}

function MaterialNav({ project, route, current, onNavigate }: {
  readonly project: string; readonly route: RouteSnapshot; readonly current: "overview" | "content" | "work"; readonly onNavigate: (href: string) => void;
}) {
  const tabs = [["overview", "概况", projectHref(project, undefined, undefined, route)],
    ["content", "内容", projectHref(project, "content", undefined, route)],
    ["work", "工作", projectHref(project, "work", undefined, route)]] as const;
  return <SectionNavigation label="项目页面" current={current} items={tabs.map(([id, label, href]) => ({ id, label, href }))} onNavigate={onNavigate} />;
}

function OverviewViewTabs({ project, route, current, onNavigate }: {
  readonly project: string; readonly route: RouteSnapshot; readonly current: "status" | "intent"; readonly onNavigate: (href: string) => void;
}) {
  return <ViewNavigation label="概况视图" current={current} onNavigate={onNavigate} items={[
    { id: "status", label: "状态", href: projectHref(project, undefined, undefined, route) },
    { id: "intent", label: "意图", href: projectIntentHref(project, undefined, route) },
  ]} />;
}

function ContentViewTabs({ project, route, current, onNavigate }: {
  readonly project: string; readonly route: RouteSnapshot; readonly current: "library" | "documents" | "review"; readonly onNavigate: (href: string) => void;
}) {
  return <ViewNavigation label="内容视图" current={current} onNavigate={onNavigate} items={[
    { id: "library", label: "项目资料", href: projectHref(project, "content", undefined, route) },
    { id: "documents", label: "长期文档", href: projectHref(project, "content", { content_view: "documents" }, route) },
    { id: "review", label: "沉淀审核", href: projectHref(project, "content", { content_view: "review" }, route) },
  ]} />;
}

function ProjectIndex({ page, route, hasMore, loadingMore, onMore }: { readonly page: SpaceIndexPage; readonly route: RouteSnapshot; readonly hasMore: boolean; readonly loadingMore: boolean; readonly onMore: () => void }) {
  const projects = page.projects;
  const bySlug = new Map(projects.map((project) => [project.slug, project]));
  const roots = projects.filter((project) => !project.parent || !bySlug.has(project.parent)).length;
  return <section className="oc-project-index-welcome" id="project-index-title" tabIndex={-1}>
    <span>PROJECT DIRECTORY</span><h1>项目就是目录</h1><p>父节点与叶子节点都是完整项目，都可以拥有自己的内容和工作。请从项目目录树选择一个目录。</p>
    {route.params.tag ? <p role="status">当前标签筛选：<strong>#{route.params.tag}</strong></p> : null}
    <dl><div><dt>可见项目</dt><dd>{projects.length}{hasMore ? ` / ${page.total}` : ""}</dd></div><div><dt>根项目</dt><dd>{roots}</dd></div><div><dt>固定页面</dt><dd>概况 · 内容 · 工作</dd></div></dl>
    {route.params.ptab === "work" ? <p role="status">原“工作”入口已并入项目。选择一个项目后将直接进入它的工作页。</p> : null}
    {hasMore ? <button type="button" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载全部项目…" : "继续加载项目目录"}</button> : null}
    <aside><strong>创建项目</strong><p>项目仍由 Agent 创建；创建后会按 parent 关系出现在同一棵目录树中。</p></aside>
  </section>;
}

function ProjectIdentity({ projects, project }: { readonly projects: readonly ProjectCard[]; readonly project: ProjectCard }) {
  const parent = project.parent ? projects.find((item) => item.slug === project.parent) : undefined;
  return <IdentityBand eyebrow={`Project · ${project.slug}`} title={project.title}
    meta={<span>{parent ? `${parent.title} / ` : "根项目 · "}{project.types.length ? `类型 ${project.types.join(" + ")}` : "普通项目"}{project.tags.length ? ` · ${project.tags.map((tag) => `#${tag}`).join(" · ")}` : ""}</span>} />;
}

function ProjectOverview({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const parent = project.parent ? allProjects(page).find((item) => item.slug === project.parent) : undefined;
  const publishedRoles = new Set((page.team.portal?.roster ?? []).map((role) => role.name));
  const unresolvedTypes = project.types.filter((type) => !publishedRoles.has(type));
  return <F2ObjectWorkspace label="项目概况 · 状态" state={unresolvedTypes.length ? "partial" : sourceState(page)} route={{ canonicalHref: projectHref(project.slug, undefined, undefined, route), restorationKey: "project-object-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="overview" onNavigate={onNavigate} /><OverviewViewTabs project={project.slug} route={route} current="status" onNavigate={onNavigate} /></div>}
    primary={<article className="oc-m5-project-overview" id="project-object-title" tabIndex={-1}>
      <section className="oc-project-summary"><span>PROJECT PROFILE</span><h2>{project.description ?? "尚未填写项目说明"}</h2><p>{parent ? `${parent.title} / ${project.title}` : project.title}</p></section>
      <section className="oc-m5-readings"><div><small>运行</small><strong>{valueOrUnknown(project.running)}</strong></div><div><small>阻塞</small><strong data-alert={(project.blocked ?? 0) > 0 || undefined}>{valueOrUnknown(project.blocked)}</strong></div><div><small>就绪</small><strong>{valueOrUnknown(project.ready)}</strong></div><div><small>实例</small><strong>{project.instances?.length ?? 0}</strong></div></section>
      {project.instances?.length ? <section className="oc-m5-instance-list"><span>RUNNING MATERIAL</span>{project.instances.map((instance) => <div key={`${instance.kind}:${instance.name}`}><strong>{instance.name}</strong><small>{instance.kind} · {instance.state}</small><p>{instance.detail ?? "没有更多说明"}</p></div>)}</section> : null}
      <aside className="oc-m5-object-facts"><span>目录信息</span><dl><div><dt>上级项目</dt><dd>{parent?.title ?? "根项目"}</dd></div><div><dt>工作目录</dt><dd>{project.slug}/_work（派生）</dd></div><div><dt>可见范围</dt><dd>{project.exposure ?? "未声明"}</dd></div><div><dt>状态</dt><dd>{project.status}</dd></div></dl><div className="oc-m5-project-tags" aria-label="项目类型">{project.types.length ? project.types.map((type) => publishedRoles.has(type) ? <button key={type} type="button" onClick={() => onNavigate(`/cockpit?v=map&kind=team&obj=role:${encodeURIComponent(type)}`)}>类型 · {type}</button> : <span key={type} role="status">阻断 · 缺少 team/{type}</span>) : <span>普通项目</span>}</div><div className="oc-m5-project-tags" aria-label="项目标签">{project.tags.length ? project.tags.map((tag) => <button key={tag} type="button" onClick={() => onNavigate(projectTagHref(tag, route))}>#{tag}</button>) : <span>无标签</span>}</div></aside>
    </article>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: `project:${project.slug}` }, { label: "Truth", value: "Authority composition" }]} />} />;
}

function IntentMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const graph = project.project_intent;
  const selected = route.params.intent ?? "";
  const node = graph?.nodes.find((item) => item.ref === selected);
  const body = useQuery({ ...spaceQueries.intent(selected), enabled: Boolean(node) });
  if (graph === null) return <F4HierarchyBrowser label="项目概况 · 意图" state="unavailable" route={{ canonicalHref: projectIntentHref(project.slug, undefined, route), restorationKey: "intent-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="overview" onNavigate={onNavigate} /><OverviewViewTabs project={project.slug} route={route} current="intent" onNavigate={onNavigate} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Source", value: "Project Intent authority · unreachable" }]} />} />;
  const nodes = graph?.nodes ?? [];
  return <F4HierarchyBrowser label="项目概况 · 意图" state={graph?.errors.length ? "partial" : sourceState(page)} route={{ canonicalHref: projectIntentHref(project.slug, undefined, route), detailParam: "intent", selectionActive: Boolean(selected), restorationKey: "intent-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="overview" onNavigate={onNavigate} /><OverviewViewTabs project={project.slug} route={route} current="intent" onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-inline-stats"><span>{nodes.length} 节点</span><span>{graph?.root_intents.length ?? 0} 根意图</span><span>{nodes.filter((item) => item.kind === "assumption" && item.truth !== "supported").length} 待裁决</span></div>}
    primary={<IntentGraph graph={graph} selected={selected} project={project.slug} route={route} onNavigate={onNavigate} />}
    detail={<BodyReader label={node ? `${intentKind[node.kind]} · ${node.title}` : "节点正文"} query={body} empty="选择一个节点，正文才会按需读取。" />}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: graph?.fingerprint ?? "confirmed empty" }, { label: "Body", value: "on-demand authority read" }]} />} />;
}

function IntentGraph({ graph, selected, project, route, onNavigate }: { readonly graph: ProjectIntentGraph | undefined; readonly selected: string; readonly project: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [visibleCount, setVisibleCount] = useState(200);
  useEffect(() => setVisibleCount(200), [graph?.fingerprint]);
  if (!graph?.nodes.length) return <p className="oc-m5-empty">权威确认这个项目还没有意图节点。</p>;
  const edgeCount = new Map<string, number>();
  for (const edge of graph.edges) edgeCount.set(edge.source, (edgeCount.get(edge.source) ?? 0) + 1);
  const visible = graph.nodes.slice(0, visibleCount);
  const selectedNode = selected && !visible.some((node) => node.ref === selected) ? graph.nodes.find((node) => node.ref === selected) : undefined;
  return <div className="oc-m5-intent-graph" id="intent-title" tabIndex={-1}>{graph.errors.map((error) => <p key={error} role="alert">图自检：{error}</p>)}
    {[...visible, ...(selectedNode ? [selectedNode] : [])].map((node, index) => <button key={node.ref} type="button" aria-current={selected === node.ref || undefined}
      onClick={() => onNavigate(projectIntentHref(project, { intent: node.ref }, route))} data-unsettled={node.kind === "assumption" && node.truth !== "supported" || undefined}>
      <span>{String(index + 1).padStart(2, "0")}</span><div><small>{intentKind[node.kind]} · {intentState[node.state]}{node.truth ? ` · ${intentTruth[node.truth]}` : ""}</small><strong>{node.title}</strong></div><em>{edgeCount.get(node.ref) ?? 0} 条关系</em></button>)}
    {visibleCount < graph.nodes.length ? <div className="oc-m5-intent-window" role="status"><span>已载入 {visible.length} / {graph.nodes.length} 节点</span><button type="button" onClick={() => setVisibleCount((count) => Math.min(count + 200, graph.nodes.length))}>继续载入 200 个</button></div> : null}</div>;
}

function BodyReader({ label, query, empty }: { readonly label: string; readonly query: { isPending: boolean; isError: boolean; error: unknown; data: { content: string; truncated: boolean } | undefined }; readonly empty: string }) {
  return <article className="oc-m5-reader"><span>ON-DEMAND BODY</span><h2>{label}</h2>{query.isPending ? <p>{empty}</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "正文读取失败"}</p> : query.data?.content ? <pre>{query.data.content}</pre> : <p>这份材料没有正文。</p>}{query.data?.truncated ? <small>正文已由权威按预算截断。</small> : null}</article>;
}

const documentGenreLabels = {
  product: { title: "产品", purpose: "用户、范围与成功标准" },
  design: { title: "设计", purpose: "当前成立的系统与产品设计" },
  adr: { title: "决策", purpose: "重要选择及其原因" },
  research: { title: "调研", purpose: "可追溯的研究与证据" },
  runbook: { title: "运行手册", purpose: "会被重复执行的操作步骤" },
  reference: { title: "参考", purpose: "项目长期使用的稳定资料" },
} as const;

function resourceRelative(project: string, ref: string): string {
  return ref.startsWith(`project://${project}/context/`)
    ? ref.slice(`project://${project}/context/`.length) : "";
}

function resourceKind(entry: ProjectDocumentEntry): string {
  if (entry.kind === "file") return "文件";
  if (entry.kind === "directory") return "目录";
  return "分类";
}

function resourceParent(path: string): string {
  return path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
}

function ResourcePolicy({ project }: { readonly project: string }) {
  const policy = useQuery(spaceQueries.documentPolicy(project));
  const [draft, setDraft] = useState<ProjectDocumentPolicy | null>(null);
  useEffect(() => { if (policy.data) setDraft(policy.data.document_policy); }, [policy.data]);
  const save = useMutation({
    mutationFn: () => spaceApi.updateDocumentPolicy(project, draft!, policy.data!.revision),
    onSuccess: async () => invalidateAfterReceipt([
      queryKeys.space.documentPolicy(project), queryKeys.space.resources(project, ""),
      queryKeys.space.resource("project", project),
    ]),
  });
  const dirty = Boolean(draft && policy.data
    && JSON.stringify(draft) !== JSON.stringify(policy.data.document_policy));
  return <details className="oc-m5-resource-policy"><summary>长期文档保存规则</summary>
    {policy.isPending ? <p>正在读取保存规则…</p> : policy.isError || !draft
      ? <p role="alert">保存规则暂不可达。</p>
      : <><header><label><input type="checkbox" checked={draft.enabled} onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />启用长期文档分类</label><button type="button" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>{save.isPending ? "正在保存…" : dirty ? "保存规则" : "规则已保存"}</button></header>
        <div>{PROJECT_DOCUMENT_GENRES.map((id: ProjectDocumentGenre) => { const item = draft[id]; const label = documentGenreLabels[id]; return <label key={id}><span><strong>{label.title}</strong><small>{label.purpose}</small></span><input type="checkbox" checked={item.enabled} onChange={(event) => setDraft({ ...draft, [id]: { ...item, enabled: event.target.checked } })} /><select aria-label={`${label.title}保存位置`} value={item.location} onChange={(event) => setDraft({ ...draft, [id]: { ...item, location: event.target.value as "project-resource" | "project-git" } })}><option value="project-resource">项目内置内容</option><option value="project-git">项目 Git</option></select></label>; })}</div>
        {save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "保存失败"}</p> : null}</>}
  </details>;
}

function ProjectResourcesMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const view = route.params.content_view === "documents" ? "documents" : "library";
  const viewParam = view === "documents" ? { content_view: "documents" } : {};
  const contentHref = (detail?: Record<string, string>) => projectHref(project.slug, "content", { ...viewParam, ...detail }, route);
  const directory = route.params.path ?? "";
  const listing = useQuery(spaceQueries.resources(project.slug, directory));
  const selected = route.params.doc ?? "";
  const body = useQuery({ ...spaceQueries.resourceBody(project.slug, selected), enabled: Boolean(selected) });
  const query = route.params.q ?? "";
  const search = useQuery({ ...spaceQueries.resourceSearch(project.slug, query.trim()), enabled: Boolean(query.trim()) });
  const visibleRoots = view === "documents" ? new Set<string>(PROJECT_DOCUMENT_GENRES) : new Set(["notes", "resources"]);
  const entries = (listing.data?.entries ?? []).filter((entry) => directory || visibleRoots.has(entry.name));
  const parts = directory.split("/").filter(Boolean);
  const writable = view === "library" && (["notes", "resources"].some((collection) => directory === collection || directory.startsWith(`${collection}/`)));
  const parentDirectory = resourceParent(directory);
  const parentListing = useQuery({ ...spaceQueries.resources(project.slug, parentDirectory), enabled: writable && directory !== "resources" });
  const currentDirectoryEntry = parentListing.data?.entries.find((entry) => resourceRelative(project.slug, entry.ref) === directory);
  const selectedPath = resourceRelative(project.slug, selected);
  const selectedEntry = entries.find((entry) => entry.ref === selected);
  const selectedEtag = body.data?.etag ?? selectedEntry?.etag ?? "";
  const [creatingDirectory, setCreatingDirectory] = useState(false);
  const [directoryName, setDirectoryName] = useState("");
  const [editing, setEditing] = useState(false);
  const [draftBody, setDraftBody] = useState("");
  const [moveTarget, setMoveTarget] = useState("");
  const [receipt, setReceipt] = useState<{ trashId: string; name: string; parent: string; collection: "notes" | "resources" } | null>(null);
  useEffect(() => { setEditing(false); setDraftBody(body.data?.content ?? ""); setMoveTarget(""); }, [selected, body.data?.content, body.data?.etag]);
  const refresh = async (...paths: string[]) => {
    await Promise.all([...new Set(paths)].map((path) => client.invalidateQueries({ queryKey: queryKeys.space.resources(project.slug, path) })));
  };
  type Mutation =
    | { action: "mkdir"; path: string }
    | { action: "write"; ref: string; body: string; expectedEtag?: string }
    | { action: "upload"; ref: string; content: string }
    | { action: "move"; source: string; target: string; expectedEtag: string }
    | { action: "trash"; path: string; expectedEtag: string; name: string; parent: string }
    | { action: "restore"; trashId: string; parent: string; collection: "notes" | "resources" };
  const mutate = useMutation({
    mutationFn: (request: Mutation) => {
      if (request.action === "mkdir") return spaceApi.mkdirResource(project.slug, request.path);
      if (request.action === "write") return spaceApi.writeResource(project.slug, request.ref, request.body, request.expectedEtag);
      if (request.action === "upload") return spaceApi.uploadResource(project.slug, request.ref, request.content);
      if (request.action === "move") return spaceApi.moveResource(project.slug, request.source, request.target, request.expectedEtag);
      if (request.action === "trash") return spaceApi.trashResource(project.slug, request.path, request.expectedEtag);
      return spaceApi.restoreResource(project.slug, request.collection, request.trashId);
    },
    onSuccess: async (result, request) => {
      if (request.action === "mkdir") {
        setDirectoryName(""); setCreatingDirectory(false); await refresh(directory);
      } else if (request.action === "write" || request.action === "upload") {
        setEditing(false); await refresh(directory);
        await client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(project.slug, request.ref) });
        onNavigate(contentHref({ path: directory, doc: result.ref }));
      } else if (request.action === "move") {
        const parent = resourceParent(request.target); await refresh(directory, parent);
        onNavigate(contentHref({ path: parent, doc: result.ref }));
      } else if (request.action === "trash") {
        const collection = request.path.split("/")[0] === "notes" ? "notes" : "resources";
        setReceipt({ trashId: result.trash_id!, name: request.name, parent: request.parent, collection });
        await refresh(request.parent);
        onNavigate(contentHref(request.parent ? { path: request.parent } : undefined));
      } else {
        setReceipt(null); await refresh(request.parent);
      }
    },
  });
  const open = (entry: ProjectDocumentEntry) => {
    if (entry.kind === "file") onNavigate(contentHref({ ...(directory ? { path: directory } : {}), doc: entry.ref }));
    else onNavigate(contentHref({ path: resourceRelative(project.slug, entry.ref) }));
  };
  return <F3IndexReader label={view === "documents" ? "项目内容 · 长期文档" : "项目内容 · 项目资料"} state={listing.isError ? "partial" : sourceState(page)} route={{ canonicalHref: contentHref(), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "project-resources-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="content" onNavigate={onNavigate} /><ContentViewTabs project={project.slug} route={route} current={view} onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-resource-toolbar"><label className="oc-m5-query"><span>搜索项目云端内容</span><input type="search" value={query} onChange={(event) => replaceSurfaceHref(patchRoute(formatRoute(route), { q: event.target.value || null, doc: null }).href)} placeholder="跨项目资料、长期文档与任务材料搜索" /></label>{writable ? <><button type="button" onClick={() => setCreatingDirectory((value) => !value)}>新建目录</button>{directory === "resources" || directory.startsWith("resources/") ? <label className="oc-m5-resource-upload">上传内容<input type="file" onChange={async (event) => { const file = event.currentTarget.files?.[0]; if (!file) return; const encoded = await new Promise<string>((resolve, reject) => { const reader = new FileReader(); reader.onerror = () => reject(reader.error); reader.onload = () => { const value = String(reader.result ?? ""); resolve(value.slice(value.indexOf(",") + 1)); }; reader.readAsDataURL(file); }); const target = `${directory}/${file.name}`; mutate.mutate({ action: "upload", ref: `project://${project.slug}/context/${target}`, content: encoded }); event.currentTarget.value = ""; }} /></label> : null}{currentDirectoryEntry?.etag ? <button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "trash", path: directory, expectedEtag: currentDirectoryEntry.etag!, name: currentDirectoryEntry.name, parent: parentDirectory })}>回收当前目录</button> : null}</> : <span>{view === "documents" ? "长期文档按项目保存规则路由" : "进入“项目资料”目录后可管理内容"}</span>}</div>}
    secondary={<section className="oc-m5-resource-tree" aria-label="项目内容目录"><header><button type="button" onClick={() => onNavigate(contentHref())}>{project.title}</button>{parts.map((part, index) => <button type="button" key={`${part}:${index}`} onClick={() => onNavigate(contentHref({ path: parts.slice(0, index + 1).join("/") }))}>/ {part}</button>)}</header>
      {view === "documents" ? <ResourcePolicy project={project.slug} /> : null}
      {creatingDirectory && writable ? <form className="oc-m5-resource-create" onSubmit={(event: FormEvent) => { event.preventDefault(); const name = directoryName.trim(); if (name) mutate.mutate({ action: "mkdir", path: `${directory}/${name}` }); }}><label>新目录名<input required value={directoryName} onChange={(event) => setDirectoryName(event.target.value)} /></label><button type="submit" disabled={mutate.isPending}>创建</button></form> : null}
      {receipt ? <aside className="oc-m5-resource-undo" role="status"><span>本次会话可撤销</span><strong>{receipt.name}</strong><button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "restore", trashId: receipt.trashId, parent: receipt.parent, collection: receipt.collection })}>恢复</button></aside> : null}
      {mutate.isError ? <p role="alert">{mutate.error instanceof Error ? mutate.error.message : "内容操作失败"}</p> : null}
      {listing.isPending ? <p>正在读取项目目录…</p> : listing.isError ? <p role="alert">{listing.error instanceof Error ? listing.error.message : "项目目录读取失败"}</p> : entries.length ? <div>{entries.map((entry) => <article key={entry.ref}><button type="button" disabled={entry.enabled === false} aria-current={entry.ref === selected || undefined} onClick={() => open(entry)}><span>{resourceKind(entry)}</span><strong>{entry.name}</strong><small>{entry.enabled === false ? "未启用" : entry.location === "project-git" ? "项目 Git" : entry.bytes == null ? "" : `${entry.bytes} B`}</small></button>{writable && entry.etag ? <button type="button" aria-label={`回收 ${entry.name}`} disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "trash", path: resourceRelative(project.slug, entry.ref), expectedEtag: entry.etag!, name: entry.name, parent: directory })}>回收</button> : null}</article>)}</div> : <p>这个目录还没有资源。</p>}
    </section>}
    primary={<section className="oc-m5-resource-reader" id="project-resources-title" tabIndex={-1}>{query.trim() ? <section className="oc-m5-resource-results"><header><span>项目云端语义搜索</span><strong>{search.data?.count ?? 0} 条结果</strong></header>{search.isPending ? <p>正在检索项目内容…</p> : search.isError ? <p role="alert">{search.error instanceof Error ? search.error.message : "项目内容搜索失败"}</p> : !search.data?.hits.length ? <p>没有匹配的项目内容。</p> : search.data.hits.map((hit) => { const relative = resourceRelative(project.slug, hit.ref); const collection = relative.split("/")[0] ?? ""; const targetView = (PROJECT_DOCUMENT_GENRES as readonly string[]).includes(collection) ? "documents" : "library"; return <button type="button" key={hit.ref} onClick={() => onNavigate(projectHref(project.slug, "content", { ...(targetView === "documents" ? { content_view: "documents" } : {}), ...(relative ? { path: resourceParent(relative) } : {}), doc: hit.ref }, route))}><strong>{hit.name}</strong><p>{hit.snippet}</p><code>{hit.ref}</code></button>; })}</section> : listing.data?.kind === "external-listing" && listing.data.target ? <div className="oc-m5-git-target"><span>项目 Git</span><h2>{parts.at(-1) ?? "长期文档"}</h2><p>这类长期文档由 Agent 在项目工作区中直接维护。</p><code>{listing.data.target.relative_path}</code><dl><div><dt>工作区</dt><dd>{listing.data.target.workspace_ref ?? "尚未确认"}</dd></div><div><dt>机器</dt><dd>{listing.data.target.machine_ref ?? "尚未确认"}</dd></div></dl></div> : selected ? <article className="oc-m5-resource-document"><header><span>{view === "documents" ? "LONG-LIVED DOCUMENT" : "PROJECT MATERIAL"}</span><h2>{selected.split("/").at(-1) || "项目内容"}</h2><code>{selected}</code></header>{body.isPending ? <p>正在读取项目内容。</p> : body.isError ? <p role="alert">{body.error instanceof Error ? body.error.message : "正文读取失败"}</p> : editing ? <textarea aria-label="内容正文" rows={20} value={draftBody} onChange={(event) => setDraftBody(event.target.value)} /> : <pre>{body.data?.encoding === "base64" ? `[binary base64]\n${body.data.content}` : body.data?.content ?? ""}</pre>}{body.data?.truncated ? <small>正文已按读取预算截断，不能直接编辑。</small> : null}{view === "library" && ["notes", "resources"].some((collection) => selectedPath.startsWith(`${collection}/`)) && body.data && !body.data.truncated ? <div className="oc-m5-resource-actions">{body.data.encoding !== "base64" ? editing ? <><button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "write", ref: selected, body: draftBody, expectedEtag: body.data!.etag })}>保存</button><button type="button" onClick={() => { setEditing(false); setDraftBody(body.data!.content); }}>取消</button></> : <button type="button" onClick={() => setEditing(true)}>编辑</button> : <span>二进制文件保持原始字节，不在浏览器内编辑。</span>}<form onSubmit={(event: FormEvent) => { event.preventDefault(); const value = moveTarget.trim(); if (!value || !selectedEtag) return; const target = value.includes("/") ? value : `${resourceParent(selectedPath)}/${value}`; mutate.mutate({ action: "move", source: selectedPath, target, expectedEtag: selectedEtag }); }}><label>移动 / 归档到<input value={moveTarget} onChange={(event) => setMoveTarget(event.target.value)} placeholder={selectedPath} /></label><button type="submit" disabled={!moveTarget.trim() || !selectedEtag || mutate.isPending}>移动</button></form></div> : null}</article> : <div className="oc-m5-document-empty"><strong>{view === "documents" ? "选择一个长期文档分类" : "选择项目资料目录或文件"}</strong><p>{view === "documents" ? "产品、设计、决策、调研、运行手册与参考资料共享同一内容模型，并按项目策略保存。" : "项目资料只承载 notes 与 resources；任务上下文留在工作 / 执行 DAG。"}</p></div>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Tree", value: `project://${project.slug}/context` }, { label: "Selected", value: selected || directory || "root" }, { label: "Search", value: query.trim() ? "semantic" : "not requested" }]} />} />;
}

const promotionStateLabel: Record<KnowledgePromotion["state"], string> = {
  pending: "等待确认", approved: "等待写入 Git", applied: "已沉淀", rejected: "已拒绝",
};

function ProjectKnowledgeMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const queue = useInfiniteQuery(spaceQueries.knowledgePromotions(project.slug));
  const rows = queue.data?.pages.flatMap((value) => value.promotions) ?? [];
  const selectedId = route.params.promotion ?? "";
  const selectedSummary = rows.find((value) => value.promotion_id === selectedId);
  const detail = useQuery({ ...spaceQueries.knowledgePromotion(project.slug, selectedId), enabled: Boolean(selectedId) });
  const selected = detail.data?.promotion ?? selectedSummary;
  const decide = useMutation({
    mutationFn: (decision: "approve" | "reject") => spaceApi.decideKnowledgePromotion(project.slug, selected!.promotion_id, decision, selected!.revision),
    onSuccess: async () => invalidateAfterReceipt([
      queryKeys.space.knowledgePromotions(project.slug, ""),
      queryKeys.space.knowledgePromotion(project.slug, selectedId),
      queryKeys.space.documents(project.slug, ""), queryKeys.today.overview(),
    ]),
  });
  const pending = rows.filter((value) => value.state === "pending").length;
  return <F3IndexReader label="项目内容 · 待沉淀" state={queue.isError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "content", { content_view: "review" }, route), detailParam: "promotion", selectionActive: Boolean(selectedId), restorationKey: "project-knowledge-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="content" onNavigate={onNavigate} /><ContentViewTabs project={project.slug} route={route} current="review" onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-inline-stats"><span>{pending} 条等待确认</span><span>{rows.length} 条已载入</span><span>来源始终可追溯</span></div>}
    secondary={<section className="oc-m6-promotion-index" aria-label="待沉淀内容"><header><span>Task 产出</span><strong>待沉淀</strong></header>{queue.isPending ? <p>正在读取候选…</p> : !rows.length ? <p>Agent 暂未从 Task 提出长期项目内容。</p> : rows.map((value) => <button type="button" key={value.promotion_id} aria-current={value.promotion_id === selectedId || undefined} data-restoration-key={`promotion:${value.promotion_id}`} onClick={() => onNavigate(projectHref(project.slug, "content", { content_view: "review", promotion: value.promotion_id }, route))}><span>{promotionStateLabel[value.state]}</span><strong>{value.title}</strong><small>Task #{value.task_id} · {documentGenreLabels[value.genre].title}</small></button>)}{queue.hasNextPage ? <button type="button" disabled={queue.isFetchingNextPage} onClick={() => void queue.fetchNextPage()}>{queue.isFetchingNextPage ? "正在加载…" : "加载更多"}</button> : null}</section>}
    primary={<section className="oc-m6-promotion-detail" id="project-knowledge-title" tabIndex={-1}>{!selectedId ? <div className="oc-m5-document-empty"><strong>从左侧选择一条候选</strong><p>Agent 只提交经过筛选的 Task 发现；批准后才会成为项目长期文档。</p></div> : detail.isPending ? <p>正在读取候选正文与来源…</p> : detail.isError || !selected ? <p role="alert">这条知识候选暂不可达。</p> : <><header><div><span>{promotionStateLabel[selected.state]} · {documentGenreLabels[selected.genre].title}</span><h2>{selected.title}</h2></div><code>{selected.target_ref}</code></header><dl><div><dt>来自</dt><dd>Task #{selected.task_id}</dd></div><div><dt>保存到</dt><dd>{selected.target_location === "project-resource" ? "项目内置内容" : "项目 Git"}</dd></div><div><dt>策略</dt><dd>Founder 确认 · v{selected.policy.version}</dd></div></dl><section><h3>候选正文</h3><pre>{detail.data?.draft?.content || "正文尚未返回。"}</pre></section><section><h3>来源</h3>{selected.source_refs.map((ref) => <code key={ref}>{ref}</code>)}</section>{selected.state === "pending" ? <div className="oc-m6-promotion-actions"><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("approve")}>批准并沉淀</button><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("reject")}>拒绝候选</button></div> : null}{selected.state === "approved" && selected.application_manifest ? <section className="oc-m6-promotion-manifest"><h3>等待 Agent 写入 Git</h3><code>{selected.application_manifest.relative_path}</code><p>Agent 按批准清单写入并提交后，通过 MCP 回传 commit 回执。</p></section> : null}{selected.state === "applied" ? <p role="status">已写入长期文档，来源引用随正文保留。</p> : null}{decide.isError ? <p role="alert">{decide.error instanceof Error ? decide.error.message : "审核操作失败"}</p> : null}</>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Candidate", value: selectedId || "not selected" }, { label: "Draft authority", value: selected?.draft_ref ?? "Task Context" }, { label: "Target authority", value: selected?.target_location ?? "Project policy" }]} />} />;
}

function WorkViewTabs({ project, route, current, task, onNavigate }: { readonly project: string; readonly route: RouteSnapshot; readonly current: "board" | "dag" | "automation"; readonly task?: string | undefined; readonly onNavigate: (href: string) => void }) {
  return <ViewNavigation label="工作视图" current={current} onNavigate={onNavigate} items={[
    { id: "board", label: "看板", href: projectHref(project, "work", task ? { task } : undefined, route) },
    { id: "dag", label: "执行 DAG", href: projectHref(project, "work", { work_view: "dag", ...(task ? { task, sel: task } : {}) }, route) },
    { id: "automation", label: "自动化", href: projectHref(project, "work", { work_view: "automation" }, route) },
  ]} />;
}

function ProjectBoardMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = route.params.q ?? "";
  const selectedId = route.params.task ?? "";
  // A direct Task route is an object read, not a five-column board read. Load
  // the complete Task first, then hydrate its surrounding board in the
  // background. This keeps detail latency independent from board fan-out.
  const selectedQuery = useQuery({ ...spaceQueries.task(project.slug, selectedId),
    enabled: Boolean(selectedId) });
  const columns = useTaskBoard(project.slug, query, !selectedId || !selectedQuery.isPending);
  const loaded = columns.flatMap((column) => column.query.data?.pages.flatMap((value) => value.tasks) ?? []);
  const loadedSelected = loaded.find((task) => task.id === selectedId);
  const selectedCandidate = selectedQuery.data ?? loadedSelected;
  const selected = selectedCandidate?.dag.role === "root" ? selectedCandidate : undefined;
  const mutation = useMutation({ mutationFn: (request: TaskMutationRequest) => spaceApi.mutateTask(project.slug, request),
    onSuccess: () => invalidateAfterReceipt([queryKeys.space.taskBoard(), queryKeys.space.resource("project", project.slug)]) });
  const [creating, setCreating] = useState(false);
  const boardPending = columns.every((column) => column.query.isPending) && !selected;
  const firstError = columns.find((column) => column.query.isError)?.query.error;
  const board = `${project.slug}/_work`;
  return <F6BoardTaskObject label="项目工作" state={boardPending ? "loading" : firstError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "work", undefined, route), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "tasks-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="work" onNavigate={onNavigate} /><WorkViewTabs project={project.slug} route={route} current="board" task={selected?.id} onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-project-task-toolbar"><label data-grow="true"><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(projectHref(project.slug, "work", { q: event.target.value }, route))} placeholder="任务目标" /></label><button type="button" onClick={() => setCreating((value) => !value)}>＋ 新建任务</button><button type="button" onClick={() => columns.forEach((column) => void column.query.refetch())}>刷新</button></div>}
    primary={<div className="oc-m5-board" id="tasks-title" tabIndex={-1}>{creating ? <CreateTask project={project.slug} kind="affair" busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request) => mutation.mutate(request, { onSuccess: () => setCreating(false) })} /> : null}
      {mutation.isError ? <p role="alert" className="oc-m5-mutation-error">{mutation.error instanceof Error ? mutation.error.message : "写入失败"}</p> : null}
      {columns.map(({ status, query: column }) => { const rows = column.data?.pages.flatMap((value) => value.tasks) ?? []; const total = column.data?.pages[0]?.total ?? rows.length; return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>{column.isPending ? <p aria-live="polite">正在读取本列…</p> : column.isError ? <p role="alert">本列暂不可达。</p> : null}{rows.map((task) => <button type="button" key={task.id} data-dag-role={task.dag.role} data-restoration-key={`task:${task.id}`} aria-current={selected?.id === task.id || undefined} onClick={() => onNavigate(projectHref(project.slug, "work", { task: task.id, ...(query ? { q: query } : {}) }, route))}><small>任务 #{task.id}</small><strong>{task.title}</strong><small>{task.dag.size ?? 1} 个执行 Task</small></button>)}{column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}</section>; })}</div>}
    detail={selected ? <AffairDetail task={selected} projectTitle={project.title} busy={mutation.isPending} onMutate={(request) => mutation.mutate(request)} onOpenDag={() => onNavigate(projectHref(project.slug, "work", { work_view: "dag", task: selected.id, sel: selected.id, ...(query ? { q: query } : {}) }, route))} /> : route.params.task && selectedQuery.isError ? <aside className="oc-m5-task-empty"><span>完整任务</span><h2>这件任务无法读取</h2><p>{selectedQuery.error instanceof Error ? selectedQuery.error.message : "请检查任务是否仍然存在。"}</p></aside> : <aside className="oc-m5-task-empty"><span>完整任务</span><h2>选择一件任务</h2><p>项目看板只展示完整任务；进入执行 DAG 后再处理具体 Task。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Board", value: board }, { label: "Card", value: "one Root Task per affair" }, { label: "State", value: firstError ? "partial" : "authority confirmed" }]} />} />;
}

export function CreateTask({ project, kind = "affair", busy, onCancel, onCreate }: { readonly project: string; readonly kind?: "affair" | "task"; readonly busy: boolean; readonly onCancel: () => void; readonly onCreate: (request: Extract<TaskMutationRequest, { action: "create" }>) => void }) {
  const [title, setTitle] = useState(""); const [description, setDescription] = useState(""); const [acceptance, setAcceptance] = useState("");
  const [requestId] = useState(() => crypto.randomUUID());
  const [dependencies, setDependencies] = useState(""); const [brief, setBrief] = useState(""); const [mode, setMode] = useState<"manual" | "automatic">("manual");
  const runtime = useQuery({ ...runtimeQueries.projectReadiness(project), enabled: mode === "automatic" });
  const policy = runtime.data?.policy;
  const runner = runtime.data?.runner;
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const dependencyIds = dependencies.split(/[\s,，]+/).map((item) => item.trim().replace(/^#/, "")).filter(Boolean);
  const readiness = !policy?.enabled ? "项目尚未开启自动执行" : policy.workspace?.lifecycle_state === "retired" ? "项目工作区绑定已撤销" : policy.workspace?.verification !== "confirmed" ? "项目工作区尚未确认" : !runner ? "项目尚未选择默认执行身份" : runner.availability !== "ready" ? "默认执行身份当前不可用" : null;
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({ action: "create", request_id: requestId, title: title.trim(), description, acceptance: criteria, dependencies: kind === "task" ? dependencyIds : [], execution_mode: mode, ...(mode === "automatic" ? { use_project_default_agent: true as const } : {}), ...(brief.trim() ? { brief: brief.trim() } : {}), ...(kind === "affair" ? { spec: { objective: description.trim() || title.trim(), desired_outcomes: [description.trim() || title.trim()], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] } } : {}) }); }}>
    <span>{kind === "affair" ? "新建完整任务" : "新建执行 Task"} · {project}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>推进方式<select value={mode} onChange={(event) => setMode(event.target.value as "manual" | "automatic")}><option value="manual">我来推进</option><option value="automatic">让 OC 自动执行</option></select></label>
    <label className="oc-m5-create-acceptance">完成标准 <small>每行一条，Agent 会据此提交验收证据</small><textarea required rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：变更已部署到测试环境"} /></label>
    {kind === "task" ? <label>上游 Task <small>可选，用编号连接协作上下文</small><input value={dependencies} onChange={(event) => setDependencies(event.target.value)} pattern="[0-9# ,，]*" placeholder="#12, #15" /></label> : null}
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "automatic" ? <section className="oc-m5-create-readiness" data-ready={!readiness || undefined}><span>AUTOMATION ROUTE</span>{runtime.isPending ? <p>正在核实项目的机器与 Agent…</p> : runtime.isError ? <p>暂时无法核实运行配置；Task 仍可创建，配置就绪后会被消费。</p> : readiness ? <><strong>{readiness}</strong><p>Task 会先进入就绪队列，配置补齐后由 OC 自动接管。</p></> : <><strong>{policy?.workspace?.machine_ref} → {runner?.resolved_agent_harness ?? runner?.name}</strong><p>创建后由这个项目的默认机器与 Agent 自动执行。</p></>}</section> : null}
    <div><button disabled={busy || !title.trim() || criteria.length === 0}>{busy ? "正在创建…" : mode === "automatic" && readiness ? "创建，等待运行配置" : "创建 Task"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}

export function AffairDetail({ task, projectTitle, busy, onMutate, onOpenDag }: {
  readonly task: ProjectTask;
  readonly projectTitle: string;
  readonly busy: boolean;
  readonly onMutate: (request: TaskMutationRequest) => void;
  readonly onOpenDag: () => void;
}) {
  return <aside className="oc-m5-task-detail oc-m5-affair-detail"><span>完整任务 · #{task.id}</span><h2>{task.title}</h2><p>{task.description || "这件任务还没有补充目标说明。"}</p>
    <button type="button" className="oc-m5-open-dag" onClick={onOpenDag}>进入执行 DAG · {task.dag.size ?? 1} 个 Task →</button>
    <dl><div><dt>所属项目</dt><dd>{projectTitle}</dd></div><div><dt>整件事状态</dt><dd>{statusLabel[task.status]}</dd></div><div><dt>执行拆解</dt><dd>{task.dag.size ?? 1} 个 Task</dd></div></dl>
    <section className="oc-m5-affair-actions"><header><span>整件事</span><strong>推进状态</strong></header><div>{(["todo", "running", "blocked", "done"] as const).map((status) => <button type="button" key={status} disabled={busy || task.status === status || status === "done" && task.execution.mode === "automatic"} title={status === "todo" && task.execution.mode === "automatic" && task.status === "blocked" ? "保留旧 Attempt 与 Session，按当前 Task 内容创建一次新执行" : status === "done" && task.execution.mode === "automatic" ? "自动任务由执行发现与全部验收通过后完成" : undefined} onClick={() => onMutate({ action: "move", task_id: task.id, status, expected_revision: task.revision })}>{taskActionLabel(task, status)}</button>)}</div></section>
  </aside>;
}

export function TaskDetail({ task, project, busy, onMutate, onNavigate, relation }: { readonly task: ProjectTask; readonly project: string; readonly busy: boolean; readonly onMutate: (request: TaskMutationRequest) => void; readonly onNavigate: (href: string) => void; readonly relation?: { readonly upstream: string[]; readonly downstream: string[]; readonly root: boolean } }) {
  const execution = useQuery({ ...spaceQueries.execution(project, task.id), enabled: Boolean(task.id) });
  const context = useQuery({ ...spaceQueries.context(project, task.id), enabled: Boolean(task.id) });
  const [dependency, setDependency] = useState("");
  return <aside className="oc-m5-task-detail"><span>执行 TASK #{task.id}{relation?.root ? " · 最终集成" : ""}</span><h2>{task.title}</h2><p>{task.description || "没有执行说明。"}</p>
    <dl><div><dt>状态</dt><dd>{statusLabel[task.status]}</dd></div><div><dt>推进方式</dt><dd>{task.execution.mode === "automatic" ? "OC 自动执行" : "人工推进"}</dd></div>{task.execution.mode === "automatic" ? <div><dt>执行材料</dt><dd>{task.execution.materials_committed ? "已发布，可派发" : "待补齐，不会派发"}</dd></div> : null}{task.assignee ? <div><dt>兼容执行身份</dt><dd>{task.assignee}</dd></div> : null}<div><dt>协作上下文</dt><dd>{task.context_ref ? "已建立" : "未建立"}</dd></div></dl>
    {relation ? <dl className="oc-m5-task-relation"><div><dt>直接上游</dt><dd>{relation.upstream.length ? relation.upstream.map((id) => `#${id}`).join("、") : "无"}</dd></div><div><dt>直接下游</dt><dd>{relation.downstream.length ? relation.downstream.map((id) => `#${id}`).join("、") : relation.root ? "最终汇点" : "无"}</dd></div></dl> : null}
    <div className="oc-m5-task-actions">{(["todo", "running", "blocked", "done"] as const).map((status) => <button type="button" key={status} disabled={busy || task.status === status || status === "done" && task.execution.mode === "automatic"} title={status === "todo" && task.execution.mode === "automatic" && task.status === "blocked" ? "保留旧 Attempt 与 Session，按当前 Task 内容创建一次新执行" : status === "done" && task.execution.mode === "automatic" ? "自动 Task 由执行发现与全部验收通过后完成" : undefined} onClick={() => onMutate({ action: "move", task_id: task.id, status, expected_revision: task.revision })}>{taskActionLabel(task, status)}</button>)}<button type="button" disabled={busy} onClick={() => onMutate({ action: "archive", task_id: task.id })}>归档</button></div>
    {task.execution.mode === "automatic" && task.status !== "done" ? <p className="oc-m5-task-completion-note">自动 Task 会在产出执行发现并明确全部验收通过后完成。</p> : null}
    <section className="oc-m5-task-dependencies"><header><span>上游协作</span><strong>{task.dependencies.length ? `${task.dependencies.length} 个 Task` : "没有依赖"}</strong></header>{task.dependencies.length ? <div>{task.dependencies.map((id) => <span key={id}>Task #{id}<button type="button" aria-label={`移除 Task ${id} 依赖`} disabled={busy} onClick={() => onMutate({ action: "remove_dependency", task_id: task.id, depends_on: id })}>×</button></span>)}</div> : <p>连接上游 Task 后，执行前会自动汇入它的“执行发现”。</p>}<form onSubmit={(event) => { event.preventDefault(); const id = dependency.trim().replace(/^#/, ""); if (!/^\d+$/.test(id)) return; onMutate({ action: "add_dependency", task_id: task.id, depends_on: id }); setDependency(""); }}><input aria-label="上游 Task 编号" inputMode="numeric" pattern="#?[0-9]+" value={dependency} onChange={(event) => setDependency(event.target.value)} placeholder="Task 编号" /><button disabled={busy || !/^#?\d+$/.test(dependency.trim())}>添加上游</button></form></section>
    <TaskContextPanel query={context} />
    <ExecutionPanel query={execution} project={project} task={task} onNavigate={onNavigate} />
  </aside>;
}

const contextLabels: Record<TaskContextDocument["name"], { readonly title: string; readonly description: string }> = {
  "spec.md": { title: "事项说明", description: "整件事的目标、范围、约束与成功标准" },
  "brief.md": { title: "任务约定", description: "目标、范围与完成标准" },
  "inherited.md": { title: "上游交接", description: "依赖 Task 自动汇入的执行发现" },
  "notes.md": { title: "续做笔记", description: "同一 Task 内留给下一次继续工作的现场说明" },
  "findings.md": { title: "执行发现", description: "提供给用户和下游 Task 的可靠结论" },
  "acceptance.md": { title: "验收证据", description: "逐项验证结果和最终通过结论" },
};

function TaskContextPanel({ query }: { readonly query: { isPending: boolean; isError: boolean; error: unknown; data: { documents: TaskContextDocument[] } | undefined } }) {
  return <section className="oc-m5-task-context"><header><span>协作材料</span><strong>随执行自动流转</strong></header>{query.isPending ? <p>正在读取 Task 协作材料…</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "协作材料不可达"}</p> : <div>{query.data?.documents.map((document) => { const labels = contextLabels[document.name]; return <details key={document.name} open={document.name === "acceptance.md" && document.present}><summary><span><strong>{labels.title}</strong><small>{labels.description}</small></span><em>{document.present ? "已有内容" : "等待产生"}</em></summary>{document.present ? <pre>{document.content}</pre> : <p>这份材料会在相关执行阶段自动产生。</p>}{document.truncated ? <small>内容已按读取预算截断。</small> : null}</details>; })}</div>}</section>;
}

function ExecutionPanel({ query, project, task, onNavigate }: { readonly query: { isPending: boolean; isError: boolean; error: unknown; data: TaskExecutionView | undefined }; readonly project: string; readonly task: ProjectTask; readonly onNavigate: (href: string) => void }) {
  const [receipt, setReceipt] = useState("");
  const client = useQueryClient();
  const terminal = task.status === "done" || task.status === "archived";
  const executionKey = queryKeys.space.execution(project, task.id);
  const refreshKeys = [executionKey, queryKeys.space.candidates(project, task.id), queryKeys.space.task(project, task.id), queryKeys.space.taskBoard(), queryKeys.space.context(project, task.id), queryKeys.runtime.center(), queryKeys.today.overview()];
  const action = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: (result) => {
    const returnedAttempt = typeof result === "object" && result && "attempt" in result
      ? (result as { attempt?: Partial<TaskExecutionView["attempts"][number]> }).attempt : undefined;
    if (returnedAttempt?.attempt_id) client.setQueryData<TaskExecutionView>(executionKey, (current) => current ? {
      ...current,
      attempts: current.attempts.map((attempt) => attempt.attempt_id === returnedAttempt.attempt_id ? { ...attempt, ...returnedAttempt } : attempt),
    } : current);
    setReceipt("权威已确认，执行材料已刷新。");
    void invalidateAfterReceipt(refreshKeys);
  } });
  // Candidate discovery only serves the unbound state. Once a Task already
  // owns a Session, the candidate list cannot produce an action and its
  // authority read only competes with execution control and context refreshes.
  const candidates = useQuery({ ...spaceQueries.candidates(project, task.id),
    enabled: !terminal && query.data?.bindings.length === 0 && query.data.resources.availability === "available" });
  const data = query.data;
  return <section className="oc-m5-execution"><header><span>ATTEMPT / SESSION</span><strong>{data?.partial ? "部分可见" : "执行链路"}</strong></header>
    {query.isPending ? <p>正在读取执行事实…</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "执行事实不可达"}</p> : <>
      <div className="oc-m5-execution-stats"><span>{data?.attempts.length ?? 0}<small>Attempts</small></span><span>{data?.bindings.length ?? 0}<small>Sessions</small></span><span>{data?.resources.agents.length ?? 0}<small>Agents</small></span></div>
      {data?.bindings.map((join) => { const active = join.binding.collaboration_state === "active" || join.binding.origin === "automation"; return <article key={join.binding.binding_id} data-collaboration={active ? "active" : "pending"}><strong>{join.session?.title ?? join.binding.provider_session_ref}</strong><small>{join.session?.status ?? join.availability ?? "unknown"} · {join.usage?.total_tokens ?? "—"} tokens</small><button type="button" onClick={() => onNavigate(agentExecutionHref(join.binding.provider_session_ref, project, task.id, join.binding.origin))}>打开 Session 现场</button>{join.binding.released_at ? <span>已释放</span> : join.binding.origin === "automation" ? <span>由自动化管理 · Task 协作已生效</span> : <div className="oc-m6-session-actions">{active ? <span>Task 协作已生效</span> : <button type="button" disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.activateSession(join.binding.binding_id, join.binding.revision))}>进入 Task 协作</button>}<button type="button" disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.releaseSession(join.binding.binding_id, join.binding.revision))}>释放绑定</button></div>}</article>; })}
      {data?.attempts.map((attempt) => { const human = attempt.control_mode === "human_control"; const transient = attempt.control_mode === "takeover_requested" || attempt.control_mode === "return_requested"; const active = attempt.outcome === "active"; return <article key={attempt.attempt_id}><strong>自动执行 · {attempt.outcome === "succeeded" ? "已完成" : attempt.outcome === "blocked" ? "已阻塞" : human ? "人工处理中" : "运行中"}</strong><small>{attempt.outcome_reason || `控制版本 ${attempt.control_revision}`}</small>{!terminal && active ? <button type="button" disabled={action.isPending || transient} onClick={() => action.mutate(() => spaceApi.controlAttempt(attempt.attempt_id, human ? "return" : "takeover", attempt.control_revision))}>{transient ? "正在切换控制权…" : human ? "归还自动控制" : "人工接管"}</button> : null}</article>; })}
      {!terminal && !data?.bindings.length && data?.resources.agents.map((agent) => <button type="button" className="oc-m5-start-session" key={agent.ref} disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.createSession(project, task.id, { request_id: crypto.randomUUID(), provider_agent_ref: agent.ref, dispatch_initial: false }))}>以 {agent.name ?? agent.ref} 创建 Session</button>)}
      {!terminal && candidates.data?.sessions.filter((session) => session.selectable).slice(0, 4).map((session) => <button type="button" className="oc-m5-start-session" key={session.ref} disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.attachSession(project, task.id, session.ref))}>绑定已有 Session · {session.title ?? session.ref}</button>)}
    </>}{action.isError ? <p role="alert">{action.error instanceof Error ? action.error.message : "执行操作失败"}</p> : null}{receipt ? <p role="status">{receipt}</p> : null}</section>;
}

function ProjectDagMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const task = route.params.task ?? "";
  const [draft, setDraft] = useState(task);
  useEffect(() => setDraft(task), [task]);
  const dag = useQuery({ ...spaceQueries.taskDag(project.slug, task), enabled: /^\d+$/.test(task) });
  const selectedId = route.params.sel ?? dag.data?.selected_id ?? task;
  const selected = dag.data?.cards.find((card) => card.id === selectedId);
  const upstream = dag.data?.links.filter((link) => link.child === selectedId).map((link) => link.parent) ?? [];
  const downstream = dag.data?.links.filter((link) => link.parent === selectedId).map((link) => link.child) ?? [];
  const rootTask = dag.data?.root_id ?? task;
  const mutation = useMutation({ mutationFn: (request: TaskMutationRequest) => spaceApi.mutateTask(project.slug, request), onSuccess: async () => invalidateAfterReceipt([queryKeys.space.taskBoard(), queryKeys.space.taskDag(project.slug, task)]) });
  return <F7GraphObjectDetail label="项目工作 · 执行 DAG" state={dag.isError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "work", { work_view: "dag", ...(task ? { task } : {}), ...(route.params.sel ? { sel: route.params.sel } : {}) }, route), detailParam: "sel", detailPresentation: "split", detailPersistent: true, selectionActive: Boolean(selected), restorationKey: "task-dag-title", parent: { href: projectHref(project.slug, "work", rootTask ? { task: rootTask } : undefined, route), label: "返回工作看板", restorationKey: `task:${rootTask}` } }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="work" onNavigate={onNavigate} /><WorkViewTabs project={project.slug} route={route} current="dag" task={rootTask} onNavigate={onNavigate} /></div>}
    toolbar={<form className="oc-m5-task-toolbar oc-m5-dag-toolbar" onSubmit={(event) => { event.preventDefault(); if (/^\d+$/.test(draft)) onNavigate(projectHref(project.slug, "work", { work_view: "dag", task: draft, sel: draft }, route)); }}><label><span>任务编号</span><input inputMode="numeric" pattern="[0-9]+" value={draft} onChange={(event) => setDraft(event.target.value)} placeholder="例如 305" /></label><button disabled={!/^\d+$/.test(draft)}>打开执行 DAG</button></form>}
    primary={<section className="oc-m5-dag-workspace" id="task-dag-title" tabIndex={-1}>{!task ? <div className="oc-m5-dag-empty"><strong>从看板选择一件工作</strong><p>DAG 展示这个 Project 中一件完整工作的上下游执行关系。</p></div> : dag.isPending ? <div className="oc-m5-dag-empty"><strong>正在读取完整 DAG…</strong></div> : dag.isError ? <div className="oc-m5-dag-empty" role="alert"><strong>这件工作的 DAG 未能完整读取</strong><p>{dag.error instanceof Error ? dag.error.message : "请核实 Task 编号。"}</p></div> : <TaskDagCanvas graph={dag.data} selectedId={selectedId} onSelect={(id) => onNavigate(projectHref(project.slug, "work", { work_view: "dag", task, sel: id }, route))} />}</section>}
    detail={selected && dag.data ? <TaskDetail task={selected} project={project.slug} busy={mutation.isPending} onMutate={(request) => mutation.mutate(request)} onNavigate={onNavigate} relation={{ upstream, downstream, root: selected.id === dag.data.root_id }} /> : <aside className="oc-m5-task-empty"><span>执行 TASK</span><h2>选择一个执行节点</h2><p>这里查看依赖、协作材料、Session 和自动执行现场。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Project", value: project.slug }, { label: "Contract", value: "one Root Task dependency closure" }, { label: "Limit", value: "100, explicit overflow" }]} />} />;
}

function ProjectAutomationMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const readiness = useQuery(runtimeQueries.projectReadiness(project.slug));
  const definitionRef = `project://${project.slug}/context/resources/automation.md`;
  const definition = useQuery(spaceQueries.resourceBody(project.slug, definitionRef));
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  useEffect(() => setDraft(definition.data?.content ?? `# ${project.title} 自动化\n\n## 触发条件\n\n## 执行动作\n\n## 验收与人工介入\n`), [definition.data?.content, project.title]);
  const saveDefinition = useMutation({
    mutationFn: () => spaceApi.writeResource(project.slug, definitionRef, draft, definition.data?.etag),
    onSuccess: async () => { setEditing(false); await client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(project.slug, definitionRef) }); },
  });
  const policy = readiness.data?.policy;
  const savePolicy = useMutation({
    mutationFn: (enabled: boolean) => runtimeApi.automation(project.slug, {
      enabled, max_concurrency: policy?.max_concurrency ?? 1,
      ...(policy?.default_runner_ref ? { default_runner_ref: policy.default_runner_ref } : {}),
      ...(policy ? { expected_revision: policy.revision } : {}),
    }),
    onSuccess: async () => invalidateAfterReceipt([queryKeys.runtime.projectReadiness(project.slug), queryKeys.runtime.center()]),
  });
  const workspaceReady = policy?.workspace?.verification === "confirmed" && policy.workspace.lifecycle_state !== "retired";
  const runnerReady = readiness.data?.runner?.availability === "ready";
  return <F2ObjectWorkspace label="项目工作 · 自动化" state={readiness.isError ? "partial" : sourceState(page)} route={{ canonicalHref: projectHref(project.slug, "work", { work_view: "automation" }, route), restorationKey: "project-automation-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="work" onNavigate={onNavigate} /><WorkViewTabs project={project.slug} route={route} current="automation" onNavigate={onNavigate} /></div>}
    primary={<section className="oc-project-automation" id="project-automation-title" tabIndex={-1}>
      <header><span>PROJECT AUTOMATION</span><h2>这个项目如何持续运行</h2><p>定义留在项目资料中；工作区、Runner 与执行状态继续由现有运行 authority 管理。</p></header>
      <ol className="oc-project-automation__route" aria-label="自动化执行链路">
        <li data-ready={Boolean(definition.data) || undefined}><span>01</span><strong>定义</strong><small>{definition.data ? "已保存" : "待补充"}</small></li>
        <li data-ready={workspaceReady || undefined}><span>02</span><strong>工作区</strong><small>{workspaceReady ? "已确认" : "未就绪"}</small></li>
        <li data-ready={runnerReady || undefined}><span>03</span><strong>Runner</strong><small>{runnerReady ? "可用" : "未就绪"}</small></li>
        <li data-ready={readiness.data?.ready || undefined}><span>04</span><strong>执行</strong><small>{readiness.data?.ready ? "可派发" : "暂停"}</small></li>
      </ol>
      <article className="oc-project-automation__definition"><header><div><span>项目内定义</span><strong>resources/automation.md</strong></div>{!editing ? <button type="button" onClick={() => setEditing(true)}>{definition.data ? "编辑说明" : "创建说明"}</button> : null}</header>
        {editing ? <><textarea aria-label="自动化说明" rows={16} value={draft} onChange={(event) => setDraft(event.target.value)} /><div><button type="button" disabled={saveDefinition.isPending || !draft.trim()} onClick={() => saveDefinition.mutate()}>保存项目定义</button><button type="button" onClick={() => { setEditing(false); setDraft(definition.data?.content ?? draft); }}>取消</button></div></> : definition.isPending ? <p>正在读取项目定义…</p> : definition.data ? <pre>{definition.data.content}</pre> : <p>尚未定义。这里先用普通项目文本描述触发条件、动作、验收与人工介入，不引入新的自动化模型。</p>}
        {saveDefinition.isError ? <p role="alert">{saveDefinition.error instanceof Error ? saveDefinition.error.message : "自动化说明保存失败"}</p> : null}
      </article>
    </section>}
    detail={<aside className="oc-project-automation__policy"><span>运行策略</span>{readiness.isPending ? <p>正在读取自动化就绪度…</p> : readiness.isError || !policy ? <p role="alert">自动化运行配置暂不可达。</p> : <><strong>{readiness.data.ready ? "可以自动派发" : "尚未就绪"}</strong><dl><div><dt>项目开关</dt><dd>{policy.enabled ? "已开启" : "已关闭"}</dd></div><div><dt>最大并发</dt><dd>{policy.max_concurrency}</dd></div><div><dt>默认 Runner</dt><dd>{readiness.data.runner?.name ?? policy.default_runner_ref ?? "未选择"}</dd></div><div><dt>工作区</dt><dd>{policy.workspace?.workspace ?? "未绑定"}</dd></div></dl><button type="button" disabled={savePolicy.isPending} onClick={() => savePolicy.mutate(!policy.enabled)}>{policy.enabled ? "暂停项目自动执行" : "开启项目自动执行"}</button></>}{savePolicy.isError ? <p role="alert">{savePolicy.error instanceof Error ? savePolicy.error.message : "自动化策略保存失败"}</p> : null}<button type="button" onClick={() => onNavigate(`/cockpit?v=agent&agent_view=automation&automation_view=projects&project=${encodeURIComponent(project.slug)}`)}>在 Agent 中打开自动化 →</button></aside>}
    evidence={<EvidenceFooter observedAt={readiness.data?.observed_at ?? page.observed_at} items={[{ label: "Definition", value: definitionRef }, { label: "Runtime", value: "existing project automation policy" }, { label: "Ready", value: readiness.data?.ready ? "yes" : "no" }]} />} />;
}

function ProjectWorkMaterial(props: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (props.route.params.work_view === "dag") return <ProjectDagMaterial {...props} />;
  if (props.route.params.work_view === "automation") return <ProjectAutomationMaterial {...props} />;
  return <ProjectBoardMaterial {...props} />;
}

function ProjectSurface({ page, route, surfaceId, onNavigate }: { readonly page: ResourcePage; readonly route: RouteSnapshot; readonly surfaceId: string; readonly onNavigate: (href: string) => void }) {
  const slug = objectId(route, "project"); const project = findProject(page, slug);
  if (!project) return <PageFailure error={new Error(`Project ${slug} 不存在或当前身份不可见。`)} onRetry={() => onNavigate("/cockpit?v=map&kind=projects")} />;
  if (surfaceId === "space.project.intent-extension") return <IntentMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.content") return route.params.content_view === "review" ? <ProjectKnowledgeMaterial page={page} project={project} route={route} onNavigate={onNavigate} /> : <ProjectResourcesMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.work") return <ProjectWorkMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  return <ProjectOverview page={page} project={project} route={route} onNavigate={onNavigate} />;
}

function ProjectRouteStateSurface({ projects, project, route, surfaceId, state, onRetry, onNavigate }: {
  readonly projects: readonly ProjectCard[];
  readonly project: ProjectCard;
  readonly route: RouteSnapshot;
  readonly surfaceId: string;
  readonly state: "loading" | "error";
  readonly onRetry?: () => void;
  readonly onNavigate: (href: string) => void;
}) {
  const current = surfaceId === "space.project.content" ? "content"
    : surfaceId === "space.project.work" ? "work" : "overview";
  return <F2ObjectWorkspace label="项目页面" state={state}
    route={{ canonicalHref: projectHref(project.slug, current === "overview" ? undefined : current, undefined, route), restorationKey: "project-object-title", parent: projectParent(route, project.slug) }}
    onNavigate={onNavigate}
    {...(onRetry ? { onRetry } : {})}
    identity={<ProjectIdentity projects={projects} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current={current} onNavigate={onNavigate} />} />;
}

export function M5SpaceSurface({ surfaceId, route, onNavigate }: M5SpaceSurfaceProps) {
  const project = objectId(route, "project"); const isObject = Boolean(project);
  const identityOnly = surfaceId === "space.project.content" || surfaceId === "space.project.work";
  const index = useInfiniteQuery({ ...spaceQueries.index(route.params.tag ?? "", route.params.q ?? ""), enabled: !isObject });
  const resource = useQuery({
    ...spaceQueries.resource("project", project, identityOnly ? "identity" : undefined),
    enabled: isObject,
    placeholderData: keepPreviousData,
  });
  const lastResourcePage = useRef<ResourcePage | undefined>(undefined);
  useEffect(() => {
    if (resource.data && !resource.isPlaceholderData) lastResourcePage.current = resource.data;
  }, [resource.data, resource.isPlaceholderData]);
  const indexProjects = index.data?.pages.flatMap((value) => value.projects) ?? [];
  const { hasNextPage: indexHasNextPage, isFetchingNextPage: indexIsFetchingNextPage, fetchNextPage: fetchIndexNextPage } = index;
  useEffect(() => {
    if (!isObject && indexHasNextPage && !indexIsFetchingNextPage) void fetchIndexNextPage();
  }, [isObject, indexHasNextPage, indexIsFetchingNextPage, fetchIndexNextPage]);
  if (!isObject) {
    if (index.isPending) return <ColdPageLoading />;
    if (index.isError) return <PageFailure error={index.error} onRetry={() => void index.refetch()} />;
    const first = index.data.pages[0]!;
    const page: SpaceIndexPage = { ...first,
      projects: index.data.pages.flatMap((value) => value.projects),
      count: index.data.pages.reduce((sum, value) => sum + value.count, 0),
      next_cursor: index.data.pages.at(-1)?.next_cursor ?? null };
    const paging = { hasMore: Boolean(index.hasNextPage), loadingMore: index.isFetchingNextPage, onMore: () => void index.fetchNextPage() };
    return <ProjectWorkspace projects={page.projects} selected="" route={route} onNavigate={onNavigate}><ProjectIndex page={page} route={route} {...paging} /></ProjectWorkspace>;
  }
  if (resource.isPending) {
    const selectedProject = indexProjects.find((candidate) => candidate.slug === project);
    if (!selectedProject) return <ColdPageLoading />;
    return <ProjectWorkspace projects={indexProjects} selected={project} route={route} onNavigate={onNavigate}>
      <ProjectRouteStateSurface projects={indexProjects} project={selectedProject} route={route} surfaceId={surfaceId} state="loading" onNavigate={onNavigate} />
    </ProjectWorkspace>;
  }
  if (resource.isError) {
    const continuityPage = resource.data ?? lastResourcePage.current;
    const continuityProjects = continuityPage ? allProjects(continuityPage) : indexProjects;
    const selectedProject = continuityProjects.find((candidate) => candidate.slug === project);
    if (!selectedProject) return <PageFailure error={resource.error} onRetry={() => void resource.refetch()} />;
    return <ProjectWorkspace projects={continuityProjects} selected={project} route={route} onNavigate={onNavigate}>
      <ProjectRouteStateSurface projects={continuityProjects} project={selectedProject} route={route} surfaceId={surfaceId} state="error" onRetry={() => void resource.refetch()} onNavigate={onNavigate} />
    </ProjectWorkspace>;
  }
  const page = resource.data!;
  const selectedProject = findProject(page, project);
  return <ProjectWorkspace projects={allProjects(page)} selected={project} route={route} onNavigate={onNavigate}>
    {resource.isPlaceholderData && selectedProject
      ? <ProjectRouteStateSurface projects={allProjects(page)} project={selectedProject} route={route} surfaceId={surfaceId} state="loading" onNavigate={onNavigate} />
      : <ProjectSurface page={page} route={route} surfaceId={surfaceId} onNavigate={onNavigate} />}
  </ProjectWorkspace>;
}
