import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { IndexEntry } from "@oc/contract/authority-read";
import type { KnowledgePage } from "@oc/contract/experience";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { knowledgeQueries } from "@/query";
import { ChatSurface } from "../assistant/chat-surface";
import "./knowledge-surface.css";

function href(kind: "memory" | "notebook", selected?: string): string {
  const params = kind === "memory"
    ? new URLSearchParams({ v: "map", kind: "memory" })
    : new URLSearchParams({ v: "memory", knowledge: "notebook" });
  if (selected) params.set(kind === "memory" ? "doc" : "note", selected);
  return `/?${params.toString()}`;
}

function notebookHref(view: "agent" | "source", selected?: string): string {
  const params = new URLSearchParams({ v: "memory", knowledge: "notebook" });
  if (view === "source") params.set("notebook", "source");
  if (selected) params.set(view === "agent" ? "notebook_session" : "note", selected);
  return `/?${params.toString()}`;
}

function NotebookTabs({ active, onNavigate }: { readonly active: "agent" | "source"; readonly onNavigate: (href: string) => void }) {
  return <nav className="oc-m6-knowledge-tabs" aria-label="笔记三级导航">
    {(["source", "agent"] as const).map((tab) => <a key={tab} href={notebookHref(tab)} aria-current={active === tab ? "page" : undefined} onClick={(event) => { if (event.button === 0 && !event.metaKey && !event.ctrlKey && !event.shiftKey && !event.altKey) { event.preventDefault(); onNavigate(notebookHref(tab)); } }}>{tab === "source" ? "笔记速览" : "笔记管理"}</a>)}
  </nav>;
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

function State({ error, retry }: { readonly error?: unknown; readonly retry?: () => void }) {
  return <section className="oc-m6-knowledge-state" role={error ? "alert" : "status"}><span>{error ? "SOURCE FAILURE" : "INDEXING"}</span>
    <h1>{error ? "知识索引没有到达" : "正在装订知识索引"}</h1><p>{error instanceof Error ? error.message : "正文不会随索引一起传输。"}</p>
    {retry ? <button type="button" onClick={retry}>重新读取</button> : null}</section>;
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

function MemorySurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const rows = page.memory ? [...page.memory.global, ...page.memory.projects].filter((entry) => entryRef(entry)) : [];
  const visible = rows.filter((entry) => `${entryName(entry)} ${entryRef(entry)}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = route.params.doc ?? "";
  const selectedEntry = rows.find((entry) => entryRef(entry) === selected);
  const body = useQuery({ ...knowledgeQueries.memory(selected), enabled: Boolean(selectedEntry) });
  return <F3IndexReader label="空间记忆" state={page.memory === null ? "unavailable" : sourceState(page, "memory")} onRetry={() => window.location.reload()} route={{ canonicalHref: href("memory"), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Space · Memory" title="长期记忆" meta={<span>{page.memory === null ? "索引不可达" : `${rows.length} 份已授权材料`} · 正文按需读取</span>} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找长期记忆</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${rows.length} 份材料`} /></label>
    {!visible.length ? <p>当前范围没有匹配的记忆。</p> : visible.map((entry) => <button key={entryRef(entry)} type="button" aria-current={selected === entryRef(entry) || undefined} onClick={() => onNavigate(href("memory", entryRef(entry)))}><span>{entryName(entry)}</span><small>{entryRef(entry)}</small><em>{typeof entry.bytes === "number" ? `${entry.bytes} B` : "SIZE —"}</em></button>)}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}><Reader title={selectedEntry ? entryName(selectedEntry) : selected || "记忆正文"} provenance={selected || "尚未选择 Authority ref"} selected={Boolean(selected)} pending={Boolean(selectedEntry) && body.isPending} error={selected && !selectedEntry ? new Error("这份记忆不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} onBack={() => onNavigate(href("memory"))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Memory authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

function NotebookSourceSurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const [openDirectories, setOpenDirectories] = useState<Set<string>>(new Set());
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
  const toggleDirectory = (directory: string) => setOpenDirectories((current) => {
    const next = new Set(current);
    if (next.has(directory)) next.delete(directory); else next.add(directory);
    return next;
  });
  return <><NotebookTabs active="source" onNavigate={onNavigate} /><F3IndexReader label="人的笔记" state={page.notebook === null ? "unavailable" : sourceState(page, "notebook")} onRetry={() => window.location.reload()} route={{ canonicalHref: notebookHref("source"), detailParam: "note", selectionActive: Boolean(selected), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Knowledge · Notebook" title="人的笔记" meta={<span>{page.notebook === null ? "索引不可达" : `${paths.length} 份已授权材料`} · 正文按需读取</span>} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
    {!groups.length ? <p>{paths.length ? "当前范围没有匹配的笔记。" : "当前 Vault 还没有 Markdown 笔记。"}</p> : groups.map(([dir, items]) => { const expanded = searching || openDirectories.has(dir); return <div className="oc-m6-note-group" key={dir}><button className="oc-m6-note-folder" type="button" aria-expanded={expanded} onClick={() => toggleDirectory(dir)}><span aria-hidden>{expanded ? "⌄" : "›"}</span><strong>{dir}</strong><em>{items.length}</em></button>{expanded ? <div className="oc-m6-note-entries">{items.map((path) => <button className="oc-m6-note-entry" type="button" key={path} aria-current={selected === path || undefined} onClick={() => onNavigate(notebookHref("source", path))}><span>{path.slice(dir === "根目录" ? 0 : dir.length + 1)}</span><small>{path}</small><em>RAW</em></button>)}</div> : null}</div>; })}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}><Reader title={selected ? titleOf(selected) : "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} selected={Boolean(selected)} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} truncated={body.data?.truncated ?? false} onBack={() => onNavigate(notebookHref("source"))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} /></>;
}

function KnowledgeDataSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery(knowledgeQueries.page());
  if (page.isPending) return <State />;
  if (page.isError) return <State error={page.error} retry={() => void page.refetch()} />;
  return surfaceId === "knowledge.notebook"
    ? <NotebookSourceSurface page={page.data} route={route} onNavigate={onNavigate} />
    : <MemorySurface page={page.data} route={route} onNavigate={onNavigate} />;
}

export function M6KnowledgeSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  if (surfaceId === "knowledge.notebook" && route.params.notebook !== "source") {
    return <><NotebookTabs active="agent" onNavigate={onNavigate} /><ChatSurface route={route} onNavigate={onNavigate} variant="notebook" /></>;
  }
  return <KnowledgeDataSurface surfaceId={surfaceId} route={route} onNavigate={onNavigate} />;
}
