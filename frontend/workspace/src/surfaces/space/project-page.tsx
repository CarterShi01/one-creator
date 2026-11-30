import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { ProjectDocumentEntry } from "@oc/contract/project-documents";
import {
  lastActivityBy, projectFacts, queryKeys, rankProjects, spaceApi, spaceFilesApi, spaceQueries, useAfterPrimary, useSeen, usageBySubject,
  usageQueries, waitingBy, whenLabel,
} from "@/query";
import type { ActionTarget } from "@/query";
import { MAX_RESOURCE_WRITE_BYTES } from "@/query/views/authority";
import { ComboBox, MarkdownView, Skeleton, isMarkdownPath } from "@/ui";
import { ActionIcon } from "@/ui/enterprise";
import { FileDropReview } from "@/ui/patterns/FileDropReview";
import { CollectionGrid, confirmAndCall, registerDirectActions, ResourceCard, ResourceEmpty, ResourcePage, useReportView, useResourcePage } from "../resource";
import type { DirectActionHandler, ExplorerSpec } from "../resource";
import { displayName, ProjectExplorerTree, projectResourceRef, relativeRef as relative } from "./project-explorer";
import { ShareDraftForm } from "../user-center/share-draft-form";
import { shareDraftHref } from "@/query/sharing-model";
import "./project-page.css";

/**
 * 项目 on the resource template (resource-experience spec 7.1). The first
 * screen is a card wall ranked by what waits for the person and by recent
 * change; a tag filter sits in the view area. One project opens as 概况 or a
 * page beside the explorer: the project hierarchy with the opened project's
 * folders and pages in it. Review (沉淀) and Activity are the right rail.
 */

const STATUS_LABEL: Readonly<Record<ProjectCard["status"], string>> = { active: "进行中", paused: "已暂停", archived: "已归档" };

function objectSlug(route: RouteSnapshot): string {
  const raw = route.params.obj ?? "";
  return raw.startsWith("project:") ? raw.slice("project:".length) : "";
}

/** A project page address; `tag` follows the person around, the rest is per object. */
function projectHref(route: RouteSnapshot, slug: string, detail: { path?: string; doc?: string; q?: string } = {}): string {
  const params = new URLSearchParams({ v: "projects" });
  if (route.params.tag) params.set("tag", route.params.tag);
  if (slug) params.set("obj", `project:${slug}`);
  for (const [key, value] of Object.entries(detail)) if (value) params.set(key, value);
  return `/cockpit?${params.toString()}`;
}

function projectWorkHref(project: string): string {
  return `/cockpit?${new URLSearchParams({ v: "work", project }).toString()}`;
}

function parentOf(path: string): string {
  return path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
}

function childPath(parent: string, name: string): string {
  return parent ? `${parent}/${name}` : name;
}

/** An empty root marker means the owner supports the universal content tree. */
function writable(path: string, roots: ReadonlySet<string>): boolean {
  return roots.has("") || roots.has(path.split("/")[0] ?? "");
}

/** The top-level folders of one Project that the person edits, as the server reports them. */
function useEditableRoots(project: string, ready = true): ReadonlySet<string> {
  const listing = useQuery({ ...spaceQueries.resources(project, ""), enabled: Boolean(project) && ready });
  return useMemo(() => listing.data?.writable ? new Set([""])
    : new Set((listing.data?.entries ?? []).filter((entry) => entry.editable).map((entry) => entry.name)), [listing.data]);
}

function failure(error: unknown, fallback: string): string {
  return error instanceof Error && error.message ? error.message : fallback;
}

/** A path an Agent just wrote, as the history records it (notes/resources directly, genres under documents/). */
function useFresh(project: string): (path: string) => boolean {
  const fresh = useResourcePage()?.fresh;
  return (path) => Boolean(fresh && (fresh.has(`projects/${project}/${path}`) || fresh.has(`projects/${project}/documents/${path}`)));
}

// ---- collection ----------------------------------------------------------------

/** The first screen: every Project as a card, ranked (spec 5.1); 加载更多 past 24. */
function ProjectWall({ projects, route, loading, failed, onRetry, onNavigate }: {
  readonly projects: readonly ProjectCard[]; readonly route: RouteSnapshot;
  readonly loading: boolean; readonly failed: string; readonly onRetry: () => void; readonly onNavigate: (href: string) => void;
}) {
  const page = useResourcePage();
  const tag = route.params.tag ?? "";
  const visible = useMemo(() => projects.filter((project) => !tag || project.tags.includes(tag)), [projects, tag]);
  const waiting = useMemo(() => waitingBy(page?.review ?? [], "project"), [page?.review]);
  const last = useMemo(() => lastActivityBy(page?.activity ?? [], "project"), [page?.activity]);
  // How much each project was used lately, from the usage ledger (Contexture ADR 026).
  const usageRead = useQuery(usageQueries.byPrefix("project://"));
  const usage = useMemo(() => usageBySubject(usageRead.data), [usageRead.data]);
  const ranked = useMemo(() => rankProjects(visible.map((project) => ({
    slug: project.slug, status: project.status, waiting: waiting.get(project.slug) ?? 0, last: last.get(project.slug) ?? null,
    usage: usage.get(`project://${project.slug}`),
  }))), [visible, waiting, last, usage]);
  const bySlug = useMemo(() => new Map(visible.map((project) => [project.slug, project] as const)), [visible]);
  const parents = useMemo(() => new Map(projects.map((project) => [project.slug, project.title] as const)), [projects]);
  if (failed) return <div role="alert" className="oc-project-state"><p>项目暂时读不到：{failed}</p><button type="button" onClick={onRetry}>重新读取</button></div>;
  if (loading) return <div className="oc-collection"><Skeleton variant="cards" label="正在读取项目" rows={6} /></div>;
  if (!projects.length) return <div className="oc-collection"><ResourceEmpty title="还没有项目" /></div>;
  if (!visible.length) return <div className="oc-collection"><p className="oc-resource-muted">没有带「{tag}」标签的项目。</p></div>;
  return <CollectionGrid memoryKey={`project:${tag}`} order={ranked.order} settled={!loading && Boolean(page) && !usageRead.isPending} label="全部项目"
    heading={<>全部项目<small>需要你决定的在前，其余按最近更新</small></>}
    renderCard={(slug) => {
      const project = bySlug.get(slug)!;
      const parent = project.parent ? parents.get(project.parent) : undefined;
      return <ResourceCard initial={project.title} title={project.title} href={projectHref(route, slug)} onOpen={() => onNavigate(projectHref(route, slug))}
        state={{ label: STATUS_LABEL[project.status] ?? project.status, tone: project.status === "active" ? undefined : "muted" }}
        summary={`${parent ? `${parent} › ` : ""}${project.description || "可以先整理资料，再补充说明"}`} rank={ranked.ranks.get(slug)} data={{ "data-project-row": slug }} />;
    }} />;
}

/** 项目's view area: a tag filter (the first screen has no search, spec 6.3). */
function ProjectFilters({ projects, route, onNavigate }: {
  readonly projects: readonly ProjectCard[]; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const tag = route.params.tag ?? "";
  const tags = [...new Set(projects.flatMap((project) => project.tags))].sort((a, b) => a.localeCompare(b, "zh-CN"));
  if (!tags.length && !tag) return null;
  return <label className="oc-project-filter"><span>标签</span>
    <ComboBox label="标签" value={tag} options={[{ value: "", label: "全部标签" }, ...(tag && !tags.includes(tag) ? [{ value: tag, label: tag }] : []),
      ...tags.map((value) => ({ value, label: value }))]}
      onChange={(value) => onNavigate(projectHref({ ...route, params: { ...route.params, tag: value } }, ""))} /></label>;
}

// ---- object: 概况 ---------------------------------------------------------------

const TYPE_LABEL: Readonly<Record<string, string>> = { goal: "目标", area: "领域" };

/**
 * A listing time may be an ISO string or an epoch number in seconds, milliseconds,
 * microseconds or nanoseconds. Anything unreadable shows nothing; this never throws.
 */
function updatedLabel(value: number | string | undefined | null): string {
  if (value === undefined || value === null || value === "") return "";
  let instant: number;
  if (typeof value === "number") {
    const magnitude = Math.abs(value);
    instant = magnitude > 1e17 ? value / 1e6 : magnitude > 1e14 ? value / 1e3 : magnitude > 1e11 ? value : value * 1000;
  } else instant = Date.parse(value);
  if (!Number.isFinite(instant)) return "";
  const moment = new Date(instant);
  if (Number.isNaN(moment.getTime())) return "";
  return whenLabel(moment.toISOString());
}

function ProjectFacts({ project, projects, onNavigate }: {
  readonly project: ProjectCard; readonly projects: readonly ProjectCard[]; readonly onNavigate: (href: string) => void;
}) {
  // The totals are their own read: the facts render from the Project index at once.
  const counted = useQuery(spaceQueries.taskCounts(project.slug)).data;
  const parent = project.parent ? projects.find((item) => item.slug === project.parent) : undefined;
  const workHref = projectWorkHref(project.slug);
  const parentHref = parent ? `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${parent.slug}` }).toString()}` : "";
  const count = (value: number | null | undefined) => value == null ? "—" : String(value);
  return <header className="oc-object__head">
    <div className="oc-object__title">
      <h1 id="project-object-title" tabIndex={-1} data-restoration-key="surface-title">{project.title}</h1>
      <span className="oc-status" data-tone={project.status === "active" ? "ok" : "idle"}>{STATUS_LABEL[project.status] ?? project.status}</span>
    </div>
    <dl className="oc-object__facts oc-project-facts">
      <div><dt>说明</dt><dd>{project.description || "还没有补充说明，可以先整理资料。"}</dd></div>
      <div><dt>上级</dt><dd>{parent ? <a href={parentHref} onClick={(event) => { event.preventDefault(); onNavigate(parentHref); }}>{parent.title}</a> : "无"}</dd></div>
      <div><dt>任务</dt><dd><a href={workHref} onClick={(event) => { event.preventDefault(); onNavigate(workHref); }}>
        进行中 {count(counted?.running)} · 卡住 {count(counted?.blocked)} · 可以开始 {count(counted?.ready)} · 待办 {count(counted?.todo)}</a></dd></div>
      {project.tags.length ? <div><dt>标签</dt><dd className="oc-project-facts__tags">{project.tags.map((tag) =>
        <button type="button" key={tag} className="oc-project-chip" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", tag }).toString()}`)}>{tag}</button>)}</dd></div> : null}
      <div><dt>类型</dt><dd>{project.types.length ? project.types.map((type) =>
        <button type="button" key={type} className="oc-project-chip" onClick={() => onNavigate(`/cockpit?${new URLSearchParams({ v: "projects", project_view: "types", type_key: type })}`)}>{TYPE_LABEL[type] ?? type}</button>)
        : <button type="button" className="oc-project-chip" onClick={() => onNavigate("/cockpit?v=projects&project_view=types")}>管理项目类型</button>}</dd></div>
    </dl>
  </header>;
}

// ---- object: 内容 ----------------------------------------------------------------

function DocumentBody({ project, docRef, editing, onEditing }: {
  readonly project: string; readonly docRef: string; readonly editing: boolean; readonly onEditing: (value: boolean) => void;
}) {
  const client = useQueryClient();
  const body = useQuery(spaceQueries.resourceBody(project, docRef));
  const [draft, setDraft] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const rel = relative(project, docRef);
  const editableText = body.data?.encoding !== "base64" && !body.data?.truncated;
  const metadata = body.data?.metadata;
  // What the listing knows about this page: when it last changed (no author or version is recorded per page).
  const listing = useQuery(spaceQueries.resources(project, parentOf(rel)));
  const updated = updatedLabel(listing.data?.entries.find((entry) => entry.ref === docRef)?.updated_at);
  useEffect(() => { setDraft(body.data?.content ?? ""); setError(""); }, [docRef, body.data?.etag]); // eslint-disable-line react-hooks/exhaustive-deps
  const save = async () => {
    if (!body.data || !editableText) return;
    setSaving(true); setError("");
    try {
      await spaceApi.writeResource(project, docRef, draft, body.data.etag);
      await Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.space.resourceBody(project, docRef) }),
        client.invalidateQueries({ queryKey: queryKeys.space.resources(project, parentOf(rel)) }),
      ]);
      onEditing(false);
    } catch (reason) { setError(failure(reason, "没有保存，请重试。")); }
    finally { setSaving(false); }
  };
  return <article className="oc-project-document" aria-labelledby="project-document-title">
    <header>
      <span>{rel.split("/").map(displayName).join(" / ")}</span>
      <h2 id="project-document-title">{displayName(rel.split("/").at(-1) ?? "")}</h2>
      {updated ? <p className="oc-project-document__meta">更新于 {updated}</p> : null}
      {metadata ? <dl className="oc-project-resource-meta">
        {metadata.doc_type ? <div><dt>类别</dt><dd>{metadata.doc_type}</dd></div> : null}
        {metadata.tags.length ? <div><dt>标签</dt><dd>{metadata.tags.join(" · ")}</dd></div> : null}
        <div><dt>来源</dt><dd>{metadata.provenance.kind === "imported" ? "导入资料 · 尚未接纳为规范"
          : metadata.provenance.kind === "work_result" ? "工作结果" : "本地整理"}
          {metadata.provenance.source_refs.length ? <details><summary>来源引用与版本</summary>
            {metadata.provenance.source_refs.map((ref) => <code key={ref}>{ref}</code>)}
            {metadata.provenance.source_version ? <code>{metadata.provenance.source_version}</code> : null}
            {metadata.provenance.source_etag ? <code>{metadata.provenance.source_etag}</code> : null}
            {metadata.provenance.draft_edited ? <p>分享草稿中编辑过这份材料。</p> : null}
          </details> : null}</dd></div>
        {metadata.curation ? <div><dt>提升记录</dt><dd>{metadata.curation_state === "curated" ? "已提升 · 正文版本一致" : "提升后已修改"}
          <code>{metadata.curation.receipt_ref}</code></dd></div> : null}
      </dl> : null}
    </header>
    {body.isPending ? <p className="oc-resource-muted">正在读取…</p>
      : body.isError && !body.data ? <p role="alert">{failure(body.error, "这一页暂时读不到。")}</p>
      : editing && editableText ? <form className="oc-project-editor" onSubmit={(event) => { event.preventDefault(); void save(); }}>
        <textarea aria-label="正文" rows={22} value={draft} autoFocus onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => { if (event.key === "Escape") { event.preventDefault(); onEditing(false); } }} />
        <div><button type="submit" className="primary" disabled={saving}>{saving ? "正在保存…" : "保存"}</button>
          <button type="button" disabled={saving} onClick={() => onEditing(false)}>取消</button></div>
        {error ? <p role="alert">{error}</p> : null}
      </form>
      : body.data.encoding === "base64" ? <p className="oc-resource-muted">这是一个二进制文件，不在这里显示内容。</p>
      : isMarkdownPath(rel, body.data.mime_type) ? <MarkdownView source={body.data.content} label="正文" />
      : <pre className="oc-project-document__plain">{body.data.content}</pre>}
    {body.data?.truncated ? <small className="oc-resource-muted">正文太长，只显示了前一部分，不能直接编辑。</small> : null}
  </article>;
}

function SearchResults({ project, query, route, onNavigate }: {
  readonly project: string; readonly query: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const search = useQuery(spaceQueries.resourceSearch(project, query));
  return <section className="oc-project-results" aria-label="搜索结果">
    <header><strong>{search.data ? `${search.data.count} 条结果` : "正在搜索…"}</strong></header>
    {search.isError && !search.data ? <p role="alert">{failure(search.error, "搜索没有完成。")}</p>
      : search.data && !search.data.hits.length ? <p className="oc-resource-muted">没有匹配的资料。</p>
      : search.data?.hits.map((hit) => {
        const rel = relative(project, hit.ref);
        return <button type="button" key={hit.ref} onClick={() => onNavigate(projectHref(route, project, { path: parentOf(rel), doc: hit.ref }))}>
          <strong>{hit.name}</strong><span>{rel.split("/").slice(0, -1).map(displayName).join(" / ")}</span><p>{hit.snippet}</p>
        </button>;
      })}
  </section>;
}

interface TrashReceipt {
  readonly history: readonly string[]; readonly directories: readonly string[];
  readonly name: string; readonly parent: string;
}

/** What a folder holds, newest change first: the page beside the explorer when no page is open. */
function FolderListing({ project, path, onOpen, onFolder }: {
  readonly project: string; readonly path: string;
  readonly onOpen: (entry: ProjectDocumentEntry) => void; readonly onFolder: (rel: string) => void;
}) {
  const listing = useQuery(spaceQueries.resources(project, path));
  const fresh = useFresh(project);
  if (listing.isPending) return <Skeleton variant="lines" rows={4} label="正在读取目录" />;
  if (listing.isError && !listing.data) return <p role="alert">{failure(listing.error, "目录读取失败")}</p>;
  const entries = [...listing.data.entries].sort((a, b) => Number(a.kind === "file") - Number(b.kind === "file")
    || (b.updated_at ?? 0) - (a.updated_at ?? 0));
  if (!entries.length) return <p className="oc-resource-muted">{path ? "这个目录是空的。" : "这个项目还没有资料。Agent 写进来的内容会出现在这里。"}</p>;
  return <><ul className="oc-object-list oc-project-files" aria-label={path ? `「${path.split("/").map(displayName).join(" / ")}」里的内容` : "项目的目录"}>
    {entries.map((entry) => {
      const rel = relative(project, entry.ref);
      const folder = entry.kind !== "file";
      return <li key={entry.ref}><button type="button" className="oc-object-row" data-listing-path={rel} onClick={() => folder ? onFolder(rel) : onOpen(entry)}>
        <ActionIcon name={folder ? "folder" : "file-text"} size={15} />
        <span>{displayName(entry.name)}</span>
        {entry.metadata?.doc_type ? <small className="oc-project-files__type">{entry.metadata.doc_type}</small> : null}
        {fresh(rel) ? <span className="oc-resource-new">新</span> : null}
        <small className="oc-object-row__end">{updatedLabel(entry.updated_at)}</small>
      </button></li>;
    })}
  </ul>{listing.data.truncated ? <p className="oc-resource-muted">仅显示当前目录的一部分，请使用搜索定位其余资料。</p> : null}</>;
}

/** The project search: it lives in the main region's bar; the query is the address's `q`. */
function ProjectSearch({ route, slug }: { readonly route: RouteSnapshot; readonly slug: string }) {
  return <input type="search" aria-label="在这个项目里搜索" placeholder="在这个项目里搜索" value={route.params.q ?? ""}
    onChange={(event) => {
      window.history.replaceState(null, "", projectHref(route, slug, { path: route.params.path ?? "", q: event.target.value }));
      window.dispatchEvent(new Event("cockpit-route-change"));
    }} />;
}

function ProjectContent({ project, route, editable, editing, onEditing, receipt, restoring, restoreError, onRestore, onNavigate }: {
  readonly project: ProjectCard; readonly route: RouteSnapshot; readonly editable: ReadonlySet<string>;
  readonly editing: boolean; readonly onEditing: (value: boolean) => void;
  readonly receipt: TrashReceipt | null; readonly onRestore: () => void; readonly onNavigate: (href: string) => void;
  readonly restoring: boolean; readonly restoreError: string;
}) {
  const slug = project.slug;
  const client = useQueryClient();
  const path = route.params.path ?? "";
  const doc = route.params.doc ?? "";
  const query = route.params.q ?? "";
  const [creating, setCreating] = useState(false);
  const [folder, setFolder] = useState("");
  const [error, setError] = useState("");
  const openEntry = (entry: ProjectDocumentEntry) => onNavigate(projectHref(route, slug, { path: parentOf(relative(slug, entry.ref)), doc: entry.ref }));
  const mkdir = async (event: FormEvent) => {
    event.preventDefault();
    const name = folder.trim();
    if (!name) return;
    setError("");
    try {
      await spaceApi.mkdirResource(slug, childPath(path, name));
      await client.invalidateQueries({ queryKey: queryKeys.space.resources(slug, path) });
      setFolder(""); setCreating(false);
    } catch (reason) { setError(failure(reason, "目录没有建成。")); }
  };
  const where = path ? path.split("/").map(displayName).join(" / ") : "";
  return <section className="oc-object__section oc-project-content" aria-labelledby="project-content-title">
    <header className="oc-project-content__bar">
      <h2 id="project-content-title">内容{where ? <small>/ {where}</small> : null}</h2>
      {writable(path, editable) && !doc ? creating
        ? <form className="oc-project-pages__mkdir" onSubmit={(event) => { void mkdir(event); }}>
          <input aria-label="新目录名" required autoFocus value={folder} onChange={(event) => setFolder(event.target.value)} placeholder={`在「${where || "项目根目录"}」里新建目录`} />
          <button type="submit">建立</button><button type="button" onClick={() => setCreating(false)}>取消</button>
        </form>
        : <button type="button" className="quiet oc-project-pages__add" onClick={() => setCreating(true)}>＋ 新建目录</button> : null}
    </header>
    {receipt && (receipt.history.length || receipt.directories.length) ? <p className="oc-project-undo" role="status">已回收「{receipt.name}」
      <button type="button" disabled={restoring} onClick={onRestore}>{restoring ? "正在恢复…" : "恢复"}</button></p> : null}
    {restoreError ? <p role="alert">{restoreError}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-project-content__page">
      {query.trim() ? <SearchResults project={slug} query={query.trim()} route={route} onNavigate={onNavigate} />
        : doc ? <DocumentBody project={slug} docRef={doc} editing={editing} onEditing={onEditing} />
        : <FolderListing project={slug} path={path} onOpen={openEntry} onFolder={(rel) => onNavigate(projectHref(route, slug, { path: rel }))} />}
    </div>
  </section>;
}

// ---- page ------------------------------------------------------------------------

function readFile(file: File): Promise<string> {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(reader.error);
    reader.onload = () => {
      if (typeof reader.result !== "string" || !reader.result.includes(",")) { reject(new Error("未能读取文件，请重新选择。")); return; }
      resolve(reader.result.slice(reader.result.indexOf(",") + 1));
    };
    reader.readAsDataURL(file);
  });
}

function validFile(file: File): string | null {
  if (!file.name || /[/\\]/.test(file.name) || file.name.includes("\0")) return "文件名无效，请使用普通文件名。";
  return file.size > MAX_RESOURCE_WRITE_BYTES ? "文件超过上传限制，请拆分后再上传。" : null;
}

function NameForm({ label, initial = "", placeholder, submit, onDone, note }: {
  readonly label: string; readonly initial?: string; readonly placeholder?: string; readonly note?: string;
  readonly submit: (value: string) => Promise<unknown>; readonly onDone: () => void;
}) {
  const [value, setValue] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form className="oc-project-form" onSubmit={(event) => {
    event.preventDefault();
    if (!value.trim()) return;
    setBusy(true); setError("");
    void submit(value.trim()).then(onDone, (reason: unknown) => { setError(failure(reason, "没有完成，请重试。")); setBusy(false); });
  }}>
    <label>{label}<input autoFocus required value={value} placeholder={placeholder} onChange={(event) => setValue(event.target.value)} /></label>
    {note ? <p>{note}</p> : null}
    {error ? <p role="alert">{error}</p> : null}
    <div className="oc-resource-dialog__actions"><button type="submit" className="primary" disabled={busy}>{busy ? "正在保存…" : "确定"}</button>
      <button type="button" onClick={onDone}>取消</button></div>
  </form>;
}

export function ProjectsPage({ route, onNavigate }: {
  readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const slug = objectSlug(route);
  const index = useQuery(spaceQueries.index());
  // One project's own page also carries the whole project list; it keeps the object readable
  // when the index is not (yet) there, e.g. restored offline.
  // Only when the index cannot name it (unreadable, or restored without it) is the
  // whole object page read; otherwise the index alone paints the Project.
  const indexed = Boolean(slug) && Boolean(index.data?.projects.some((item) => item.slug === slug));
  const detail = useQuery({ ...spaceQueries.resource("project", slug),
    enabled: Boolean(slug) && !indexed && !index.isPending });
  const projects = useMemo(() => {
    const indexed = index.data?.projects ?? [];
    return indexed.length ? indexed : detail.data?.projects.flatMap((group) => group.projects) ?? [];
  }, [index.data, detail.data]);
  const total = index.data?.total ?? projects.length;
  const project = slug ? projects.find((item) => item.slug === slug) : undefined;
  const target: ActionTarget | undefined = slug ? { kind: "project", id: slug, title: project?.title ?? slug } : undefined;
  useSeen("project", project ? `project://${project.slug}` : null);
  useReportView(project ? `project://${project.slug}` : null);

  const [editing, setEditing] = useState(false);
  const [receipt, setReceipt] = useState<TrashReceipt | null>(null);
  const [restoring, setRestoring] = useState(false);
  const [restoreError, setRestoreError] = useState("");
  const [directory, setDirectory] = useState("");
  useEffect(() => { setEditing(false); }, [slug, route.params.doc]);
  useEffect(() => { setReceipt(null); setRestoreError(""); }, [slug]);

  // Handlers read the selection at the moment they run.
  // The Project itself comes first; its folders are read once the index has answered.
  const editable = useEditableRoots(slug, useAfterPrimary(!index.isPending));
  const live = useRef({ slug, route, path: route.params.path ?? "", doc: route.params.doc ?? "", editable });
  live.current = { slug, route, path: route.params.path ?? "", doc: route.params.doc ?? "", editable };
  // A dropped file goes where the person is looking. Whether that folder takes
  // it is the server's answer, shown as such: never a silent move to the root.
  const uploadDirectory = route.params.path ?? "";

  useEffect(() => {
    const refresh = (...paths: string[]) => Promise.all([...new Set(paths)].map((path) =>
      client.invalidateQueries({ queryKey: queryKeys.space.resources(live.current.slug, path) })));
    const selectedPage = (): { rel: string; ref: string } | null => {
      const { slug: current, doc, editable: roots } = live.current;
      const rel = relative(current, doc);
      return doc && writable(rel, roots) ? { rel, ref: doc } : null;
    };
    const needPage = (context: Parameters<DirectActionHandler>[0]) =>
      context.notify("先在项目内容里打开一页。", true);
    const lifecycle = (action: "pause" | "resume", label: string, body: string): DirectActionHandler => async (context) => {
      const { slug: current } = live.current;
      const title = context.target?.title ?? current;
      await confirmAndCall({
        confirm: () => ({ title: `${label}「${title}」？`, body, confirmLabel: label }),
        call: async () => {
          await spaceApi.projectLifecycle(current, action, await spaceApi.projectRevision(current));
          await client.invalidateQueries({ queryKey: queryKeys.space.all });
        },
        done: `已${label}「${title}」。`,
      })(context);
    };
    const handlers: Record<string, DirectActionHandler> = {
      "project.share-draft": (context) => {
        const { slug: current, doc, path } = live.current;
        if (!current) { context.notify("先打开要分享的项目。", true); return; }
        const chosen = doc ? relative(current, doc) : path;
        context.open("生成项目分享草稿", (close) => <ShareDraftForm kind="project" sourceRef={`project://${current}`}
          title={context.target?.title || current} initialPaths={chosen ? [chosen] : []} onCancel={close}
          onSubmitting={() => { close(); context.navigate("/cockpit?v=user&user_view=sent"); }}
          onCreated={(draft) => { close(); context.navigate(shareDraftHref(draft.id)); }} />);
      },
      "project.new-page": (context) => {
        const { slug: current, path, route: at, editable: roots } = live.current;
        const folder = writable(path, roots) ? path : "";
        context.open("新建一页", (close) => <NameForm label="页面名称" placeholder="例如 会议记录" onDone={close}
          note={`新页面放在「${folder ? folder.split("/").map(displayName).join(" / ") : "项目根目录"}」里。`}
          submit={async (name) => {
            const file = /\.[a-z0-9]+$/i.test(name) ? name : `${name}.md`;
            // Without an etag the server only creates: a page of that name is never overwritten.
            const result = await spaceApi.writeResource(current, projectResourceRef(current, childPath(folder, file)), `# ${name.replace(/\.md$/i, "")}\n`)
              .catch((reason: unknown) => {
                throw (reason as { status?: unknown } | null)?.status === 409 ? new Error("同名页已存在，换个名字。") : reason;
              });
            await refresh(folder);
            onNavigate(projectHref(at, current, { path: folder, doc: result.ref }));
          }} />);
      },
      "project.upload": (context) => {
        context.open("上传", (close) => <div className="oc-project-form">
          <label>选择一个文件<input type="file" autoFocus onChange={(event) => {
            const file = event.currentTarget.files?.[0];
            if (!file) return;
            close();
            // The same confirmation as a file dropped on the window.
            window.dispatchEvent(new CustomEvent("cockpit-files-dropped", { detail: [file], cancelable: true }));
          }} /></label>
          <p>文件会放进当前目录；在项目概况时放进项目根目录，确认后才上传。</p>
          <div className="oc-resource-dialog__actions"><button type="button" onClick={close}>取消</button></div>
        </div>);
      },
      "project.edit": async (context) => {
        const page = selectedPage();
        if (!page) { needPage(context); return; }
        const body = await spaceApi.resourceBody(live.current.slug, page.ref);
        if (body.encoding === "base64" || body.truncated) {
          context.notify("只有完整读取的文本可以直接编辑；二进制文件请通过上传替换。", true);
          return;
        }
        setEditing(true);
      },
      "project.move": (context) => {
        const page = selectedPage();
        const { slug: current, route: at, path, editable: roots } = live.current;
        const selected = page ?? (path && writable(path, roots) ? { rel: path, ref: "" } : null);
        if (!selected) { context.notify("先打开要移动的文件或目录。", true); return; }
        context.open("移动", (close) => <NameForm label="移动到" initial={selected.rel} onDone={close}
          note="填写项目内的新相对路径，例如 访谈/已整理/摘要.md；只写名字就是改名。"
          submit={async (value) => {
            const destination = value.includes("/") ? value : childPath(parentOf(selected.rel), value);
            // Moving is one write transaction; do not couple its etag read to
            // a render query that the resource stream may cancel mid-submit.
            const etag = selected.ref ? (await spaceApi.resourceBody(current, selected.ref)).etag
              : (await spaceApi.resources(current, parentOf(selected.rel))).entries.find((entry) => relative(current, entry.ref) === selected.rel)?.etag;
            if (!etag) throw new Error("这一项已经变了，请刷新后再试。");
            const result = await spaceApi.moveResource(current, selected.rel, destination, etag);
            await refresh(parentOf(selected.rel), parentOf(destination), destination);
            onNavigate(projectHref(at, current, selected.ref
              ? { path: parentOf(destination), doc: result.ref } : { path: destination }));
          }} />);
      },
      "project.trash": async (context) => {
        const { slug: current, path, doc, route: at, editable: roots } = live.current;
        const docRel = relative(current, doc);
        const rel = doc && writable(docRel, roots) ? docRel : writable(path, roots) ? path : "";
        if (!rel) { context.notify("先打开要回收的文件或目录。", true); return; }
        const name = displayName(rel.split("/").at(-1) ?? rel);
        if (!await context.confirm({ title: `回收「${name}」？`, body: "回收的内容记在这个项目的历史里，可以从历史恢复。", confirmLabel: "回收", danger: true })) return;
        try {
          const parent = parentOf(rel);
          // This read is part of one mutation, not a render subscription. A
          // resource-stream invalidation may cancel an in-flight React Query
          // fetch; use the direct reader so confirmation cannot surface a
          // library CancelledError before the write is even attempted.
          const listing = await spaceApi.resources(current, parent);
          const etag = listing.entries.find((entry) => relative(current, entry.ref) === rel)?.etag;
          if (!etag) throw new Error("这一项已经变了，请刷新后再试。");
          const result = await spaceApi.trashResource(current, rel, etag);
          setRestoreError("");
          setReceipt({ history: result.history ?? [], directories: result.directories ?? [], name, parent });
          await refresh(parent);
          onNavigate(projectHref(at, current, { path: parent }));
          context.notify(`已回收「${name}」。`);
        } catch (reason) { context.notify(failure(reason, "没有回收，请重试。"), true); }
      },
      "project.archive": async (context) => {
        const { slug: current } = live.current;
        const title = context.target?.title ?? current;
        await confirmAndCall({
          confirm: () => ({ title: `归档「${title}」？`, body: "归档后不能撤回，资料变为只读；项目不再算作进行中。", confirmLabel: "归档", danger: true }),
          call: async () => {
            await spaceApi.projectLifecycle(current, "archive", await spaceApi.projectRevision(current));
            await client.invalidateQueries({ queryKey: queryKeys.space.all });
          },
          done: `已归档「${title}」。`,
        })(context);
      },
      "project.pause": lifecycle("pause", "暂停", "暂停后项目不再算作进行中，资料照常可读写；随时可以继续。"),
      "project.resume": lifecycle("resume", "继续", "项目回到进行中。"),
    };
    return registerDirectActions("project", handlers);
  }, [client, onNavigate]);

  const restore = async () => {
    if (!receipt || restoring) return;
    setRestoring(true); setRestoreError("");
    try {
      for (const path of receipt.directories) await spaceApi.mkdirResource(slug, path);
      for (const id of receipt.history) await spaceFilesApi.restore(id);
      await client.invalidateQueries({ queryKey: queryKeys.space.resources(slug, receipt.parent) });
      setReceipt(null);
    } catch (reason) { setRestoreError(failure(reason, "恢复尚未完成；已恢复的部分保留，请核对后重试。")); }
    finally { setRestoring(false); }
  };

  const upload = async (file: File) => {
    const ref = projectResourceRef(slug, childPath(uploadDirectory, file.name));
    const result = await spaceApi.uploadResource(slug, ref, await readFile(file));
    await client.invalidateQueries({ queryKey: queryKeys.space.resources(slug, uploadDirectory) });
    onNavigate(projectHref(route, slug, { path: uploadDirectory, doc: result.ref }));
  };

  const collection = <ProjectWall projects={projects} route={route} loading={index.isPending}
    failed={index.isError && !index.data ? failure(index.error, "") || "连接没有响应" : ""}
    onRetry={() => void index.refetch()} onNavigate={onNavigate} />;

  const explorer: ExplorerSpec | undefined = slug ? {
    back: { label: "全部项目", href: projectHref(route, "") }, label: "项目目录",
    search: { value: directory, onChange: setDirectory, placeholder: "在项目里找…", label: "查找项目" },
    tree: <ProjectExplorerTree projects={projects} selected={slug} query={directory} path={route.params.path ?? ""} doc={route.params.doc ?? ""}
      onOpenProject={(next) => onNavigate(projectHref(route, next))}
      onOpenFolder={(rel, open) => onNavigate(projectHref(route, slug, { path: open ? rel : parentOf(rel) }))}
      onOpenPage={(entry) => onNavigate(projectHref(route, slug, { path: parentOf(relative(slug, entry.ref)), doc: entry.ref }))} />,
  } : undefined;
  // What holds for the opened project: its status, and whether an editable page or folder is open (spec 9.6).
  const docRel = relative(slug, route.params.doc ?? "");
  const facts = project ? projectFacts(project, {
    page: Boolean(route.params.doc), folder: Boolean(route.params.path),
    writable: route.params.doc ? writable(docRel, editable) : writable(route.params.path ?? "", editable),
  }) : undefined;

  const object = !slug ? null
    : !project ? index.isPending || detail.isPending ? <Skeleton variant="page" label="正在读取项目" />
      : <div className="oc-project-state" role="alert"><p>找不到这个项目，它可能已被删除或改了名字。</p>
        <button type="button" onClick={() => onNavigate("/cockpit?v=projects")}>回到全部项目</button></div>
    : <article className="oc-object oc-project-object" aria-label={project.title}>
      {!route.params.path && !route.params.doc && !route.params.q ? <>
        <ProjectFacts project={project} projects={projects} onNavigate={onNavigate} />
        {projects.some((item) => item.parent === project.slug) ? <section className="oc-project-topics" aria-label="子主题">
          <h2>子主题</h2><ul>{projects.filter((item) => item.parent === project.slug).map((item) =>
            <li key={item.slug}><a href={projectHref(route, item.slug)} onClick={(event) => { event.preventDefault(); onNavigate(projectHref(route, item.slug)); }}>{item.title}</a></li>)}</ul>
        </section> : null}
      </> : null}
      <ProjectContent project={project} route={route} editable={editable} editing={editing} onEditing={setEditing}
        receipt={receipt} restoring={restoring} restoreError={restoreError} onRestore={() => void restore()} onNavigate={onNavigate} />
      <FileDropReview target={`${project.title} / ${uploadDirectory ? uploadDirectory.split("/").map(displayName).join(" / ") : "项目根目录"}`}
        validate={validFile} onConfirm={upload} />
    </article>;

  return <ResourcePage module="project" primaryPending={index.isPending} target={target} label="项目" facts={facts}
    heading={{ title: "项目", summary: index.isPending ? "正在读取…" : `${total} 个项目` }}
    view={slug ? undefined : <ProjectFilters projects={projects} route={route} onNavigate={onNavigate} />}
    bar={project ? <><span className="oc-region-bar__title"><b>项目</b><small>{[project.parent ? projects.find((item) => item.slug === project.parent)?.title ?? project.parent : "", project.title].filter(Boolean).join(" / ")}</small></span>
      <a className="oc-project-work-link" href={projectWorkHref(project.slug)}
        onClick={(event) => { event.preventDefault(); onNavigate(projectWorkHref(project.slug)); }}>相关工作</a>
      <span className="oc-region-bar__grow" /><ProjectSearch route={route} slug={project.slug} /></> : undefined}
    collection={collection} explorer={explorer} object={object} onNavigate={onNavigate} />;
}
