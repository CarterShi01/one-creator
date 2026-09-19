import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useInfiniteQuery, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { IndexEntry } from "@oc/contract/authority-read";
import type { KnowledgePage } from "@oc/contract/experience";
import type { TaskContextDocument } from "@oc/contract/task";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { knowledgeApi, knowledgeQueries, queryKeys, spaceQueries } from "@/query";
import { ChatSurface } from "../assistant/chat-surface";
import "./knowledge-surface.css";

function href(kind: "memory" | "notebook", selected?: string): string {
  const params = kind === "memory"
    ? new URLSearchParams({ v: "map", kind: "memory" })
    : new URLSearchParams({ v: "memory", knowledge: "notebook" });
  if (selected) params.set(kind === "memory" ? "doc" : "note", selected);
  return `/?${params.toString()}`;
}

function taskRecordHref(values: { project?: string; root?: string; task?: string; doc?: string }): string {
  const params = new URLSearchParams({ v: "map", kind: "memory", memory_view: "tasks" });
  for (const [key, value] of Object.entries(values)) if (value) params.set(key, value);
  return `/?${params.toString()}`;
}

function MemoryTabs({ active, onNavigate }: { readonly active: "long-term" | "tasks"; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="记忆层级" current={active} onNavigate={onNavigate} items={[
    { id: "long-term", label: "长期记忆", href: href("memory") },
    { id: "tasks", label: "任务记录", href: taskRecordHref({}) },
  ]} />;
}

function notebookHref(view: "agent" | "source", selected?: string): string {
  const params = new URLSearchParams({ v: "memory", knowledge: "notebook", notebook: view });
  if (selected) params.set(view === "agent" ? "notebook_session" : "note", selected);
  return `/?${params.toString()}`;
}

function NotebookTabs({ active, onNavigate }: { readonly active: "agent" | "source"; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="笔记三级导航" current={active} onNavigate={onNavigate} items={[
    { id: "source", label: "笔记速览", href: notebookHref("source") },
    { id: "agent", label: "笔记管理", href: notebookHref("agent") },
  ]} />;
}
function entryRef(entry: IndexEntry): string { return typeof entry.ref === "string" ? entry.ref : ""; }
function entryName(entry: IndexEntry): string { return String(entry.name ?? entry.slug ?? entry.ref ?? "未命名材料"); }
function sourceState(page: KnowledgePage, sourceName: "memory" | "notebook"): "normal" | "partial" {
  return page.sources[sourceName]?.ok === false ? "partial" : "normal";
}

function directoryOf(path: string): string {
  return path.includes("/") ? path.split("/")[0]! : "根目录";
}

function titleOf(path: string): string {
  return path.split("/").at(-1) || path;
}

function Reader({ title, provenance, selected, pending, error, content, truncated, onBack }: {
  readonly title: string; readonly provenance: string; readonly pending: boolean; readonly error: unknown;
  readonly selected: boolean; readonly content: string | undefined; readonly truncated?: boolean; readonly onBack: () => void;
}) {
  return <article className="oc-m6-bound-reader"><header><button type="button" onClick={onBack}>← 返回索引</button><span>ORIGINAL MATERIAL</span><h2>{title}</h2><code>{provenance}</code></header>
    <div>{pending ? <p>正在按需读取正文…</p> : error ? <p role="alert">{error instanceof Error ? error.message : "正文读取失败"}</p>
      : content !== undefined ? <>{truncated ? <p className="oc-m6-reader-truncated" role="status">正文超过单次读取上限，当前显示前 20 KB 原文。</p> : null}{content.length ? <pre>{content}</pre> : <p>这份材料的正文为空。</p>}</>
      : <p>{selected ? "正文没有返回；请重新读取。" : "选择一份材料查看原文。"}</p>}</div></article>;
}

function LongTermMemorySurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const [searchMode, setSearchMode] = useState<"name" | "semantic">("name");
  const [submitted, setSubmitted] = useState("");
  const search = useQuery(knowledgeQueries.memorySearch(submitted));
  const rows = page.memory ? [...page.memory.global, ...page.memory.projects].filter((entry) => entryRef(entry)) : [];
  const visible = rows.filter((entry) => `${entryName(entry)} ${entryRef(entry)}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = route.params.doc ?? "";
  const selectedEntry = rows.find((entry) => entryRef(entry) === selected);
  // Search can link a Task or Project Memory file outside the shallow index.
  // The existing owner read endpoints re-authorize every selected stable ref.
  const memorySelected = selected.startsWith("memory://");
  const projectSelected = /^project:\/\/([^/]+)\/context\/memory\//.exec(selected);
  const body = useQuery({ ...knowledgeQueries.memory(selected), enabled: memorySelected });
  const projectBody = useQuery({ ...spaceQueries.document(projectSelected?.[1] ?? "", selected), enabled: Boolean(projectSelected) });
  return <F3IndexReader label="空间记忆" state={page.memory === null ? "unavailable" : sourceState(page, "memory")} onRetry={() => window.location.reload()} route={{ canonicalHref: href("memory"), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Space · Memory" title="长期记忆" meta={<span>{page.memory === null ? "索引不可达" : `${rows.length} 份已授权材料`} · 正文按需读取</span>} />}
    tertiaryNavigation={<MemoryTabs active="long-term" onNavigate={onNavigate} />}
    secondary={<section className="oc-m6-bound-index"><label><span>{searchMode === "name" ? "查找长期记忆" : "检索已授权记忆（含任务记录）"}</span><input type="search" maxLength={2000} value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${rows.length} 份材料`} /></label>
    <div role="group" aria-label="记忆查找模式"><button type="button" aria-pressed={searchMode === "name"} onClick={() => setSearchMode("name")}>名称</button><button type="button" aria-pressed={searchMode === "semantic"} onClick={() => setSearchMode("semantic")}>语义</button>{searchMode === "semantic" ? <button type="button" disabled={!query.trim() || search.isFetching} onClick={() => { if (query.trim() === submitted) void search.refetch(); else setSubmitted(query.trim()); }}>搜索</button> : null}</div>
    {searchMode === "semantic" ? <div aria-live="polite">{search.isError ? <p role="alert">{search.error instanceof Error ? search.error.message : "语义检索失败"}</p> : search.isFetching ? <p>正在检索…</p> : !submitted ? <p>输入内容后点击搜索；不会自动调用模型。</p> : <><p>{search.data?.count ?? 0} 个正文命中 · 任务记录不等于长期事实</p>{search.data?.hits.map((hit) => <button key={hit.ref} type="button" onClick={() => onNavigate(href("memory", hit.ref))}><span>{hit.name}</span><small>{hit.ref} · {hit.scope} · {hit.score.toFixed(3)}</small><p>{hit.snippet}</p></button>)}</>}</div> : !visible.length ? <p>当前范围没有匹配的记忆。</p> : visible.map((entry) => <button key={entryRef(entry)} type="button" aria-current={selected === entryRef(entry) || undefined} onClick={() => onNavigate(href("memory", entryRef(entry)))}><span>{entryName(entry)}</span><small>{entryRef(entry)}</small><em>{typeof entry.bytes === "number" ? `${entry.bytes} B` : "SIZE —"}</em></button>)}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}><Reader title={selectedEntry ? entryName(selectedEntry) : selected || "记忆正文"} provenance={selected || "尚未选择 Authority ref"} selected={Boolean(selected)} pending={projectSelected ? projectBody.isPending : memorySelected && body.isPending} error={selected && !memorySelected && !projectSelected ? new Error("无效的记忆地址。") : projectSelected ? projectBody.error : body.error}
      content={projectSelected ? projectBody.data?.content : body.data?.content} onBack={() => onNavigate(href("memory"))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Scope", value: "authorized global/project/task" }, { label: "Trust", value: selected.includes("/tasks/") ? "working / archived, not curated" : "owner-managed memory" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

const taskDocumentLabels: Record<TaskContextDocument["name"], string> = {
  "spec.md": "事项说明", "brief.md": "任务约定", "inherited.md": "上游交接",
  "notes.md": "续做笔记", "findings.md": "执行发现", "acceptance.md": "验收证据",
};

function TaskRecordsSurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const projectsQuery = useInfiniteQuery(spaceQueries.index("projects"));
  const projects = projectsQuery.data?.pages.flatMap((value) => value.projects) ?? [];
  const project = route.params.project ?? "";
  const records = useInfiniteQuery(spaceQueries.taskRecords(project, route.params.q ?? ""));
  const roots = records.data?.pages.flatMap((value) => value.tasks) ?? [];
  const root = route.params.root ?? "";
  const dag = useQuery({ ...spaceQueries.taskDag(project, root), enabled: Boolean(project && root) });
  const task = route.params.task || root;
  const context = useQuery({ ...spaceQueries.context(project, task), enabled: Boolean(project && task) });
  const selected = context.data?.documents.find((document) => document.ref === route.params.doc);
  const projectTitle = projects.find((item) => item.slug === project)?.title ?? project;
  const boardPending = Boolean(project) && records.isPending;
  return <F3IndexReader label="任务记录" state={records.isError || dag.isError || context.isError ? "partial" : "normal"} route={{ canonicalHref: taskRecordHref({ project }), detailParam: "doc", selectionActive: Boolean(task), restorationKey: "task-record-title" }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Space · Memory · Task records" title="任务记录" meta={<span>{project ? `${projectTitle} · ${roots.length} 件已载入` : "先选择项目"} · 按 Root Task 组织</span>} />}
    tertiaryNavigation={<MemoryTabs active="tasks" onNavigate={onNavigate} />}
    toolbar={<div className="oc-m6-task-record-toolbar"><label><span>项目</span><select value={project} onChange={(event) => onNavigate(taskRecordHref({ project: event.target.value }))}><option value="">选择项目</option>{projects.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>{projectsQuery.hasNextPage ? <button type="button" onClick={() => void projectsQuery.fetchNextPage()}>加载更多项目</button> : null}</div>}
    secondary={<section className="oc-m6-task-record-index">{!project ? <p>选择项目后，这里按完整任务列出执行记录。</p> : boardPending ? <p>正在读取任务记录…</p> : !roots.length ? <p>这个项目还没有可查看的完整任务。</p> : <>{roots.map((item) => <div key={item.id} data-active={root === item.id || undefined}><button type="button" onClick={() => onNavigate(taskRecordHref({ project, root: item.id, task: item.id }))}><small>ROOT #{item.id} · {item.status}</small><strong>{item.title}</strong><em>{item.dag.size ?? 1} TASK</em></button>{root === item.id && dag.data ? <div>{dag.data.cards.map((node) => <button type="button" key={node.id} aria-current={task === node.id || undefined} onClick={() => onNavigate(taskRecordHref({ project, root: item.id, task: node.id }))}><span>#{node.id}{node.id === dag.data!.root_id ? " · ROOT" : ""}</span><strong>{node.title}</strong></button>)}</div> : null}</div>)}{records.hasNextPage ? <button type="button" onClick={() => void records.fetchNextPage()} disabled={records.isFetchingNextPage}>{records.isFetchingNextPage ? "正在加载…" : "加载更多任务记录"}</button> : null}</>}</section>}
    primary={<section className="oc-m6-task-record" id="task-record-title" tabIndex={-1}>{!task ? <div><span>TASK MEMORY</span><h2>选择一件完整任务</h2><p>进入后可以沿 DAG 查看每个执行 Task 的交接、发现和验收证据。</p></div> : context.isPending ? <p>正在读取 Task Context…</p> : context.isError ? <p role="alert">{context.error instanceof Error ? context.error.message : "Task Context 不可达"}</p> : <><header><div><span>{task === root ? "ROOT TASK" : "EXECUTION TASK"} · #{task}</span><h2>{dag.data?.cards.find((item) => item.id === task)?.title ?? `Task #${task}`}</h2></div><code>{context.data?.context_ref}</code></header><nav aria-label="Task Context 文档">{context.data?.documents.map((document) => <button type="button" key={document.name} aria-current={selected?.name === document.name || undefined} disabled={!document.present} onClick={() => onNavigate(taskRecordHref({ project, root, task, doc: document.ref }))}><strong>{taskDocumentLabels[document.name]}</strong><small>{document.present ? `${document.bytes} B` : "等待产生"}</small></button>)}</nav>{selected ? <Reader title={taskDocumentLabels[selected.name]} provenance={selected.ref} selected pending={false} error={null} content={selected.content} truncated={selected.truncated} onBack={() => onNavigate(taskRecordHref({ project, root, task }))} /> : <div className="oc-m6-task-record-guide"><strong>{task === root ? "先看事项说明，再看各节点的执行证据" : "这个节点的五份材料按执行过程生成"}</strong><p>任务记录是本次执行材料，不会因为出现在 Memory 中就自动成为长期事实。</p></div>}</>}</section>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Lifecycle", value: "Kanboard Task / DAG" }, { label: "Body", value: "Memory task scope" }, { label: "Trust", value: context.data?.trust ?? "working or archived" }]} />} />;
}

function NotebookSourceSurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const [query, setQuery] = useState("");
  const [openDirectories, setOpenDirectories] = useState<Set<string>>(new Set());
  const [capturing, setCapturing] = useState(false);
  const [capture, setCapture] = useState({ kind: "fleeting" as "fleeting" | "deposit" | "idea", title: "", body: "", source: "" });
  const paths = (page.notebook ?? []).map((entry) => entry.name);
  const selected = route.params.note ?? "";
  const exists = paths.includes(selected);
  const body = useQuery({ ...knowledgeQueries.note(selected), enabled: exists });
  const groups = useMemo(() => {
    const filtered = paths.filter((path) => path.toLowerCase().includes(query.trim().toLowerCase()));
    const grouped = new Map<string, string[]>();
    for (const path of filtered) { const dir = directoryOf(path); grouped.set(dir, [...(grouped.get(dir) ?? []), path]); }
    return [...grouped.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [paths, query]);
  useEffect(() => {
    if (!selected || !exists) return;
    const directory = directoryOf(selected);
    setOpenDirectories((current) => current.has(directory) ? current : new Set(current).add(directory));
  }, [exists, selected]);
  const searching = Boolean(query.trim());
  const captureMutation = useMutation({
    mutationFn: () => knowledgeApi.capture({
      note_kind: capture.kind, body: capture.body.trim(),
      ...(capture.title.trim() ? { title: capture.title.trim() } : {}),
      ...(capture.source.trim() ? { source_ref: capture.source.trim() } : {}),
      context: { view: "knowledge.notebook", ...(selected ? { selection: selected } : {}) },
    }),
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: queryKeys.knowledge.page() });
      setCapture({ kind: "fleeting", title: "", body: "", source: "" });
      setCapturing(false);
      onNavigate(notebookHref("source", result.relpath));
    },
  });
  const submitCapture = (event: FormEvent) => { event.preventDefault(); if (capture.body.trim()) captureMutation.mutate(); };
  const toggleDirectory = (directory: string) => setOpenDirectories((current) => {
    const next = new Set(current);
    if (next.has(directory)) next.delete(directory); else next.add(directory);
    return next;
  });
  return <F3IndexReader label="人的笔记" state={page.notebook === null ? "unavailable" : sourceState(page, "notebook")} onRetry={() => window.location.reload()} route={{ canonicalHref: notebookHref("source"), detailParam: "note", selectionActive: Boolean(selected || capturing), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Knowledge · Notebook" title="人的笔记" meta={<span>{page.notebook === null ? "索引不可达" : `${paths.length} 份已授权材料`} · 正文按需读取</span>} actions={<button type="button" onClick={() => { captureMutation.reset(); setCapturing(true); }}>＋ 快速记下</button>} />}
    tertiaryNavigation={<NotebookTabs active="source" onNavigate={onNavigate} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
    {!groups.length ? <p>{paths.length ? "当前范围没有匹配的笔记。" : "当前 Vault 还没有 Markdown 笔记。"}</p> : groups.map(([dir, items]) => { const expanded = searching || openDirectories.has(dir); return <div className="oc-m6-note-group" key={dir}><button className="oc-m6-note-folder" type="button" aria-expanded={expanded} onClick={() => toggleDirectory(dir)}><span aria-hidden>{expanded ? "⌄" : "›"}</span><strong>{dir}</strong><em>{items.length}</em></button>{expanded ? <div className="oc-m6-note-entries">{items.map((path) => <button className="oc-m6-note-entry" type="button" key={path} aria-current={selected === path || undefined} onClick={() => onNavigate(notebookHref("source", path))}><span>{path.slice(dir === "根目录" ? 0 : dir.length + 1)}</span><small>{path}</small><em>RAW</em></button>)}</div> : null}</div>; })}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}>{capturing ? <form className="oc-m6-note-capture" onSubmit={submitCapture}><header><button type="button" onClick={() => setCapturing(false)}>← 返回索引</button><span>CAPTURE TO NOTEBOOK</span><h2>快速记下</h2><p>这里只做有来源、可追溯的快速收集；后续整理仍交给 Notebook Hermes 或你的笔记工具。</p></header><label>记录类型<select value={capture.kind} onChange={(event) => setCapture({ ...capture, kind: event.target.value as typeof capture.kind })}><option value="fleeting">随手想法</option><option value="deposit">带出处的结论</option><option value="idea">暂不推进的想法</option></select></label><label>标题<input maxLength={200} value={capture.title} onChange={(event) => setCapture({ ...capture, title: event.target.value })} placeholder="可选，便于稍后找到" /></label><label>正文<textarea required maxLength={20000} rows={10} value={capture.body} onChange={(event) => setCapture({ ...capture, body: event.target.value })} placeholder="记下事实、判断或下一步…" /></label>{capture.kind === "deposit" ? <label>出处<input required maxLength={256} value={capture.source} onChange={(event) => setCapture({ ...capture, source: event.target.value })} placeholder="receipt://… 或 kanban://…" /></label> : null}<div><button type="submit" disabled={captureMutation.isPending || !capture.body.trim()}>{captureMutation.isPending ? "正在写入…" : "写入 Notebook"}</button><button type="button" onClick={() => setCapturing(false)}>取消</button></div>{captureMutation.isError ? <p role="alert">{captureMutation.error instanceof Error ? captureMutation.error.message : "写入失败"}</p> : null}</form> : <Reader title={selected ? titleOf(selected) : "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} selected={Boolean(selected)} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} truncated={body.data?.truncated ?? false} onBack={() => onNavigate(notebookHref("source"))} />}</div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

function KnowledgeDataSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery(knowledgeQueries.page());
  const notebook = surfaceId === "knowledge.notebook";
  const tasks = route.params.memory_view === "tasks";
  if (page.isPending || page.isError) return <F3IndexReader
    label={notebook ? "人的笔记" : tasks ? "任务记录" : "空间记忆"}
    state={page.isError ? "error" : "loading"}
    route={{ canonicalHref: notebook ? notebookHref("source") : tasks ? taskRecordHref({}) : href("memory"), restorationKey: notebook ? "knowledge-title" : tasks ? "task-record-title" : "knowledge-title" }}
    identity={<IdentityBand eyebrow={notebook ? "Knowledge · Notebook" : tasks ? "Space · Memory · Task records" : "Space · Memory"} title={notebook ? "人的笔记" : tasks ? "任务记录" : "长期记忆"} meta={<span>{page.isError ? "知识索引暂不可达" : "正在读取知识索引"}</span>} />}
    tertiaryNavigation={notebook ? <NotebookTabs active="source" onNavigate={onNavigate} /> : <MemoryTabs active={tasks ? "tasks" : "long-term"} onNavigate={onNavigate} />}
    {...(page.isError ? { onRetry: () => void page.refetch() } : {})}
  />;
  if (surfaceId === "knowledge.notebook") return <NotebookSourceSurface page={page.data} route={route} onNavigate={onNavigate} />;
  return route.params.memory_view === "tasks"
    ? <TaskRecordsSurface page={page.data} route={route} onNavigate={onNavigate} />
    : <LongTermMemorySurface page={page.data} route={route} onNavigate={onNavigate} />;
}

export function M6KnowledgeSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "knowledge.notebook" && route.params.notebook === "agent") {
    return <ChatSurface route={route} onNavigate={onNavigate} variant="notebook" tertiaryNavigation={<NotebookTabs active="agent" onNavigate={onNavigate} />} />;
  }
  return <KnowledgeDataSurface surfaceId={surfaceId} route={route} onNavigate={onNavigate} />;
}
