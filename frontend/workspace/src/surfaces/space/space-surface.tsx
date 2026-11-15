import { useEffect, useRef, useState, type FormEvent } from "react";
import { keepPreviousData, useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { formatRoute, patchRoute, type RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectIntentGraph, ProjectIntentNode } from "@oc/contract/authority-read";
import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import { PROJECT_DOCUMENT_GENRES, type ProjectDocumentEntry, type ProjectDocumentGenre,
  type ProjectDocumentPolicy } from "@oc/contract/project-documents";
import type { KnowledgePromotion } from "@oc/contract/project-knowledge";
import { F2ObjectWorkspace, F3IndexReader, F4HierarchyBrowser } from "@/floorplans";
import { EvidenceFooter, IdentityBand, SectionNavigation, ViewNavigation } from "@/ui";
import { invalidateAfterReceipt, queryKeys, spaceApi, spaceQueries, useSeen } from "@/query";
import { ProjectWorkspace } from "./project-directory";
import { ModuleActions } from "../actions";
import "./space-surface.css";
import { FileDropReview } from "@/ui/patterns/FileDropReview";
import { MAX_RESOURCE_WRITE_BYTES } from "@/query/views/authority";

export interface M5SpaceSurfaceProps {
  readonly surfaceId: string;
  readonly route: RouteSnapshot;
  readonly onNavigate: (href: string) => void;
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

function projectHref(slug: string, tab?: "content", detail?: Record<string, string>, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "projects", obj: `project:${slug}` });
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

function projectIndexHref(context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "projects" });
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
  const params = new URLSearchParams({ v: "projects", tag });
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
  return <section className="oc-m5-state" role="alert"><h1>权威数据没有到达</h1>
    <p>{error instanceof Error ? error.message : "无法读取这个工作面。"}</p><button type="button" onClick={onRetry}>重新读取</button></section>;
}

// Cold entry only. Route-to-route loading belongs to the active Floorplan so
// navigation, identity and directory context remain mounted.
function ColdPageLoading() {
  return <section className="oc-m5-state" aria-busy="true"><h1>正在组合工作面</h1><p>等待各权威返回，不提前填入猜测值。</p></section>;
}

/** A Project's Tasks live in Work, filtered by this Project (ADR 0156). */
function projectWorkHref(project: string): string {
  return `/cockpit?${new URLSearchParams({ v: "work", project }).toString()}`;
}

function MaterialNav({ project, route, current, onNavigate }: {
  readonly project: string; readonly route: RouteSnapshot; readonly current: "overview" | "content"; readonly onNavigate: (href: string) => void;
}) {
  const tabs = [["overview", "概况", projectHref(project, undefined, undefined, route)],
    ["content", "内容", projectHref(project, "content", undefined, route)]] as const;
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
    <h1>选择一个项目</h1><p>从项目目录里选择一个项目，查看它的概况和内容。上级项目和子项目都是完整的项目；项目的任务在「工作」里按项目筛选。</p>
    {route.params.tag ? <p role="status">当前标签筛选：<strong>#{route.params.tag}</strong></p> : null}
    <dl><div><dt>项目</dt><dd>{projects.length}{hasMore ? ` / ${page.total}` : ""}</dd></div><div><dt>顶层项目</dt><dd>{roots}</dd></div></dl>
    {hasMore ? <button type="button" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载全部项目…" : "继续加载项目目录"}</button> : null}
    <aside><strong>怎么新建项目</strong><p>让已接入的 Agent 创建：告诉它项目名称和它属于哪个上级项目，创建后会出现在目录里。</p></aside>
  </section>;
}

function ProjectIdentity({ projects, project }: { readonly projects: readonly ProjectCard[]; readonly project: ProjectCard }) {
  const parent = project.parent ? projects.find((item) => item.slug === project.parent) : undefined;
  return <IdentityBand eyebrow={`Project · ${project.slug}`} title={project.title}
    meta={<span>{parent ? `${parent.title} / ` : "根项目 · "}{project.types.length ? `类型 ${project.types.join(" + ")}` : "普通项目"}{project.tags.length ? ` · ${project.tags.map((tag) => `#${tag}`).join(" · ")}` : ""}</span>}
    actions={<ModuleActions module="project" target={{ kind: "project", id: project.slug, title: project.title }} />} />;
}

function ProjectOverview({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const parent = project.parent ? allProjects(page).find((item) => item.slug === project.parent) : undefined;
  const publishedRoles = new Set((page.team.portal?.roster ?? []).map((role) => role.name));
  const unresolvedTypes = project.types.filter((type) => !publishedRoles.has(type));
  return <F2ObjectWorkspace label="项目概况 · 状态" state={unresolvedTypes.length ? "partial" : sourceState(page)} route={{ canonicalHref: projectHref(project.slug, undefined, undefined, route), restorationKey: "project-object-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="overview" onNavigate={onNavigate} /><OverviewViewTabs project={project.slug} route={route} current="status" onNavigate={onNavigate} /></div>}
    primary={<article className="oc-m5-project-overview" id="project-object-title" tabIndex={-1}>
      <section className="oc-project-summary"><h2>{project.description ?? "尚未填写项目说明"}</h2><p>{parent ? `${parent.title} / ${project.title}` : project.title}</p></section>
      <section className="oc-m5-readings"><div><small>运行</small><strong>{valueOrUnknown(project.running)}</strong></div><div><small>阻塞</small><strong data-alert={(project.blocked ?? 0) > 0 || undefined}>{valueOrUnknown(project.blocked)}</strong></div><div><small>就绪</small><strong>{valueOrUnknown(project.ready)}</strong></div><div><small>实例</small><strong>{project.instances?.length ?? 0}</strong></div></section>
      {project.instances?.length ? <section className="oc-m5-instance-list">{project.instances.map((instance) => <div key={`${instance.kind}:${instance.name}`}><strong>{instance.name}</strong><small>{instance.state === "blocked" ? "阻塞" : instance.state === "running" ? "进行中" : instance.state === "ready" ? "就绪" : instance.state === "dead" ? "已停止" : instance.state}</small><p>{instance.detail ?? "没有更多说明"}</p></div>)}</section> : null}
      <aside className="oc-m5-object-facts"><span>目录信息</span><dl><div><dt>上级项目</dt><dd>{parent?.title ?? "根项目"}</dd></div><div><dt>任务</dt><dd><a href={projectWorkHref(project.slug)} onClick={(event) => { event.preventDefault(); onNavigate(projectWorkHref(project.slug)); }}>在工作中查看 →</a></dd></div><div><dt>可见范围</dt><dd>{project.exposure === "private" ? "私有" : project.exposure === "public" ? "公开" : project.exposure ?? "未声明"}</dd></div><div><dt>状态</dt><dd>{project.status === "active" ? "进行中" : project.status === "archived" ? "已归档" : project.status === "paused" ? "已暂停" : project.status}</dd></div></dl><div className="oc-m5-project-tags" aria-label="项目类型">{project.types.length ? project.types.map((type) => publishedRoles.has(type) ? <button key={type} type="button" onClick={() => onNavigate(`/cockpit?v=team&obj=role:${encodeURIComponent(type)}`)}>类型 · {type}</button> : <span key={type} role="status">阻断 · 缺少 team/{type}</span>) : <span>普通项目</span>}</div><div className="oc-m5-project-tags" aria-label="项目标签">{project.tags.length ? project.tags.map((tag) => <button key={tag} type="button" onClick={() => onNavigate(projectTagHref(tag, route))}>#{tag}</button>) : <span>无标签</span>}</div></aside>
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
  return <article className="oc-m5-reader"><h2>{label}</h2>{query.isPending ? <p>{empty}</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "正文读取失败"}</p> : query.data?.content ? <pre>{query.data.content}</pre> : <p>这份材料没有正文。</p>}{query.data?.truncated ? <small>正文已由权威按预算截断。</small> : null}</article>;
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
    {policy.isPending ? <p>正在读取保存规则…</p> : (policy.isError && policy.data === undefined) || !draft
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
    | { action: "upload"; ref: string; file: File }
    | { action: "move"; source: string; target: string; expectedEtag: string }
    | { action: "trash"; path: string; expectedEtag: string; name: string; parent: string }
    | { action: "restore"; trashId: string; parent: string; collection: "notes" | "resources" };
  const mutate = useMutation({
    mutationFn: async (request: Mutation, operation) => {
      if (request.action === "mkdir") return spaceApi.mkdirResource(project.slug, request.path);
      if (request.action === "write") return spaceApi.writeResource(project.slug, request.ref, request.body, request.expectedEtag);
      if (request.action === "upload") {
        if (request.file.size > MAX_RESOURCE_WRITE_BYTES) throw new Error("文件超过当前接口的上传限制，请拆分后再上传。");
        const content = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = () => reject(reader.error);
          reader.onload = () => {
            if (typeof reader.result !== "string" || !reader.result.includes(",")) { reject(new Error("未能读取文件，请重新选择。")); return; }
            resolve(reader.result.slice(reader.result.indexOf(",") + 1));
          };
          reader.readAsDataURL(request.file);
        });
        return operation.run(() => spaceApi.uploadResource(project.slug, request.ref, content));
      }
      if (request.action === "move") return spaceApi.moveResource(project.slug, request.source, request.target, request.expectedEtag);
      if (request.action === "trash") return spaceApi.trashResource(project.slug, request.path, request.expectedEtag);
      return spaceApi.restoreResource(project.slug, request.collection, request.trashId);
    },
    onSuccess: async (result, request, _context, operation) => {
      if (request.action === "mkdir") {
        setDirectoryName(""); setCreatingDirectory(false); await refresh(directory);
      } else if (request.action === "write" || request.action === "upload") {
        setEditing(false); await refresh(directory);
        await operation.run(() => client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(project.slug, request.ref) }));
        operation.run(() => onNavigate(contentHref({ path: directory, doc: result.ref })));
      } else if (request.action === "move") {
        const parent = resourceParent(request.target); await refresh(directory, parent);
        operation.run(() => onNavigate(contentHref({ path: parent, doc: result.ref })));
      } else if (request.action === "trash") {
        const collection = request.path.split("/")[0] === "notes" ? "notes" : "resources";
        setReceipt({ trashId: result.trash_id!, name: request.name, parent: request.parent, collection });
        await refresh(request.parent);
        operation.run(() => onNavigate(contentHref(request.parent ? { path: request.parent } : undefined)));
      } else {
        setReceipt(null); await refresh(request.parent);
      }
    },
  });
  const open = (entry: ProjectDocumentEntry) => {
    if (entry.kind === "file") onNavigate(contentHref({ ...(directory ? { path: directory } : {}), doc: entry.ref }));
    else onNavigate(contentHref({ path: resourceRelative(project.slug, entry.ref) }));
  };
  return <F3IndexReader label={view === "documents" ? "项目内容 · 长期文档" : "项目内容 · 项目资料"} state={(listing.isError && listing.data === undefined) ? "partial" : sourceState(page)} route={{ canonicalHref: contentHref(), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "project-resources-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="content" onNavigate={onNavigate} /><ContentViewTabs project={project.slug} route={route} current={view} onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-resource-toolbar">
      <FileDropReview enabled={writable && !query.trim() && (directory === "resources" || directory.startsWith("resources/"))}
        target={`${project.slug} / ${directory}`} validate={(file) => !file.name || /[/\\]/.test(file.name) || file.name.includes("\0") ? "文件名无效，请使用普通文件名。"
          : file.size > MAX_RESOURCE_WRITE_BYTES ? "文件超过当前接口的上传限制，请拆分后再上传。" : null}
        onConfirm={(file) => mutate.mutateAsync({ action: "upload", ref: `project://${project.slug}/context/${directory}/${file.name}`, file })} />
      <label className="oc-m5-query"><span>搜索项目云端内容</span><input type="search" value={query} onChange={(event) => replaceSurfaceHref(patchRoute(formatRoute(route), { q: event.target.value || null, doc: null }).href)} placeholder="跨项目资料、长期文档与任务材料搜索" /></label>{writable ? <><button type="button" onClick={() => setCreatingDirectory((value) => !value)}>新建目录</button>{directory === "resources" || directory.startsWith("resources/") ? <label className="oc-m5-resource-upload">上传内容<input type="file" disabled={mutate.isPending} onChange={(event) => {
      const file = event.currentTarget.files?.[0];
      if (!file) return;
      const target = `${directory}/${file.name}`;
      mutate.mutate({ action: "upload", ref: `project://${project.slug}/context/${target}`, file });
      event.currentTarget.value = "";
    }} /></label> : null}{currentDirectoryEntry?.etag ? <button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "trash", path: directory, expectedEtag: currentDirectoryEntry.etag!, name: currentDirectoryEntry.name, parent: parentDirectory })}>回收当前目录</button> : null}</> : <span>{view === "documents" ? "长期文档按项目保存规则路由" : "进入“项目资料”目录后可管理内容"}</span>}</div>}
    secondary={<section className="oc-m5-resource-tree" aria-label="项目内容目录"><header><button type="button" onClick={() => onNavigate(contentHref())}>{project.title}</button>{parts.map((part, index) => <button type="button" key={`${part}:${index}`} onClick={() => onNavigate(contentHref({ path: parts.slice(0, index + 1).join("/") }))}>/ {part}</button>)}</header>
      {view === "documents" ? <ResourcePolicy project={project.slug} /> : null}
      {creatingDirectory && writable ? <form className="oc-m5-resource-create" onSubmit={(event: FormEvent) => { event.preventDefault(); const name = directoryName.trim(); if (name) mutate.mutate({ action: "mkdir", path: `${directory}/${name}` }); }}><label>新目录名<input required value={directoryName} onChange={(event) => setDirectoryName(event.target.value)} /></label><button type="submit" disabled={mutate.isPending}>创建</button></form> : null}
      {receipt ? <aside className="oc-m5-resource-undo" role="status"><span>本次会话可撤销</span><strong>{receipt.name}</strong><button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "restore", trashId: receipt.trashId, parent: receipt.parent, collection: receipt.collection })}>恢复</button></aside> : null}
      {mutate.isError ? <p role="alert">{mutate.error instanceof Error ? mutate.error.message : "内容操作失败"}</p> : null}
      {listing.isPending ? <p>正在读取项目目录…</p> : (listing.isError && listing.data === undefined) ? <p role="alert">{listing.error instanceof Error ? listing.error.message : "项目目录读取失败"}</p> : entries.length ? <div>{entries.map((entry) => <article key={entry.ref}><button type="button" disabled={entry.enabled === false} aria-current={entry.ref === selected || undefined} onClick={() => open(entry)}><span>{resourceKind(entry)}</span><strong>{entry.name}</strong><small>{entry.enabled === false ? "未启用" : entry.location === "project-git" ? "项目 Git" : entry.bytes == null ? "" : `${entry.bytes} B`}</small></button>{writable && entry.etag ? <button type="button" aria-label={`回收 ${entry.name}`} disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "trash", path: resourceRelative(project.slug, entry.ref), expectedEtag: entry.etag!, name: entry.name, parent: directory })}>回收</button> : null}</article>)}</div> : <p>这个目录还没有资源。</p>}
    </section>}
    primary={<section className="oc-m5-resource-reader" id="project-resources-title" tabIndex={-1}>{query.trim() ? <section className="oc-m5-resource-results"><header><span>项目云端语义搜索</span><strong>{search.data?.count ?? 0} 条结果</strong></header>{search.isPending ? <p>正在检索项目内容…</p> : (search.isError && search.data === undefined) ? <p role="alert">{search.error instanceof Error ? search.error.message : "项目内容搜索失败"}</p> : !search.data?.hits.length ? <p>没有匹配的项目内容。</p> : search.data.hits.map((hit) => { const relative = resourceRelative(project.slug, hit.ref); const collection = relative.split("/")[0] ?? ""; const targetView = (PROJECT_DOCUMENT_GENRES as readonly string[]).includes(collection) ? "documents" : "library"; return <button type="button" key={hit.ref} onClick={() => onNavigate(projectHref(project.slug, "content", { ...(targetView === "documents" ? { content_view: "documents" } : {}), ...(relative ? { path: resourceParent(relative) } : {}), doc: hit.ref }, route))}><strong>{hit.name}</strong><p>{hit.snippet}</p><code>{hit.ref}</code></button>; })}</section> : listing.data?.kind === "external-listing" && listing.data.target ? <div className="oc-m5-git-target"><span>项目 Git</span><h2>{parts.at(-1) ?? "长期文档"}</h2><p>这类长期文档由 Agent 在项目工作区中直接维护。</p><code>{listing.data.target.relative_path}</code><dl><div><dt>工作区</dt><dd>{listing.data.target.workspace_ref ?? "尚未确认"}</dd></div><div><dt>机器</dt><dd>{listing.data.target.machine_ref ?? "尚未确认"}</dd></div></dl></div> : selected ? <article className="oc-m5-resource-document"><header><span>{view === "documents" ? "LONG-LIVED DOCUMENT" : "PROJECT MATERIAL"}</span><h2>{selected.split("/").at(-1) || "项目内容"}</h2><code>{selected}</code></header>{body.isPending ? <p>正在读取项目内容。</p> : (body.isError && body.data === undefined) ? <p role="alert">{body.error instanceof Error ? body.error.message : "正文读取失败"}</p> : editing ? <textarea aria-label="内容正文" rows={20} value={draftBody} onChange={(event) => setDraftBody(event.target.value)} /> : <pre>{body.data?.encoding === "base64" ? `[binary base64]\n${body.data.content}` : body.data?.content ?? ""}</pre>}{body.data?.truncated ? <small>正文已按读取预算截断，不能直接编辑。</small> : null}{view === "library" && ["notes", "resources"].some((collection) => selectedPath.startsWith(`${collection}/`)) && body.data && !body.data.truncated ? <div className="oc-m5-resource-actions">{body.data.encoding !== "base64" ? editing ? <><button type="button" disabled={mutate.isPending} onClick={() => mutate.mutate({ action: "write", ref: selected, body: draftBody, expectedEtag: body.data!.etag })}>保存</button><button type="button" onClick={() => { setEditing(false); setDraftBody(body.data!.content); }}>取消</button></> : <button type="button" onClick={() => setEditing(true)}>编辑</button> : <span>二进制文件保持原始字节，不在浏览器内编辑。</span>}<form onSubmit={(event: FormEvent) => { event.preventDefault(); const value = moveTarget.trim(); if (!value || !selectedEtag) return; const target = value.includes("/") ? value : `${resourceParent(selectedPath)}/${value}`; mutate.mutate({ action: "move", source: selectedPath, target, expectedEtag: selectedEtag }); }}><label>移动 / 归档到<input value={moveTarget} onChange={(event) => setMoveTarget(event.target.value)} placeholder={selectedPath} /></label><button type="submit" disabled={!moveTarget.trim() || !selectedEtag || mutate.isPending}>移动</button></form></div> : null}</article> : <div className="oc-m5-document-empty"><strong>{view === "documents" ? "选择一个长期文档分类" : "选择项目资料目录或文件"}</strong><p>{view === "documents" ? "产品、设计、决策、调研、运行手册与参考资料共享同一内容模型，并按项目策略保存。" : "项目资料只承载 notes 与 resources；任务上下文在“工作”的依赖图里。"}</p></div>}</section>}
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
      queryKeys.space.documents(project.slug, ""), queryKeys.hub.all,
    ]),
  });
  const pending = rows.filter((value) => value.state === "pending").length;
  return <F3IndexReader label="项目内容 · 待沉淀" state={(queue.isError && queue.data === undefined) ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "content", { content_view: "review" }, route), detailParam: "promotion", selectionActive: Boolean(selectedId), restorationKey: "project-knowledge-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity projects={allProjects(page)} project={project} />}
    tertiaryNavigation={<div className="oc-project-navigation-stack"><MaterialNav project={project.slug} route={route} current="content" onNavigate={onNavigate} /><ContentViewTabs project={project.slug} route={route} current="review" onNavigate={onNavigate} /></div>}
    toolbar={<div className="oc-m5-inline-stats"><span>{pending} 条等待确认</span><span>{rows.length} 条已载入</span><span>来源始终可追溯</span></div>}
    secondary={<section className="oc-m6-promotion-index" aria-label="待沉淀内容"><header><span>Task 产出</span><strong>待沉淀</strong></header>{queue.isPending ? <p>正在读取候选…</p> : !rows.length ? <p>Agent 暂未从 Task 提出长期项目内容。</p> : rows.map((value) => <button type="button" key={value.promotion_id} aria-current={value.promotion_id === selectedId || undefined} data-restoration-key={`promotion:${value.promotion_id}`} onClick={() => onNavigate(projectHref(project.slug, "content", { content_view: "review", promotion: value.promotion_id }, route))}><span>{promotionStateLabel[value.state]}</span><strong>{value.title}</strong><small>Task #{value.task_id} · {documentGenreLabels[value.genre].title}</small></button>)}{queue.hasNextPage ? <button type="button" disabled={queue.isFetchingNextPage} onClick={() => void queue.fetchNextPage()}>{queue.isFetchingNextPage ? "正在加载…" : "加载更多"}</button> : null}</section>}
    primary={<section className="oc-m6-promotion-detail" id="project-knowledge-title" tabIndex={-1}>{!selectedId ? <div className="oc-m5-document-empty"><strong>从左侧选择一条候选</strong><p>Agent 只提交经过筛选的 Task 发现；批准后才会成为项目长期文档。</p></div> : detail.isPending ? <p>正在读取候选正文与来源…</p> : (detail.isError && detail.data === undefined) || !selected ? <p role="alert">这条知识候选暂不可达。</p> : <><header><div><span>{promotionStateLabel[selected.state]} · {documentGenreLabels[selected.genre].title}</span><h2>{selected.title}</h2></div><code>{selected.target_ref}</code></header><dl><div><dt>来自</dt><dd>Task #{selected.task_id}</dd></div><div><dt>保存到</dt><dd>{selected.target_location === "project-resource" ? "项目内置内容" : "项目 Git"}</dd></div><div><dt>策略</dt><dd>Founder 确认 · v{selected.policy.version}</dd></div></dl><section><h3>候选正文</h3><pre>{detail.data?.draft?.content || "正文尚未返回。"}</pre></section><section><h3>来源</h3>{selected.source_refs.map((ref) => <code key={ref}>{ref}</code>)}</section>{selected.state === "pending" ? <div className="oc-m6-promotion-actions"><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("approve")}>批准并沉淀</button><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("reject")}>拒绝候选</button></div> : null}{selected.state === "approved" && selected.application_manifest ? <section className="oc-m6-promotion-manifest"><h3>等待 Agent 写入 Git</h3><code>{selected.application_manifest.relative_path}</code><p>Agent 按批准清单写入并提交后，通过 MCP 回传 commit 回执。</p></section> : null}{selected.state === "applied" ? <p role="status">已写入长期文档，来源引用随正文保留。</p> : null}{decide.isError ? <p role="alert">{decide.error instanceof Error ? decide.error.message : "审核操作失败"}</p> : null}</>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Candidate", value: selectedId || "not selected" }, { label: "Draft authority", value: selected?.draft_ref ?? "Task Context" }, { label: "Target authority", value: selected?.target_location ?? "Project policy" }]} />} />;
}

function ProjectSurface({ page, route, surfaceId, onNavigate }: { readonly page: ResourcePage; readonly route: RouteSnapshot; readonly surfaceId: string; readonly onNavigate: (href: string) => void }) {
  const slug = objectId(route, "project"); const project = findProject(page, slug);
  // Opening a project is looking at it: its "an Agent changed something" dot goes out.
  useSeen("project", project ? `project://${project.slug}` : null);
  if (!project) return <PageFailure error={new Error(`Project ${slug} 不存在或当前身份不可见。`)} onRetry={() => onNavigate("/cockpit?v=projects")} />;
  if (surfaceId === "projects.intent-extension") return <IntentMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "projects.content") return route.params.content_view === "review" ? <ProjectKnowledgeMaterial page={page} project={project} route={route} onNavigate={onNavigate} /> : <ProjectResourcesMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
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
  const current = surfaceId === "projects.content" ? "content" : "overview";
  return <F2ObjectWorkspace label="项目页面" state={state}
    route={{ canonicalHref: projectHref(project.slug, current === "overview" ? undefined : current, undefined, route), restorationKey: "project-object-title", parent: projectParent(route, project.slug) }}
    onNavigate={onNavigate}
    {...(onRetry ? { onRetry } : {})}
    identity={<ProjectIdentity projects={projects} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current={current} onNavigate={onNavigate} />} />;
}

export function M5SpaceSurface({ surfaceId, route, onNavigate }: M5SpaceSurfaceProps) {
  const project = objectId(route, "project"); const isObject = Boolean(project);
  const identityOnly = surfaceId === "projects.content";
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
    if ((index.isError && index.data === undefined)) return <PageFailure error={index.error} onRetry={() => void index.refetch()} />;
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
  if ((resource.isError && resource.data === undefined)) {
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
