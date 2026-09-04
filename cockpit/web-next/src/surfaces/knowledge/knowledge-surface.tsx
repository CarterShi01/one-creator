import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { IndexEntry } from "@oc/contract/authority-read";
import type { KnowledgePage } from "@oc/contract/experience";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { knowledgeQueries } from "@/query";
import "./knowledge-surface.css";

function href(kind: "memory" | "notebook", selected?: string): string {
  const params = kind === "memory"
    ? new URLSearchParams({ v: "map", kind: "memory" })
    : new URLSearchParams({ v: "memory", knowledge: "notebook" });
  if (selected) params.set(kind === "memory" ? "doc" : "note", selected);
  return `/?${params.toString()}`;
}
function entryRef(entry: IndexEntry): string { return typeof entry.ref === "string" ? entry.ref : ""; }
function entryName(entry: IndexEntry): string { return String(entry.name ?? entry.slug ?? entry.ref ?? "未命名材料"); }
function sourceState(page: KnowledgePage): "normal" | "partial" { return Object.values(page.sources).some((source) => !source.ok) ? "partial" : "normal"; }

function State({ error, retry }: { readonly error?: unknown; readonly retry?: () => void }) {
  return <section className="oc-m6-knowledge-state" role={error ? "alert" : "status"}><span>{error ? "SOURCE FAILURE" : "INDEXING"}</span>
    <h1>{error ? "知识索引没有到达" : "正在装订知识索引"}</h1><p>{error instanceof Error ? error.message : "正文不会随索引一起传输。"}</p>
    {retry ? <button type="button" onClick={retry}>重新读取</button> : null}</section>;
}

function Reader({ title, provenance, pending, error, content, onBack }: {
  readonly title: string; readonly provenance: string; readonly pending: boolean; readonly error: unknown;
  readonly content: string | undefined; readonly onBack: () => void;
}) {
  return <article className="oc-m6-bound-reader"><header><button type="button" onClick={onBack}>← 返回索引</button><span>ORIGINAL MATERIAL</span><h2>{title}</h2><code>{provenance}</code></header>
    <div>{pending ? <p>正在按需读取正文…</p> : error ? <p role="alert">{error instanceof Error ? error.message : "正文读取失败"}</p>
      : content ? <pre>{content}</pre> : <p>选择一份材料查看原文；空正文会明确显示为空。</p>}</div></article>;
}

function MemorySurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const rows = page.memory ? [...page.memory.global, ...page.memory.projects].filter((entry) => entryRef(entry)) : [];
  const visible = rows.filter((entry) => `${entryName(entry)} ${entryRef(entry)}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = route.params.doc ?? "";
  const selectedEntry = rows.find((entry) => entryRef(entry) === selected);
  const body = useQuery({ ...knowledgeQueries.memory(selected), enabled: Boolean(selectedEntry) });
  return <F3IndexReader label="空间记忆" state={page.memory === null ? "unavailable" : sourceState(page)} onRetry={() => window.location.reload()} route={{ canonicalHref: href("memory"), detailParam: "doc", selectionActive: Boolean(selected), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Space · Memory" title="长期记忆" meta={<span>{page.memory === null ? "索引不可达" : `${rows.length} 份已授权材料`} · 正文按需读取</span>} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找长期记忆</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${rows.length} 份材料`} /></label>
    {!visible.length ? <p>当前范围没有匹配的记忆。</p> : visible.map((entry) => <button key={entryRef(entry)} type="button" aria-current={selected === entryRef(entry) || undefined} onClick={() => onNavigate(href("memory", entryRef(entry)))}><span>{entryName(entry)}</span><small>{entryRef(entry)}</small><em>{typeof entry.bytes === "number" ? `${entry.bytes} B` : "SIZE —"}</em></button>)}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}><Reader title={selectedEntry ? entryName(selectedEntry) : selected || "记忆正文"} provenance={selected || "尚未选择 Authority ref"} pending={Boolean(selectedEntry) && body.isPending} error={selected && !selectedEntry ? new Error("这份记忆不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} onBack={() => onNavigate(href("memory"))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Memory authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

function NotebookSurface({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const paths = (page.notebook ?? []).map((entry) => String(entry.name ?? "")).filter(Boolean);
  const selected = route.params.note ?? "";
  const exists = paths.includes(selected);
  const body = useQuery({ ...knowledgeQueries.note(selected), enabled: exists });
  const groups = useMemo(() => {
    const filtered = paths.filter((path) => path.toLowerCase().includes(query.trim().toLowerCase()));
    const grouped = new Map<string, string[]>();
    for (const path of filtered) { const dir = path.includes("/") ? path.split("/")[0]! : "根目录"; grouped.set(dir, [...(grouped.get(dir) ?? []), path]); }
    return [...grouped.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [paths, query]);
  return <F3IndexReader label="人的笔记" state={page.notebook === null ? "unavailable" : sourceState(page)} onRetry={() => window.location.reload()} route={{ canonicalHref: href("notebook"), detailParam: "note", selectionActive: Boolean(selected), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Knowledge · Notebook" title="人的笔记" meta={<span>{page.notebook === null ? "索引不可达" : `${paths.length} 份已授权材料`} · 正文按需读取</span>} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
    {!groups.length ? <p>当前范围没有匹配的笔记。</p> : groups.map(([dir, items]) => <div className="oc-m6-note-group" key={dir}><header><strong>{dir}</strong><span>{items.length}</span></header>{items.map((path) => <button type="button" key={path} aria-current={selected === path || undefined} onClick={() => onNavigate(href("notebook", path))}><span>{path.slice(dir === "根目录" ? 0 : dir.length + 1)}</span><small>{path}</small><em>RAW</em></button>)}</div>)}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}><Reader title={selected || "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} onBack={() => onNavigate(href("notebook"))} /></div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

export function M6KnowledgeSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery(knowledgeQueries.page());
  if (page.isPending) return <State />;
  if (page.isError) return <State error={page.error} retry={() => void page.refetch()} />;
  return surfaceId === "knowledge.notebook"
    ? <NotebookSurface page={page.data} route={route} onNavigate={onNavigate} />
    : <MemorySurface page={page.data} route={route} onNavigate={onNavigate} />;
}
