import { useEffect, useState, type FormEvent } from "react";
import { useInfiniteQuery, useMutation, useQuery } from "@tanstack/react-query";
import { formatRoute, patchRoute, type RouteSnapshot } from "@cockpit/frontend-core";
import type { GoalCard, ProjectCard } from "@oc/contract/cockpit";
import type { ProjectIntentGraph, ProjectIntentNode } from "@oc/contract/authority-read";
import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { ProjectTask, TaskContextDocument, TaskMutationRequest, TaskStatus } from "@oc/contract/task";
import type { TaskExecutionView } from "@oc/contract/task-execution";
import { PROJECT_DOCUMENT_GENRES, type ProjectDocumentGenre,
  type ProjectDocumentPolicy } from "@oc/contract/project-documents";
import type { KnowledgePromotion } from "@oc/contract/project-knowledge";
import { PROJECT_CATEGORY_VALUES, type ProjectCreateRequest } from "@oc/contract/creation";
import { F2ObjectWorkspace, F3IndexReader, F3ListObject, F4HierarchyBrowser, F6BoardTaskObject } from "@/floorplans";
import { AccessibleIndex, EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { invalidateAfterReceipt, queryKeys, runtimeQueries, spaceApi, spaceQueries } from "@/query";
import { useTaskBoard } from "./task-board";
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

function objectId(route: RouteSnapshot, prefix: string): string {
  const raw = route.params.obj ?? "";
  return raw.startsWith(`${prefix}:`) ? raw.slice(prefix.length + 1) : "";
}

function replaceSurfaceHref(href: string): void {
  window.history.replaceState(null, "", href);
  window.dispatchEvent(new Event("cockpit-route-change"));
}

function projectHref(slug: string, tab?: "intent" | "memory" | "documents" | "knowledge" | "work", detail?: Record<string, string>, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects", obj: `project:${slug}` });
  for (const key of ["area", "dim", "group", "q"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  if (tab) params.set("ptab", tab);
  for (const [key, value] of Object.entries(detail ?? {})) if (value) params.set(key, value);
  return `/?${params.toString()}`;
}

function workbenchHref(session: string, project: string, task: string, origin: string): string {
  return `/?${new URLSearchParams({ v: "workbench", workbench: "execution", session, project, task, origin, entry: "project.task" }).toString()}`;
}

export function taskMemoryHref(project: string, root: string, task: string, doc?: string): string {
  const params = new URLSearchParams({ v: "map", kind: "memory", memory_view: "tasks", project, root, task });
  if (doc) params.set("doc", doc);
  return `/?${params.toString()}`;
}

function projectIndexHref(context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "projects" });
  for (const key of ["area", "dim", "group", "q"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  return `/?${params.toString()}`;
}

function projectParent(route: RouteSnapshot, slug: string) {
  return { href: projectIndexHref(route), label: "返回项目", restorationKey: `project:${slug}` } as const;
}

function goalHref(slug: string, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "goals", obj: `goal:${slug}` });
  for (const key of ["area", "q", "f"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  return `/?${params.toString()}`;
}

function goalsAreaHref(area?: string, context?: RouteSnapshot): string {
  const params = new URLSearchParams({ v: "map", kind: "goals" });
  if (area) params.set("area", area);
  for (const key of ["q", "f"] as const) {
    const value = context?.params[key];
    if (value) params.set(key, value);
  }
  return `/?${params.toString()}`;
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

function PageLoading() {
  return <section className="oc-m5-state" aria-busy="true"><span>COMPOSING</span><h1>正在组合工作面</h1><p>等待各权威返回，不提前填入猜测值。</p></section>;
}

function MaterialNav({ project, route, current, onNavigate }: {
  readonly project: string; readonly route: RouteSnapshot; readonly current: "overview" | "intent" | "memory" | "documents" | "knowledge" | "work"; readonly onNavigate: (href: string) => void;
}) {
  const tabs = [["overview", "概览", projectHref(project, undefined, undefined, route)], ["intent", "意图", projectHref(project, "intent", undefined, route)],
    ["memory", "记忆", projectHref(project, "memory", undefined, route)], ["documents", "文档", projectHref(project, "documents", undefined, route)],
    ["knowledge", "知识提升", projectHref(project, "knowledge", undefined, route)],
    ["work", "任务", projectHref(project, "work", undefined, route)]] as const;
  return <PageTabs label="项目材料" current={current} items={tabs.map(([id, label, href]) => ({ id, label, href }))} onNavigate={onNavigate} />;
}

function QueryInput({ value, onChange, label }: { readonly value: string; readonly onChange: (value: string) => void; readonly label: string }) {
  return <label className="oc-m5-query"><span>{label}</span><input type="search" value={value} onChange={(event) => onChange(event.target.value)} placeholder="名称、说明或归属" /></label>;
}

function ProjectCreator({ page, onCreated }: { readonly page: SpaceIndexPage; readonly onCreated: (slug: string) => void }) {
  const activeAreas = page.areas.filter((area) => area.status === "active");
  const activeGoals = page.goals.filter((goal) => goal.status === "active");
  const [draft, setDraft] = useState<ProjectCreateRequest>({ slug: "", title: "", content: "", area: activeAreas[0]?.slug ?? "", goals: [], category: "lab" });
  const [reviewing, setReviewing] = useState(false);
  const mutation = useMutation({ mutationFn: spaceApi.createProject, onSuccess: (value) => onCreated(value.slug) });
  const update = <K extends keyof ProjectCreateRequest>(key: K, value: ProjectCreateRequest[K]) => { setDraft((current) => ({ ...current, [key]: value })); setReviewing(false); };
  return <aside className="oc-m5-project-create"><header><span>NEW PROJECT</span><h2>建立能力落点</h2><p>先检查身份、归属与派活边界，再写入 Project Authority。</p></header>
    <form onSubmit={(event) => { event.preventDefault(); setReviewing(true); }}>
      <label>项目 ID<input required pattern="[a-z0-9][a-z0-9._~-]*" maxLength={64} value={draft.slug} onChange={(event) => update("slug", event.target.value.trimStart().toLowerCase())} /></label>
      <label>项目名称<input required maxLength={80} value={draft.title} onChange={(event) => update("title", event.target.value.trimStart())} /></label>
      <label>派活边界<textarea required maxLength={4000} rows={4} value={draft.content} onChange={(event) => update("content", event.target.value.trimStart())} /></label>
      <label>长期领域<select required value={draft.area} onChange={(event) => update("area", event.target.value)}>{activeAreas.map((area) => <option key={area.slug} value={area.slug}>{area.title} · {area.slug}</option>)}</select></label>
      <label>项目类别<select value={draft.category} onChange={(event) => update("category", event.target.value as ProjectCreateRequest["category"])}>{PROJECT_CATEGORY_VALUES.map((category) => <option key={category}>{category}</option>)}</select></label>
      {activeGoals.length ? <fieldset><legend>阶段目标（可选）</legend>{activeGoals.map((goal) => <label key={goal.slug}><input type="checkbox" checked={draft.goals.includes(goal.slug)} onChange={(event) => update("goals", event.target.checked ? [...draft.goals, goal.slug] : draft.goals.filter((item) => item !== goal.slug))} />{goal.title}</label>)}</fieldset> : null}
      <button type="submit" disabled={mutation.isPending}>预览创建</button>
    </form>
    {reviewing ? <section className="oc-m5-project-create-review" role="alertdialog" aria-label="确认创建项目"><strong>{draft.title}</strong><code>project:{draft.slug}</code><p>{draft.content}</p><dl><div><dt>领域</dt><dd>{draft.area}</dd></div><div><dt>类别</dt><dd>{draft.category}</dd></div><div><dt>目标</dt><dd>{draft.goals.length ? draft.goals.join(" · ") : "维护型项目"}</dd></div></dl><div><button type="button" onClick={() => setReviewing(false)}>返回修改</button><button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(draft)}>{mutation.isPending ? "正在创建…" : "确认创建"}</button></div></section> : null}
    {mutation.isError ? <p role="alert">{mutation.error instanceof Error ? mutation.error.message : "项目创建失败"}</p> : null}
  </aside>;
}

function ProjectIndex({ page, route, onNavigate, hasMore, loadingMore, onMore }: { readonly page: SpaceIndexPage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; readonly hasMore: boolean; readonly loadingMore: boolean; readonly onMore: () => void }) {
  const localQuery = route.params.q ?? "";
  const projects = page.projects;
  const visible = projects.filter((project) => `${project.title} ${project.slug} ${project.description ?? ""} ${project.area ?? ""}`.toLowerCase().includes(localQuery.trim().toLowerCase()));
  return <F3ListObject label="项目索引" state={sourceState(page)} route={{ canonicalHref: projectIndexHref(route), restorationKey: "project-index-title" }}
    identity={<IdentityBand eyebrow="Space · Projects" title="项目" meta={<span>{projects.length} 个能力落点 · {page.areas.length} 个长期领域</span>} />}
    toolbar={<QueryInput value={localQuery} onChange={(value) => replaceSurfaceHref(patchRoute(formatRoute(route), { q: value || null }).href)} label="筛选项目" />}
    primary={<div className="oc-m5-project-index" id="project-index-title" tabIndex={-1}>
      {!visible.length ? <p className="oc-m5-empty">当前筛选没有项目。</p> : visible.map((project, index) => {
        const area = page.areas.find((item) => item.slug === project.area);
        const href = projectHref(project.slug, undefined, undefined, route);
        return <a key={project.slug} href={href} data-restoration-key={`project:${project.slug}`} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>
          <span className="oc-m5-sequence">{String(index + 1).padStart(2, "0")}</span><div><small>{area?.title ?? "未归属领域"} · {project.category}</small><h2>{project.title}</h2>
          <p>{project.description ?? "项目声明暂时没有派活说明。"}</p></div><dl><div><dt>运行</dt><dd>{valueOrUnknown(project.running)}</dd></div>
          <div><dt>阻塞</dt><dd data-alert={(project.blocked ?? 0) > 0 || undefined}>{valueOrUnknown(project.blocked)}</dd></div><div><dt>就绪</dt><dd>{valueOrUnknown(project.ready)}</dd></div></dl></a>;
      })}{hasMore ? <button type="button" className="oc-m5-index-more" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载…" : `加载更多项目 · 已显示 ${projects.length} / ${page.total}`}</button> : null}</div>}
    detail={<><ProjectCreator page={page} onCreated={(slug) => onNavigate(projectHref(slug))} /><DecisionLegend /></>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Truth", value: "Project declarations + work authority" }, { label: "Unknown", value: "— 与 0 严格区分" }]} />} />;
}

function DecisionLegend() {
  return <aside className="oc-m5-legend"><span>DECISION SPINE</span><ol><li><strong>Identity</strong><p>这是谁，它负责什么。</p></li><li><strong>Gap</strong><p>什么事实值得现在判断。</p></li><li><strong>Next</strong><p>下一步进入哪份材料。</p></li><li><strong>Evidence</strong><p>判断由什么来源支撑。</p></li></ol></aside>;
}

function GoalIndex({ page, route, onNavigate, hasMore, loadingMore, onMore }: { readonly page: SpaceIndexPage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; readonly hasMore: boolean; readonly loadingMore: boolean; readonly onMore: () => void }) {
  const query = route.params.q ?? "";
  const requestedStatus = route.params.f;
  const status: "all" | GoalCard["status"] = requestedStatus && ["active", "done", "dropped"].includes(requestedStatus)
    ? requestedStatus as GoalCard["status"]
    : "all";
  const area = page.areas.find((item) => item.slug === route.params.area) ?? page.areas[0];
  const goals = page.goals.filter((goal) => goal.area === area?.slug);
  const visible = goals.filter((goal) => (status === "all" || goal.status === status)
    && `${goal.title} ${goal.slug} ${goal.why} ${goal.success.join(" ")}`.toLowerCase().includes(query.trim().toLowerCase()));
  if (!area) return <F3ListObject label="目标索引" state={sourceState(page)} route={{ canonicalHref: goalsAreaHref(), restorationKey: "goal-index-title" }}
    identity={<IdentityBand eyebrow="Space · Goals" title="目标" />}
    primary={<p className="oc-m5-empty" id="goal-index-title" tabIndex={-1}>权威确认当前没有领域定义。</p>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Truth", value: "Area declarations" }]} />} />;
  return <F3ListObject label="目标索引" state={sourceState(page)} route={{ canonicalHref: goalsAreaHref(area.slug, route), restorationKey: "goal-index-title" }}
    identity={<IdentityBand eyebrow={`Space · Goals / ${area.slug}`} title={area.title} meta={<span>{goals.length} 个阶段目标 · {area.projects.length} 个归属项目</span>} />}
    tertiaryNavigation={<PageTabs label="目标领域" current={area.slug} onNavigate={onNavigate} items={page.areas.map((item) => ({ id: item.slug, label: item.title, href: goalsAreaHref(item.slug, route) }))} />}
    toolbar={<div className="oc-m5-goal-toolbar"><QueryInput value={query} onChange={(value) => replaceSurfaceHref(patchRoute(formatRoute(route), { q: value || null }).href)} label="筛选目标" /><label>状态<select value={status} onChange={(event) => replaceSurfaceHref(patchRoute(formatRoute(route), { f: event.target.value === "all" ? null : event.target.value }).href)}><option value="all">全部</option><option value="active">进行中</option><option value="done">已完成</option><option value="dropped">已放弃</option></select></label></div>}
    primary={<article className="oc-m5-area-workspace" id="goal-index-title" tabIndex={-1}>
      <section className="oc-m5-area-definition"><div><span>WHY / 长期存在理由</span><p>{area.why}</p></div><div><span>STANDARD / 健康标准</span><p>{area.standard}</p></div></section>
      <section className="oc-m5-goal-list" aria-label={`${area.title}的目标`}>
        <header><span>GOAL DEFINITIONS</span><strong>{visible.length} / {goals.length}</strong></header>
        {!goals.length ? <div className="oc-m5-area-gap"><strong>结构缺口：本领域没有阶段目标</strong><p>领域长期存在，但当前没有带期限和验收条件的目标定义。</p></div> : !visible.length ? <p className="oc-m5-empty">当前搜索或状态筛选下没有目标。</p> : visible.map((goal) => {
          const href = goalHref(goal.slug, route);
          return <a key={goal.slug} href={href} data-restoration-key={`goal:${goal.slug}`} onClick={(event) => { event.preventDefault(); onNavigate(href); }} data-gap={!goal.projects.length || undefined}>
            <div><small>{goal.status} · {goal.horizon ?? "未设期限"}</small><h2>{goal.title}</h2><p>{goal.why}</p></div><div className="oc-m5-goal-success"><span>验收条件</span><ol>{goal.success.map((item) => <li key={item}>{item}</li>)}</ol></div><footer><span>{goal.success.length} 条判据</span><strong>{goal.projects.length ? `${goal.projects.length} 个承接项目` : "尚无项目承接"}</strong></footer>
          </a>;
        })}{hasMore ? <button type="button" className="oc-m5-index-more" disabled={loadingMore} onClick={onMore}>{loadingMore ? "正在加载…" : `加载更多目标 · 已显示 ${visible.length} / ${page.total}`}</button> : null}
      </section>
    </article>}
    detail={<aside className="oc-m5-area-facts"><span>AREA AUTHORITY</span><dl><div><dt>状态</dt><dd>{area.status}</dd></div><div><dt>注意力配额</dt><dd>{area.budget}%</dd></div><div><dt>实际份额</dt><dd>{area.actual_share == null ? "未知" : `${area.actual_share}%`}</dd></div><div><dt>错配度</dt><dd data-alert={area.level === "high" || undefined}>{area.mismatch == null ? "未知" : `${area.mismatch}% · ${area.level}`}</dd></div><div><dt>测量基准</dt><dd>{area.basis ?? "未声明"}</dd></div></dl><section><h2>一等对象</h2><div>{area.objects.map((item) => <span key={item}>{item}</span>)}</div><p data-gap={!area.objects_backed || undefined}>{area.objects_backed ? "已有项目底座" : "结构缺口：声明存在，但暂无项目底座"}</p></section></aside>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Truth", value: "Area + Goal declarations" }, { label: "Quota", value: `${area.budget}% read-only` }, { label: "Actual basis", value: area.basis ?? "unknown" }]} />} />;
}

function GoalObject({ page, goal, route, onNavigate }: { readonly page: ResourcePage; readonly goal: GoalCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const area = page.areas.find((item) => item.slug === goal.area);
  const projects = allProjects(page).filter((project) => goal.projects.includes(project.slug));
  return <F2ObjectWorkspace label="目标对象" state={sourceState(page)} route={{ canonicalHref: goalHref(goal.slug, route), restorationKey: "goal-object-title", parent: { href: goalsAreaHref(area?.slug, route), label: "返回目标", restorationKey: `goal:${goal.slug}` } }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow={`Goal · ${goal.status}`} title={goal.title} meta={<span>{area?.title ?? "未归属领域"} · {goal.horizon ?? "未设期限"}</span>} />}
    primary={<article className="oc-m5-goal-object" id="goal-object-title" tabIndex={-1}><section><span>WHY NOW</span><h2>{goal.why}</h2></section>
      <section><span>SUCCESS CONDITIONS</span><ol>{goal.success.map((item) => <li key={item}>{item}</li>)}</ol></section>
      <section><span>PROJECT EVIDENCE</span>{projects.length ? <div>{projects.map((project) => <button key={project.slug} type="button" onClick={() => onNavigate(projectHref(project.slug))}><strong>{project.title}</strong><small>{project.description ?? project.slug}</small></button>)}</div> : <p className="oc-m5-empty">权威确认当前没有项目承接这个目标。</p>}</section></article>}
    detail={<aside className="oc-m5-object-facts"><span>OBJECT FACTS</span><dl><div><dt>状态</dt><dd>{goal.status}</dd></div><div><dt>期限</dt><dd>{goal.horizon ?? "未设置"}</dd></div><div><dt>期限检查</dt><dd>{goal.horizon_expired ? "已到复核点" : "未到期"}</dd></div><div><dt>领域</dt><dd>{area?.title ?? "未归属"}</dd></div></dl></aside>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: `goal:${goal.slug}` }, { label: "Truth", value: "Goal declaration" }]} />} />;
}

function ProjectIdentity({ page, project }: { readonly page: ResourcePage; readonly project: ProjectCard }) {
  const area = page.areas.find((item) => item.slug === project.area);
  return <IdentityBand eyebrow={`Project · ${project.slug}`} title={project.title}
    meta={<span>{area?.title ?? "未归属领域"} · {project.category} · {project.substrate}</span>} />;
}

function ProjectOverview({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const area = page.areas.find((item) => item.slug === project.area);
  const goals = page.goals.filter((goal) => project.goals?.includes(goal.slug));
  const unsettled = project.project_intent?.nodes.filter((node) => node.kind === "assumption" && node.truth !== "supported") ?? [];
  const next = unsettled.length ? { label: `裁决 ${unsettled.length} 条未验证前提`, href: projectHref(project.slug, "intent", undefined, route) } : { label: "检查并推进项目任务", href: projectHref(project.slug, "work", undefined, route) };
  return <F2ObjectWorkspace label="项目概览" state={sourceState(page)} route={{ canonicalHref: projectHref(project.slug, undefined, undefined, route), restorationKey: "project-object-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="overview" onNavigate={onNavigate} />}
    primary={<article className="oc-m5-project-overview" id="project-object-title" tabIndex={-1}>
      <section className="oc-m5-decision-spine"><div><span>01 · IDENTITY</span><strong>{project.description ?? "尚未声明项目派活边界"}</strong><p>{area?.title ?? "未归属领域"} → {goals.map((goal) => goal.title).join(" / ") || "维护型项目"}</p></div>
      <div data-tone="attention"><span>02 · GAP</span><strong>{project.attention?.note ?? ((project.blocked ?? 0) ? `${project.blocked} 个 Task 阻塞` : unsettled.length ? `${unsettled.length} 条前提未验证` : "当前无已知缺口")}</strong><p>缺失源保持未知，不作为健康证据。</p></div>
      <div><span>03 · NEXT</span><button type="button" onClick={() => onNavigate(next.href)}>{next.label} →</button><p>下一步始终进入一份可执行材料。</p></div>
      <div><span>04 · EVIDENCE</span><strong>{project.memory_refs?.length ?? 0} 份记忆 · {project.project_intent?.nodes.length ?? "—"} 个意图节点</strong><p>Project declaration / Work / Intent / Memory</p></div></section>
      <section className="oc-m5-readings"><div><small>运行</small><strong>{valueOrUnknown(project.running)}</strong></div><div><small>阻塞</small><strong data-alert={(project.blocked ?? 0) > 0 || undefined}>{valueOrUnknown(project.blocked)}</strong></div><div><small>就绪</small><strong>{valueOrUnknown(project.ready)}</strong></div><div><small>实例</small><strong>{project.instances?.length ?? 0}</strong></div></section>
      {project.instances?.length ? <section className="oc-m5-instance-list"><span>RUNNING MATERIAL</span>{project.instances.map((instance) => <div key={`${instance.kind}:${instance.name}`}><strong>{instance.name}</strong><small>{instance.kind} · {instance.state}</small><p>{instance.detail ?? "没有更多说明"}</p></div>)}</section> : null}
    </article>}
    detail={<aside className="oc-m5-object-facts"><span>PROJECT FACTS</span><dl><div><dt>Board</dt><dd>{project.board ?? "未接线"}</dd></div><div><dt>Exposure</dt><dd>{project.exposure ?? "未声明"}</dd></div><div><dt>Division</dt><dd>{project.division ?? "未归属"}</dd></div><div><dt>Goals</dt><dd>{goals.length}</dd></div></dl></aside>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Object", value: `project:${project.slug}` }, { label: "Truth", value: "Authority composition" }]} />} />;
}

function IntentMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const graph = project.project_intent;
  const selected = route.params.intent ?? "";
  const node = graph?.nodes.find((item) => item.ref === selected);
  const body = useQuery({ ...spaceQueries.intent(selected), enabled: Boolean(node) });
  if (graph === null) return <F4HierarchyBrowser label="项目意图" state="unavailable" route={{ canonicalHref: projectHref(project.slug, "intent", undefined, route), restorationKey: "intent-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="intent" onNavigate={onNavigate} />}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Source", value: "Project Intent authority · unreachable" }]} />} />;
  const nodes = graph?.nodes ?? [];
  return <F4HierarchyBrowser label="项目意图" state={graph?.errors.length ? "partial" : sourceState(page)} route={{ canonicalHref: projectHref(project.slug, "intent", undefined, route), detailParam: "intent", selectionActive: Boolean(selected), restorationKey: "intent-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="intent" onNavigate={onNavigate} />}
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
      onClick={() => onNavigate(projectHref(project, "intent", { intent: node.ref }, route))} data-unsettled={node.kind === "assumption" && node.truth !== "supported" || undefined}>
      <span>{String(index + 1).padStart(2, "0")}</span><div><small>{intentKind[node.kind]} · {node.state}{node.truth ? ` · ${node.truth}` : ""}</small><strong>{node.title}</strong></div><em>{edgeCount.get(node.ref) ?? 0} EDGE</em></button>)}
    {visibleCount < graph.nodes.length ? <div className="oc-m5-intent-window" role="status"><span>已载入 {visible.length} / {graph.nodes.length} 节点</span><button type="button" onClick={() => setVisibleCount((count) => Math.min(count + 200, graph.nodes.length))}>继续载入 200 个</button></div> : null}</div>;
}

function BodyReader({ label, query, empty }: { readonly label: string; readonly query: { isPending: boolean; isError: boolean; error: unknown; data: { content: string; truncated: boolean } | undefined }; readonly empty: string }) {
  return <article className="oc-m5-reader"><span>ON-DEMAND BODY</span><h2>{label}</h2>{query.isPending ? <p>{empty}</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "正文读取失败"}</p> : query.data?.content ? <pre>{query.data.content}</pre> : <p>这份材料没有正文。</p>}{query.data?.truncated ? <small>正文已由权威按预算截断。</small> : null}</article>;
}

function MemoryMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const refs = project.memory_refs ?? [];
  const onlyRef = refs.length === 1 ? refs[0]!.href : "";
  const selected = refs.some((item) => item.href === route.params.doc) ? route.params.doc! : refs.length === 1 ? refs[0]!.href : "";
  const body = useQuery({ ...spaceQueries.memory(selected), enabled: Boolean(selected) });
  useEffect(() => { if (!route.params.doc && onlyRef) onNavigate(projectHref(project.slug, "memory", { doc: onlyRef }, route)); }, [onNavigate, onlyRef, project.slug, route]);
  return <F3IndexReader label="项目记忆" state={sourceState(page)} route={{ canonicalHref: projectHref(project.slug, "memory", undefined, route), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "memory-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="memory" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-inline-stats"><span>{refs.length} 份已索引材料</span><span>正文按需读取</span></div>}
    secondary={<AccessibleIndex label="项目记忆索引" selectedId={selected} onSelect={(id) => onNavigate(projectHref(project.slug, "memory", { doc: id }, route))}
      items={refs.map((item) => ({ id: item.href, label: item.label, description: item.href }))} />}
    primary={<div id="memory-title" tabIndex={-1}><BodyReader label={refs.find((item) => item.href === selected)?.label ?? "项目记忆"} query={body} empty={refs.length ? "选择一份记忆查看正文。" : "这个项目还没有已索引的记忆。"} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "project.memory projection" }, { label: "Body", value: selected || "not requested" }]} />} />;
}

const documentGenreLabels: Record<ProjectDocumentGenre, { title: string; purpose: string }> = {
  product: { title: "产品", purpose: "用户、范围与成功标准" },
  design: { title: "设计", purpose: "当前成立的系统与产品设计" },
  adr: { title: "决策", purpose: "重要选择及其原因" },
  research: { title: "调研", purpose: "可追溯的研究与证据" },
  runbook: { title: "运行手册", purpose: "会被重复执行的操作步骤" },
  reference: { title: "参考", purpose: "项目长期使用的稳定资料" },
};

function documentRelative(project: string, ref: string): string {
  return ref.startsWith(`project://${project}/context/`)
    ? ref.slice(`project://${project}/context/`.length) : "";
}

function ProjectDocumentsMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const policy = useQuery(spaceQueries.documentPolicy(project.slug));
  const [draft, setDraft] = useState<ProjectDocumentPolicy | null>(null);
  useEffect(() => { if (policy.data) setDraft(policy.data.document_policy); }, [policy.data]);
  const genre = PROJECT_DOCUMENT_GENRES.includes(route.params.genre as ProjectDocumentGenre)
    ? route.params.genre as ProjectDocumentGenre : undefined;
  const selectedPolicy = genre && draft ? draft[genre] : undefined;
  const directory = genre ? route.params.path || genre : "";
  const listing = useQuery({ ...spaceQueries.documents(project.slug, directory), enabled: Boolean(genre && selectedPolicy?.enabled && selectedPolicy.location === "desk") });
  const target = useQuery({ queryKey: ["space", "project", project.slug, "documents", "target", genre], queryFn: ({ signal }) => spaceApi.documentTarget(project.slug, genre!, "", signal), enabled: Boolean(genre && selectedPolicy?.enabled && selectedPolicy.location === "project-git"), staleTime: 15_000 });
  const selected = route.params.doc ?? "";
  const body = useQuery({ ...spaceQueries.document(project.slug, selected), enabled: Boolean(selected && selectedPolicy?.location === "desk") });
  const save = useMutation({ mutationFn: () => spaceApi.updateDocumentPolicy(project.slug, draft!, policy.data!.revision), onSuccess: async () => { await invalidateAfterReceipt([queryKeys.space.documentPolicy(project.slug), queryKeys.space.documents(project.slug, "")]); } });
  const dirty = Boolean(draft && policy.data && JSON.stringify(draft) !== JSON.stringify(policy.data.document_policy));
  const chooseGenre = (next: ProjectDocumentGenre) => onNavigate(projectHref(project.slug, "documents", { genre: next }, route));
  return <F3IndexReader label="项目文档" state={policy.isError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "documents", undefined, route), detailParam: "doc", selectionActive: Boolean(genre), restorationKey: "project-documents-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="documents" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-inline-stats"><span>六类长期文档</span><span>每类只有一个保存位置</span><span>{draft?.enabled ? "已启用" : "未启用"}</span></div>}
    secondary={<section className="oc-m5-document-policy"><header><div><span>文档规则</span><strong>保存位置</strong></div>{draft ? <label><input type="checkbox" checked={draft.enabled} onChange={(event) => setDraft({ ...draft, enabled: event.target.checked })} />启用多文种</label> : null}</header>
      {policy.isPending ? <p>正在读取项目文档规则…</p> : policy.isError || !draft ? <p role="alert">项目文档规则暂不可达。</p> : <>{PROJECT_DOCUMENT_GENRES.map((id) => { const item = draft[id]; const label = documentGenreLabels[id]; return <article key={id} data-active={genre === id || undefined}><button type="button" onClick={() => chooseGenre(id)}><strong>{label.title}</strong><small>{label.purpose}</small></button><label><input type="checkbox" checked={item.enabled} onChange={(event) => setDraft({ ...draft, [id]: { ...item, enabled: event.target.checked } })} />启用</label><select aria-label={`${label.title}保存位置`} value={item.location} onChange={(event) => setDraft({ ...draft, [id]: { ...item, location: event.target.value as "desk" | "project-git" } })}><option value="desk">中央文件夹</option><option value="project-git">项目 Git</option></select></article>; })}<button className="oc-m5-document-save" type="button" disabled={!dirty || save.isPending} onClick={() => save.mutate()}>{save.isPending ? "正在保存…" : dirty ? "保存文档规则" : "规则已保存"}</button>{save.isError ? <p role="alert">{save.error instanceof Error ? save.error.message : "保存失败"}</p> : null}</>}
    </section>}
    primary={<section className="oc-m5-document-browser" id="project-documents-title" tabIndex={-1}>{!genre ? <div className="oc-m5-document-empty"><strong>选择一种文档</strong><p>产品、设计、决策、调研、运行手册和参考资料各自保持清楚的用途。</p></div> : !draft?.enabled || !selectedPolicy?.enabled ? <div className="oc-m5-document-empty"><strong>{documentGenreLabels[genre].title}当前未启用</strong><p>在左侧规则中启用后才会成为项目长期材料。</p></div> : selectedPolicy.location === "project-git" ? <div className="oc-m5-git-target"><span>项目 Git</span><h2>{documentGenreLabels[genre].title}</h2><p>Agent 在项目工作区内直接维护，正文不会复制进 OC Desk。</p><code>{target.data?.relative_path ?? `docs/${genre}`}</code><dl><div><dt>工作区</dt><dd>{target.data?.workspace_ref ?? "尚未确认"}</dd></div><div><dt>机器</dt><dd>{target.data?.machine_ref ?? "尚未确认"}</dd></div></dl>{target.data?.available === false ? <p role="alert">先在运行中心确认这个项目的 Workspace，Agent 才能稳定写入项目 Git。</p> : null}</div> : <><header className="oc-m5-document-path"><button type="button" onClick={() => onNavigate(projectHref(project.slug, "documents", { genre }, route))}>{documentGenreLabels[genre].title}</button><code>desk://projects/{project.slug}/documents/{directory}</code></header>{listing.isPending ? <p>正在读取中央文件夹…</p> : listing.isError ? <p role="alert">{listing.error instanceof Error ? listing.error.message : "目录读取失败"}</p> : !listing.data?.entries.length ? <div className="oc-m5-document-empty"><strong>这里还没有文档</strong><p>Agent 完成任务后，可以把经确认的结论提升到这里。</p></div> : <div className="oc-m5-document-entries">{listing.data.entries.map((entry) => <button type="button" key={entry.ref} onClick={() => entry.kind === "directory" ? onNavigate(projectHref(project.slug, "documents", { genre, path: documentRelative(project.slug, entry.ref) }, route)) : onNavigate(projectHref(project.slug, "documents", { genre, path: directory, doc: entry.ref }, route))}><span>{entry.kind === "directory" ? "目录" : "文档"}</span><strong>{entry.name}</strong><small>{entry.bytes == null ? "" : `${entry.bytes} B`}</small></button>)}</div>}{selected ? <BodyReader label={selected.split("/").at(-1) || "项目文档"} query={body} empty="选择一份文档查看正文。" /> : null}</>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Policy", value: policy.data ? `Project revision ${policy.data.revision}` : "unavailable" }, { label: "Stable ref", value: genre ? `project://${project.slug}/context/${genre}` : "choose a genre" }, { label: "Storage", value: selectedPolicy?.location ?? "not selected" }]} />} />;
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
  return <F3IndexReader label="项目知识提升" state={queue.isError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "knowledge", undefined, route), detailParam: "promotion", selectionActive: Boolean(selectedId), restorationKey: "project-knowledge-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="knowledge" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-inline-stats"><span>{pending} 条等待确认</span><span>{rows.length} 条已载入</span><span>来源始终可追溯</span></div>}
    secondary={<section className="oc-m6-promotion-index" aria-label="知识提升候选"><header><span>Task 产出</span><strong>审核队列</strong></header>{queue.isPending ? <p>正在读取候选…</p> : !rows.length ? <p>Agent 暂未从 Task 提出长期知识。</p> : rows.map((value) => <button type="button" key={value.promotion_id} aria-current={value.promotion_id === selectedId || undefined} data-restoration-key={`promotion:${value.promotion_id}`} onClick={() => onNavigate(projectHref(project.slug, "knowledge", { promotion: value.promotion_id }, route))}><span>{promotionStateLabel[value.state]}</span><strong>{value.title}</strong><small>Task #{value.task_id} · {documentGenreLabels[value.genre].title}</small></button>)}{queue.hasNextPage ? <button type="button" disabled={queue.isFetchingNextPage} onClick={() => void queue.fetchNextPage()}>{queue.isFetchingNextPage ? "正在加载…" : "加载更多"}</button> : null}</section>}
    primary={<section className="oc-m6-promotion-detail" id="project-knowledge-title" tabIndex={-1}>{!selectedId ? <div className="oc-m5-document-empty"><strong>从左侧选择一条候选</strong><p>Agent 只提交经过筛选的 Task 发现；批准后才会成为项目长期文档。</p></div> : detail.isPending ? <p>正在读取候选正文与来源…</p> : detail.isError || !selected ? <p role="alert">这条知识候选暂不可达。</p> : <><header><div><span>{promotionStateLabel[selected.state]} · {documentGenreLabels[selected.genre].title}</span><h2>{selected.title}</h2></div><code>{selected.target_ref}</code></header><dl><div><dt>来自</dt><dd>Task #{selected.task_id}</dd></div><div><dt>保存到</dt><dd>{selected.target_location === "desk" ? "中央文件夹" : "项目 Git"}</dd></div><div><dt>策略</dt><dd>Founder 确认 · v{selected.policy.version}</dd></div></dl><section><h3>候选正文</h3><pre>{detail.data?.draft?.content || "正文尚未返回。"}</pre></section><section><h3>来源</h3>{selected.source_refs.map((ref) => <code key={ref}>{ref}</code>)}</section>{selected.state === "pending" ? <div className="oc-m6-promotion-actions"><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("approve")}>批准并沉淀</button><button type="button" disabled={decide.isPending} onClick={() => decide.mutate("reject")}>拒绝候选</button></div> : null}{selected.state === "approved" && selected.application_manifest ? <section className="oc-m6-promotion-manifest"><h3>等待 Agent 写入 Git</h3><code>{selected.application_manifest.relative_path}</code><p>Agent 按批准清单写入并提交后，通过 MCP 回传 commit 回执。</p></section> : null}{selected.state === "applied" ? <p role="status">已写入长期文档，来源引用随正文保留。</p> : null}{decide.isError ? <p role="alert">{decide.error instanceof Error ? decide.error.message : "审核操作失败"}</p> : null}</>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Candidate", value: selectedId || "not selected" }, { label: "Draft authority", value: selected?.draft_ref ?? "Task Context" }, { label: "Target authority", value: selected?.target_location ?? "Project policy" }]} />} />;
}

function TaskMaterial({ page, project, route, onNavigate }: { readonly page: ResourcePage; readonly project: ProjectCard; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const query = route.params.q ?? "";
  const columns = useTaskBoard(project.slug, query);
  const loaded = columns.flatMap((column) => column.query.data?.pages.flatMap((value) => value.tasks) ?? []);
  const loadedSelected = loaded.find((task) => task.id === route.params.task);
  const selectedQuery = useQuery({ ...spaceQueries.task(project.slug, route.params.task ?? ""),
    enabled: Boolean(route.params.task && !loadedSelected) });
  const selectedCandidate = loadedSelected ?? selectedQuery.data;
  const selected = selectedCandidate?.dag.role === "root" ? selectedCandidate : undefined;
  const mutation = useMutation({ mutationFn: (request: TaskMutationRequest) => spaceApi.mutateTask(project.slug, request),
    onSuccess: () => invalidateAfterReceipt([queryKeys.space.taskBoard(), queryKeys.space.resource("project", project.slug)]) });
  const [creating, setCreating] = useState(false);
  if (columns.every((column) => column.query.isPending)) return <PageLoading />;
  const firstError = columns.find((column) => column.query.isError)?.query.error;
  const board = `${project.slug}/_work`;
  return <F6BoardTaskObject label="项目任务" state={firstError ? "partial" : "normal"} route={{ canonicalHref: projectHref(project.slug, "work", undefined, route), detailParam: "task", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "tasks-title", parent: projectParent(route, project.slug) }} onNavigate={onNavigate}
    identity={<ProjectIdentity page={page} project={project} />}
    tertiaryNavigation={<MaterialNav project={project.slug} route={route} current="work" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m5-task-toolbar oc-m5-project-task-toolbar"><label data-grow="true"><span>查找任务</span><input type="search" value={query} onChange={(event) => onNavigate(projectHref(project.slug, "work", { q: event.target.value }, route))} placeholder="任务目标" /></label><button type="button" onClick={() => setCreating((value) => !value)}>＋ 新建任务</button><button type="button" onClick={() => columns.forEach((column) => void column.query.refetch())}>刷新</button></div>}
    primary={<div className="oc-m5-board" id="tasks-title" tabIndex={-1}>{creating ? <CreateTask project={project.slug} kind="affair" busy={mutation.isPending} onCancel={() => setCreating(false)} onCreate={(request) => mutation.mutate(request, { onSuccess: () => setCreating(false) })} /> : null}
      {mutation.isError ? <p role="alert" className="oc-m5-mutation-error">{mutation.error instanceof Error ? mutation.error.message : "写入失败"}</p> : null}
      {columns.map(({ status, query: column }) => { const rows = column.data?.pages.flatMap((value) => value.tasks) ?? []; const total = column.data?.pages[0]?.total ?? rows.length; return <section key={status}><header><strong>{statusLabel[status]}</strong><span>{column.isPending ? "…" : <>{rows.length}{total > rows.length ? ` / ${total}` : ""}</>}</span></header>{column.isPending ? <p aria-live="polite">正在读取本列…</p> : column.isError ? <p role="alert">本列暂不可达。</p> : null}{rows.map((task) => <button type="button" key={task.id} data-dag-role={task.dag.role} data-restoration-key={`task:${task.id}`} aria-current={selected?.id === task.id || undefined} onClick={() => onNavigate(projectHref(project.slug, "work", { task: task.id, ...(query ? { q: query } : {}) }, route))}><small>任务 #{task.id}</small><strong>{task.title}</strong><small>{task.dag.size ?? 1} 个执行 Task</small></button>)}{column.hasNextPage ? <button className="oc-m5-load-more" type="button" disabled={column.isFetchingNextPage} onClick={() => void column.fetchNextPage()}>{column.isFetchingNextPage ? "正在加载…" : "加载本列更多"}</button> : null}</section>; })}</div>}
    detail={selected ? <AffairDetail task={selected} projectTitle={project.title} busy={mutation.isPending} onMutate={(request) => mutation.mutate(request)} onOpenDag={() => onNavigate(`/?${new URLSearchParams({ v: "map", kind: "tasks", task_view: "dag", project: project.slug, task: selected.id, sel: selected.id, task_scope: `project:${project.slug}`, ...(query ? { q: query } : {}) }).toString()}`)} onOpenRecords={(specOnly) => onNavigate(taskMemoryHref(project.slug, selected.id, selected.id, specOnly ? `${selected.context_ref}/spec.md` : undefined))} /> : route.params.task && selectedQuery.isError ? <aside className="oc-m5-task-empty"><span>完整任务</span><h2>这件任务无法读取</h2><p>{selectedQuery.error instanceof Error ? selectedQuery.error.message : "请检查任务是否仍然存在。"}</p></aside> : <aside className="oc-m5-task-empty"><span>完整任务</span><h2>选择一件任务</h2><p>项目看板只展示完整任务；进入执行 DAG 后再处理具体 Task。</p></aside>}
    evidence={<EvidenceFooter items={[{ label: "Board", value: board }, { label: "Card", value: "one Root Task per affair" }, { label: "State", value: firstError ? "partial" : "authority confirmed" }]} />} />;
}

export function CreateTask({ project, kind = "affair", busy, onCancel, onCreate }: { readonly project: string; readonly kind?: "affair" | "task"; readonly busy: boolean; readonly onCancel: () => void; readonly onCreate: (request: Extract<TaskMutationRequest, { action: "create" }>) => void }) {
  const [title, setTitle] = useState(""); const [description, setDescription] = useState(""); const [acceptance, setAcceptance] = useState("");
  const [requestId] = useState(() => crypto.randomUUID());
  const [dependencies, setDependencies] = useState(""); const [brief, setBrief] = useState(""); const [mode, setMode] = useState<"manual" | "automatic">("manual");
  const runtime = useQuery({ ...runtimeQueries.center(), enabled: mode === "automatic" });
  const policy = runtime.data?.projects.find((item) => item.project === project);
  const runner = runtime.data?.runners.find((item) => item.runner_ref === policy?.default_runner_ref);
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const dependencyIds = dependencies.split(/[\s,，]+/).map((item) => item.trim().replace(/^#/, "")).filter(Boolean);
  const readiness = !policy?.enabled ? "项目尚未开启自动执行" : policy.workspace?.lifecycle_state === "retired" ? "项目工作区绑定已撤销" : policy.workspace?.verification !== "confirmed" ? "项目工作区尚未确认" : !runner ? "项目尚未选择默认 Agent" : runner.availability !== "ready" ? "默认 Agent 当前不可用" : null;
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({ action: "create", request_id: requestId, title: title.trim(), description, acceptance: criteria, dependencies: kind === "task" ? dependencyIds : [], execution_mode: mode, ...(mode === "automatic" ? { use_project_default_agent: true as const } : {}), ...(brief.trim() ? { brief: brief.trim() } : {}), ...(kind === "affair" ? { spec: { objective: description.trim() || title.trim(), desired_outcomes: [description.trim() || title.trim()], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] } } : {}) }); }}>
    <span>{kind === "affair" ? "新建完整任务" : "新建执行 Task"} · {project}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>推进方式<select value={mode} onChange={(event) => setMode(event.target.value as "manual" | "automatic")}><option value="manual">我来推进</option><option value="automatic">让 OC 自动执行</option></select></label>
    <label className="oc-m5-create-acceptance">完成标准 <small>每行一条，Agent 会据此提交验收证据</small><textarea required rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：变更已部署到测试环境"} /></label>
    {kind === "task" ? <label>上游 Task <small>可选，用编号连接协作上下文</small><input value={dependencies} onChange={(event) => setDependencies(event.target.value)} pattern="[0-9# ,，]*" placeholder="#12, #15" /></label> : null}
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "automatic" ? <section className="oc-m5-create-readiness" data-ready={!readiness || undefined}><span>AUTOMATION ROUTE</span>{runtime.isPending ? <p>正在核实项目的机器与 Agent…</p> : runtime.isError ? <p>暂时无法核实运行配置；Task 仍可创建，配置就绪后会被消费。</p> : readiness ? <><strong>{readiness}</strong><p>Task 会先进入就绪队列，配置补齐后由 OC 自动接管。</p></> : <><strong>{policy?.workspace?.machine_ref} → {runner?.resolved_agent_harness ?? runner?.name}</strong><p>创建后由这个项目的默认机器与 Agent 自动执行。</p></>}</section> : null}
    <div><button disabled={busy || !title.trim() || criteria.length === 0}>{busy ? "正在创建…" : mode === "automatic" && readiness ? "创建，等待运行配置" : "创建 Task"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}

export function AffairDetail({ task, projectTitle, busy, onMutate, onOpenDag, onOpenProject, onOpenRecords }: {
  readonly task: ProjectTask;
  readonly projectTitle: string;
  readonly busy: boolean;
  readonly onMutate: (request: TaskMutationRequest) => void;
  readonly onOpenDag: () => void;
  readonly onOpenProject?: () => void;
  readonly onOpenRecords?: (specOnly: boolean) => void;
}) {
  return <aside className="oc-m5-task-detail oc-m5-affair-detail"><span>完整任务 · #{task.id}</span><h2>{task.title}</h2><p>{task.description || "这件任务还没有补充目标说明。"}</p>
    <button type="button" className="oc-m5-open-dag" onClick={onOpenDag}>进入执行 DAG · {task.dag.size ?? 1} 个 Task →</button>
    {onOpenRecords ? <div className="oc-m5-affair-context-links"><button type="button" onClick={() => onOpenRecords(true)}>查看事项说明</button><button type="button" onClick={() => onOpenRecords(false)}>查看完整任务记录 →</button></div> : null}
    <dl><div><dt>所属项目</dt><dd>{projectTitle}</dd></div><div><dt>整件事状态</dt><dd>{statusLabel[task.status]}</dd></div><div><dt>执行拆解</dt><dd>{task.dag.size ?? 1} 个 Task</dd></div></dl>
    {onOpenProject ? <button type="button" className="oc-m5-task-project-link" onClick={onOpenProject}>查看项目任务看板 →</button> : null}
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
    <TaskContextPanel query={context} onOpen={() => onNavigate(taskMemoryHref(project, task.dag.root_id ?? task.id, task.id))} />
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

function TaskContextPanel({ query, onOpen }: { readonly query: { isPending: boolean; isError: boolean; error: unknown; data: { documents: TaskContextDocument[] } | undefined }; readonly onOpen?: () => void }) {
  return <section className="oc-m5-task-context"><header><span>协作材料</span>{onOpen ? <button type="button" onClick={onOpen}>在记忆中查看 →</button> : <strong>随执行自动流转</strong>}</header>{query.isPending ? <p>正在读取 Task 协作材料…</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "协作材料不可达"}</p> : <div>{query.data?.documents.map((document) => { const labels = contextLabels[document.name]; return <details key={document.name} open={document.name === "acceptance.md" && document.present}><summary><span><strong>{labels.title}</strong><small>{labels.description}</small></span><em>{document.present ? "已有内容" : "等待产生"}</em></summary>{document.present ? <pre>{document.content}</pre> : <p>这份材料会在相关执行阶段自动产生。</p>}{document.truncated ? <small>内容已按读取预算截断。</small> : null}</details>; })}</div>}</section>;
}

function ExecutionPanel({ query, project, task, onNavigate }: { readonly query: { isPending: boolean; isError: boolean; error: unknown; data: TaskExecutionView | undefined }; readonly project: string; readonly task: ProjectTask; readonly onNavigate: (href: string) => void }) {
  const [receipt, setReceipt] = useState("");
  const terminal = task.status === "done" || task.status === "archived";
  const refreshKeys = [queryKeys.space.execution(project, task.id), queryKeys.space.candidates(project, task.id), queryKeys.space.task(project, task.id), queryKeys.space.taskBoard(), queryKeys.space.context(project, task.id), queryKeys.runtime.center(), queryKeys.today.overview()];
  const action = useMutation({ mutationFn: async (run: () => Promise<unknown>) => run(), onSuccess: async () => { setReceipt("权威已确认，执行材料已刷新。"); await invalidateAfterReceipt(refreshKeys); } });
  const candidates = useQuery({ ...spaceQueries.candidates(project, task.id), enabled: !terminal && query.data?.resources.availability === "available" });
  const data = query.data;
  return <section className="oc-m5-execution"><header><span>ATTEMPT / SESSION</span><strong>{data?.partial ? "部分可见" : "执行链路"}</strong></header>
    {query.isPending ? <p>正在读取执行事实…</p> : query.isError ? <p role="alert">{query.error instanceof Error ? query.error.message : "执行事实不可达"}</p> : <>
      <div className="oc-m5-execution-stats"><span>{data?.attempts.length ?? 0}<small>Attempts</small></span><span>{data?.bindings.length ?? 0}<small>Sessions</small></span><span>{data?.resources.agents.length ?? 0}<small>Agents</small></span></div>
      {data?.bindings.map((join) => { const active = join.binding.collaboration_state === "active" || join.binding.origin === "automation"; return <article key={join.binding.binding_id} data-collaboration={active ? "active" : "pending"}><strong>{join.session?.title ?? join.binding.provider_session_ref}</strong><small>{join.session?.status ?? join.availability ?? "unknown"} · {join.usage?.total_tokens ?? "—"} tokens</small><button type="button" onClick={() => onNavigate(workbenchHref(join.binding.provider_session_ref, project, task.id, join.binding.origin))}>打开 Session 现场</button>{join.binding.released_at ? <span>已释放</span> : join.binding.origin === "automation" ? <span>由自动化管理 · Task 协作已生效</span> : <div className="oc-m6-session-actions">{active ? <span>Task 协作已生效</span> : <button type="button" disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.activateSession(join.binding.binding_id, join.binding.revision))}>进入 Task 协作</button>}<button type="button" disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.releaseSession(join.binding.binding_id, join.binding.revision))}>释放绑定</button></div>}</article>; })}
      {data?.attempts.map((attempt) => { const human = attempt.control_mode === "human_control"; const transient = attempt.control_mode === "takeover_requested" || attempt.control_mode === "return_requested"; const active = attempt.outcome === "active"; return <article key={attempt.attempt_id}><strong>自动执行 · {attempt.outcome === "succeeded" ? "已完成" : attempt.outcome === "blocked" ? "已阻塞" : human ? "人工处理中" : "运行中"}</strong><small>{attempt.outcome_reason || `控制版本 ${attempt.control_revision}`}</small>{!terminal && active ? <button type="button" disabled={action.isPending || transient} onClick={() => action.mutate(() => spaceApi.controlAttempt(attempt.attempt_id, human ? "return" : "takeover", attempt.control_revision))}>{transient ? "正在切换控制权…" : human ? "归还自动控制" : "人工接管"}</button> : null}</article>; })}
      {!terminal && !data?.bindings.length && data?.resources.agents.map((agent) => <button type="button" className="oc-m5-start-session" key={agent.ref} disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.createSession(project, task.id, { request_id: crypto.randomUUID(), provider_agent_ref: agent.ref, dispatch_initial: false }))}>以 {agent.name ?? agent.ref} 创建 Session</button>)}
      {!terminal && candidates.data?.sessions.filter((session) => session.selectable).slice(0, 4).map((session) => <button type="button" className="oc-m5-start-session" key={session.ref} disabled={action.isPending} onClick={() => action.mutate(() => spaceApi.attachSession(project, task.id, session.ref))}>绑定已有 Session · {session.title ?? session.ref}</button>)}
    </>}{action.isError ? <p role="alert">{action.error instanceof Error ? action.error.message : "执行操作失败"}</p> : null}{receipt ? <p role="status">{receipt}</p> : null}</section>;
}

function ProjectSurface({ page, route, surfaceId, onNavigate }: { readonly page: ResourcePage; readonly route: RouteSnapshot; readonly surfaceId: string; readonly onNavigate: (href: string) => void }) {
  const slug = objectId(route, "project"); const project = findProject(page, slug);
  if (!project) return <PageFailure error={new Error(`Project ${slug} 不存在或当前身份不可见。`)} onRetry={() => onNavigate("/?v=map&kind=projects")} />;
  if (surfaceId === "space.project.intent") return <IntentMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.memory") return <MemoryMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.documents") return <ProjectDocumentsMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.knowledge") return <ProjectKnowledgeMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  if (surfaceId === "space.project.tasks") return <TaskMaterial page={page} project={project} route={route} onNavigate={onNavigate} />;
  return <ProjectOverview page={page} project={project} route={route} onNavigate={onNavigate} />;
}

export function M5SpaceSurface({ surfaceId, route, onNavigate }: M5SpaceSurfaceProps) {
  const project = objectId(route, "project"); const goal = objectId(route, "goal"); const isObject = Boolean(project || goal);
  const indexKind = surfaceId === "space.goals.index" ? "goals" : "projects";
  const index = useInfiniteQuery({ ...spaceQueries.index(indexKind, route.params.area ?? "", indexKind === "goals" ? route.params.f ?? "" : "", route.params.q ?? ""), enabled: !isObject });
  const resource = useQuery({ ...spaceQueries.resource(project ? "project" : "goal", project || goal), enabled: isObject });
  if (!isObject) {
    if (index.isPending) return <PageLoading />;
    if (index.isError) return <PageFailure error={index.error} onRetry={() => void index.refetch()} />;
    const first = index.data.pages[0]!;
    const page: SpaceIndexPage = { ...first,
      projects: index.data.pages.flatMap((value) => value.projects),
      goals: index.data.pages.flatMap((value) => value.goals),
      count: index.data.pages.reduce((sum, value) => sum + value.count, 0),
      next_cursor: index.data.pages.at(-1)?.next_cursor ?? null };
    const paging = { hasMore: Boolean(index.hasNextPage), loadingMore: index.isFetchingNextPage, onMore: () => void index.fetchNextPage() };
    return surfaceId === "space.goals.index" ? <GoalIndex page={page} route={route} onNavigate={onNavigate} {...paging} /> : <ProjectIndex page={page} route={route} onNavigate={onNavigate} {...paging} />;
  }
  if (resource.isPending) return <PageLoading />;
  if (resource.isError) return <PageFailure error={resource.error} onRetry={() => void resource.refetch()} />;
  const page = resource.data!;
  if (goal) {
    const selected = page.goals.find((item) => item.slug === goal);
    return selected ? <GoalObject page={page} goal={selected} route={route} onNavigate={onNavigate} /> : <PageFailure error={new Error(`Goal ${goal} 不存在或当前身份不可见。`)} onRetry={() => onNavigate("/?v=map&kind=goals")} />;
  }
  return <ProjectSurface page={page} route={route} surfaceId={surfaceId} onNavigate={onNavigate} />;
}
