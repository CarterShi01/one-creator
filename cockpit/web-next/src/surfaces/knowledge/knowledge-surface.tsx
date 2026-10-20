import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { NotebookPage } from "@oc/contract/experience";
import { F3IndexReader } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { notebookApi, notebookQueries, queryKeys } from "@/query";
import { ChatSurface } from "../assistant/chat-surface";
import "./knowledge-surface.css";

function notebookHref(view: "agent" | "source", selected?: string): string {
  const params = new URLSearchParams({ v: "notebook", notebook: view });
  if (selected) params.set(view === "agent" ? "notebook_session" : "note", selected);
  return `/?${params.toString()}`;
}

function NotebookTabs({ active, onNavigate }: { readonly active: "agent" | "source"; readonly onNavigate: (href: string) => void }) {
  return <PageTabs label="笔记三级导航" current={active} onNavigate={onNavigate} items={[
    { id: "source", label: "笔记速览", href: notebookHref("source") },
    { id: "agent", label: "笔记管理", href: notebookHref("agent") },
  ]} />;
}

function directoryOf(path: string): string { return path.includes("/") ? path.split("/")[0]! : "根目录"; }
function titleOf(path: string): string { return path.split("/").at(-1) || path; }

function Reader({ title, provenance, selected, pending, error, content, truncated, onBack }: {
  readonly title: string; readonly provenance: string; readonly pending: boolean; readonly error: unknown;
  readonly selected: boolean; readonly content: string | undefined; readonly truncated?: boolean; readonly onBack: () => void;
}) {
  return <article className="oc-m6-bound-reader"><header><button type="button" onClick={onBack}>← 返回索引</button><span>ORIGINAL MATERIAL</span><h2>{title}</h2><code>{provenance}</code></header>
    <div>{pending ? <p>正在按需读取正文…</p> : error ? <p role="alert">{error instanceof Error ? error.message : "正文读取失败"}</p>
      : content !== undefined ? <>{truncated ? <p className="oc-m6-reader-truncated" role="status">正文超过单次读取上限，当前显示前 20 KB 原文。</p> : null}{content.length ? <pre>{content}</pre> : <p>这份材料的正文为空。</p>}</>
      : <p>{selected ? "正文没有返回；请重新读取。" : "选择一份材料查看原文。"}</p>}</div></article>;
}

function NotebookSourceSurface({ page, route, onNavigate }: { readonly page: NotebookPage; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const [query, setQuery] = useState("");
  const [openDirectories, setOpenDirectories] = useState<Set<string>>(new Set());
  const [capturing, setCapturing] = useState(false);
  const [capture, setCapture] = useState({ kind: "fleeting" as "fleeting" | "deposit" | "idea", title: "", body: "", source: "" });
  const paths = (page.notebook ?? []).map((entry) => entry.name);
  const selected = route.params.note ?? "";
  const exists = paths.includes(selected);
  const body = useQuery({ ...notebookQueries.note(selected), enabled: exists });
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
  const captureMutation = useMutation({
    mutationFn: () => notebookApi.capture({
      note_kind: capture.kind, body: capture.body.trim(),
      ...(capture.title.trim() ? { title: capture.title.trim() } : {}),
      ...(capture.source.trim() ? { source_ref: capture.source.trim() } : {}),
      context: { view: "notebook", ...(selected ? { selection: selected } : {}) },
    }),
    onSuccess: async (result) => {
      await client.invalidateQueries({ queryKey: queryKeys.notebook.page() });
      setCapture({ kind: "fleeting", title: "", body: "", source: "" });
      setCapturing(false); onNavigate(notebookHref("source", result.relpath));
    },
  });
  const toggleDirectory = (directory: string) => setOpenDirectories((current) => {
    const next = new Set(current); if (next.has(directory)) next.delete(directory); else next.add(directory); return next;
  });
  return <F3IndexReader label="人的笔记" state={page.notebook === null || page.sources.notebook?.ok === false ? "partial" : "normal"} onRetry={() => window.location.reload()} route={{ canonicalHref: notebookHref("source"), detailParam: "note", selectionActive: Boolean(selected || capturing), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Notebook · Obsidian" title="人的笔记" meta={<span>{page.notebook === null ? "索引不可达" : `${paths.length} 份已授权材料`} · 正文按需读取</span>} actions={<button type="button" onClick={() => { captureMutation.reset(); setCapturing(true); }}>＋ 快速记下</button>} />}
    tertiaryNavigation={<NotebookTabs active="source" onNavigate={onNavigate} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
      {!groups.length ? <p>{paths.length ? "当前范围没有匹配的笔记。" : "当前 Vault 还没有 Markdown 笔记。"}</p> : groups.map(([dir, items]) => { const expanded = Boolean(query.trim()) || openDirectories.has(dir); return <div className="oc-m6-note-group" key={dir}><button className="oc-m6-note-folder" type="button" aria-expanded={expanded} onClick={() => toggleDirectory(dir)}><span aria-hidden>{expanded ? "⌄" : "›"}</span><strong>{dir}</strong><em>{items.length}</em></button>{expanded ? <div className="oc-m6-note-entries">{items.map((path) => <button className="oc-m6-note-entry" type="button" key={path} aria-current={selected === path || undefined} onClick={() => onNavigate(notebookHref("source", path))}><span>{path.slice(dir === "根目录" ? 0 : dir.length + 1)}</span><small>{path}</small><em>RAW</em></button>)}</div> : null}</div>; })}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}>{capturing ? <form className="oc-m6-note-capture" onSubmit={(event: FormEvent) => { event.preventDefault(); if (capture.body.trim()) captureMutation.mutate(); }}><header><button type="button" onClick={() => setCapturing(false)}>← 返回索引</button><span>CAPTURE TO NOTEBOOK</span><h2>快速记下</h2><p>这里保留 Obsidian 笔记的主动阅读、思考、收集与管理流程。</p></header><label>记录类型<select value={capture.kind} onChange={(event) => setCapture({ ...capture, kind: event.target.value as typeof capture.kind })}><option value="fleeting">随手想法</option><option value="deposit">带出处的结论</option><option value="idea">暂不推进的想法</option></select></label><label>标题<input maxLength={200} value={capture.title} onChange={(event) => setCapture({ ...capture, title: event.target.value })} /></label><label>正文<textarea required maxLength={20000} rows={10} value={capture.body} onChange={(event) => setCapture({ ...capture, body: event.target.value })} /></label>{capture.kind === "deposit" ? <label>出处<input required maxLength={256} value={capture.source} onChange={(event) => setCapture({ ...capture, source: event.target.value })} /></label> : null}<div><button type="submit" disabled={captureMutation.isPending || !capture.body.trim()}>{captureMutation.isPending ? "正在写入…" : "写入 Notebook"}</button><button type="button" onClick={() => setCapturing(false)}>取消</button></div>{captureMutation.isError ? <p role="alert">{captureMutation.error instanceof Error ? captureMutation.error.message : "写入失败"}</p> : null}</form> : <Reader title={selected ? titleOf(selected) : "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} selected={Boolean(selected)} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error} content={body.data?.content} truncated={body.data?.truncated ?? false} onBack={() => onNavigate(notebookHref("source"))} />}</div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

export function NotebookSurface({ route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery({ ...notebookQueries.page(), enabled: route.params.notebook !== "agent" });
  if (route.params.notebook === "agent") return <ChatSurface route={route} onNavigate={onNavigate} variant="notebook" tertiaryNavigation={<NotebookTabs active="agent" onNavigate={onNavigate} />} />;
  if (page.isPending || page.isError) return <F3IndexReader label="人的笔记" state={page.isError ? "error" : "loading"} route={{ canonicalHref: notebookHref("source"), restorationKey: "knowledge-title" }} identity={<IdentityBand eyebrow="Notebook · Obsidian" title="人的笔记" meta={<span>{page.isError ? "笔记索引暂不可达" : "正在读取笔记索引"}</span>} />} tertiaryNavigation={<NotebookTabs active="source" onNavigate={onNavigate} />} {...(page.isError ? { onRetry: () => void page.refetch() } : {})} />;
  return <NotebookSourceSurface page={page.data} route={route} onNavigate={onNavigate} />;
}
