import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { IndexEntry } from "@oc/contract/authority-read";
import type { KnowledgePage } from "@oc/contract/experience";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { knowledgeQueries } from "@/query";
import "./knowledge-surface.css";

function href(kind: "memory" | "notebook", selected?: string): string {
  const params = new URLSearchParams({ v: "memory" });
  if (kind === "notebook") params.set("knowledge", "notebook");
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

function KnowledgeTabs({ current, onNavigate }: { readonly current: "memory" | "notebook"; readonly onNavigate: (href: string) => void }) {
  return <nav className="oc-m6-knowledge-tabs" aria-label="知识来源"><a href={href("memory")} aria-current={current === "memory" ? "page" : undefined} onClick={(event) => { event.preventDefault(); onNavigate(href("memory")); }}>记忆</a>
    <a href={href("notebook")} aria-current={current === "notebook" ? "page" : undefined} onClick={(event) => { event.preventDefault(); onNavigate(href("notebook")); }}>笔记</a></nav>;
}

function MemoryWorkspace({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const [query, setQuery] = useState("");
  const rows = page.memory ? [...page.memory.global, ...page.memory.projects].filter((entry) => entryRef(entry)) : [];
  const visible = rows.filter((entry) => `${entryName(entry)} ${entryRef(entry)}`.toLowerCase().includes(query.trim().toLowerCase()));
  const selected = route.params.doc ?? "";
  const selectedEntry = rows.find((entry) => entryRef(entry) === selected);
  const body = useQuery({ ...knowledgeQueries.memory(selected), enabled: Boolean(selectedEntry) });
  if (page.memory === null) return <p className="oc-m6-knowledge-unavailable">记忆源暂不可达；这不代表没有长期记忆。</p>;
  return <div className="oc-m6-knowledge-workspace" data-selected={Boolean(selected)}><section className="oc-m6-bound-index"><label><span>查找长期记忆</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${rows.length} 份材料`} /></label>
    {!visible.length ? <p>当前范围没有匹配的记忆。</p> : visible.map((entry) => <button key={entryRef(entry)} type="button" aria-current={selected === entryRef(entry) || undefined} onClick={() => onNavigate(href("memory", entryRef(entry)))}><span>{entryName(entry)}</span><small>{entryRef(entry)}</small><em>{typeof entry.bytes === "number" ? `${entry.bytes} B` : "SIZE —"}</em></button>)}</section>
    <Reader title={selectedEntry ? entryName(selectedEntry) : selected || "记忆正文"} provenance={selected || "尚未选择 Authority ref"} pending={Boolean(selectedEntry) && body.isPending} error={selected && !selectedEntry ? new Error("这份记忆不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} onBack={() => onNavigate(href("memory"))} /></div>;
}

function NotebookWorkspace({ page, route, onNavigate }: { readonly page: KnowledgePage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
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
  if (page.notebook === null) return <p className="oc-m6-knowledge-unavailable">笔记索引暂不可达；这不代表 Vault 为空。</p>;
  return <div className="oc-m6-knowledge-workspace" data-selected={Boolean(selected)}><section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
    {!groups.length ? <p>当前范围没有匹配的笔记。</p> : groups.map(([dir, items]) => <div className="oc-m6-note-group" key={dir}><header><strong>{dir}</strong><span>{items.length}</span></header>{items.map((path) => <button type="button" key={path} aria-current={selected === path || undefined} onClick={() => onNavigate(href("notebook", path))}><span>{path.slice(dir === "根目录" ? 0 : dir.length + 1)}</span><small>{path}</small><em>RAW</em></button>)}</div>)}</section>
    <Reader title={selected || "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error}
      content={body.data?.content} onBack={() => onNavigate(href("notebook"))} /></div>;
}

export function M6KnowledgeSurface({ surfaceId, route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery(knowledgeQueries.page());
  if (page.isPending) return <State />;
  if (page.isError) return <State error={page.error} retry={() => void page.refetch()} />;
  const kind = surfaceId === "knowledge.notebook" ? "notebook" : "memory";
  const count = kind === "memory" ? (page.data.memory ? page.data.memory.global.length + page.data.memory.projects.length : null) : page.data.notebook?.length ?? null;
  return <F3IndexReader label={kind === "memory" ? "知识记忆" : "人的笔记"} state={sourceState(page.data)} route={{ canonicalHref: href(kind), detailParam: kind === "memory" ? "doc" : "note", restorationKey: "knowledge-title" }}
    identity={<><IdentityJudgementBand eyebrow="Knowledge · Retrieval" title={kind === "memory" ? "长期记忆" : "人的笔记"} meta={<span>{count == null ? "索引不可达" : `${count} 份已授权材料`} · 正文按需读取</span>}
      judgement={<><strong>{kind === "memory" ? "先找已形成的结论" : "回到当时记录的原文"}</strong><p>索引用于定位，原文与出处用于判断。</p></>} /><KnowledgeTabs current={kind} onNavigate={onNavigate} /></>}
    primary={<div id="knowledge-title" tabIndex={-1}>{kind === "memory" ? <MemoryWorkspace page={page.data} route={route} onNavigate={onNavigate} /> : <NotebookWorkspace page={page.data} route={route} onNavigate={onNavigate} />}</div>}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "Index", value: kind === "memory" ? "Memory authority" : "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}
