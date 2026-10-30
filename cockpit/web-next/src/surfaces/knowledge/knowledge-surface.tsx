import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { NotebookPage } from "@oc/contract/experience";
import { F3IndexReader } from "@/floorplans";
import { AccessibleTree, EvidenceFooter, IdentityBand, type AccessibleTreeRow } from "@/ui";
import { notebookApi, notebookQueries, queryKeys } from "@/query";
import { ChatSurface } from "../assistant/chat-surface";
import "./knowledge-surface.css";

function notebookHref(view: "agent" | "source", selected?: string): string {
  const params = new URLSearchParams({ v: "notebook", notebook: view });
  if (selected) params.set(view === "agent" ? "notebook_session" : "note", selected);
  return `/cockpit?${params.toString()}`;
}

function notebookAssistantHref(selected?: string): string {
  const params = new URLSearchParams({ v: "notebook", notebook: "agent" });
  if (selected) params.set("assistant_target", `notebook://${selected}`);
  return `/cockpit?${params.toString()}`;
}

function titleOf(path: string): string { return path.split("/").at(-1) || path; }

interface NotebookTreeNode { readonly id: string; readonly path: string; readonly name: string; readonly kind: "directory" | "note"; readonly parent: string; readonly children: readonly string[]; }
function notebookTreeRows(paths: readonly string[], query: string, expanded: ReadonlySet<string>, selected: string): { rows: AccessibleTreeRow[]; byId: ReadonlyMap<string, NotebookTreeNode> } {
  const draft = new Map<string, { id: string; path: string; name: string; kind: "directory" | "note"; parent: string; children: Set<string> }>();
  const ensure = (path: string, kind: "directory" | "note", parent: string) => {
    const id = `${kind}:${path}`;
    if (!draft.has(id)) draft.set(id, { id, path, name: titleOf(path), kind, parent, children: new Set() });
    if (parent) draft.get(parent)?.children.add(id);
    return id;
  };
  for (const path of paths) {
    const parts = path.split("/").filter(Boolean);
    let parent = "";
    for (let index = 0; index < parts.length - 1; index += 1) {
      const directory = parts.slice(0, index + 1).join("/");
      parent = ensure(directory, "directory", parent);
    }
    ensure(path, "note", parent);
  }
  const nodes = new Map<string, NotebookTreeNode>([...draft].map(([id, node]) => [id, { ...node, children: [...node.children] }]));
  const needle = query.trim().toLocaleLowerCase();
  const visible = new Set<string>();
  const addAncestors = (node: NotebookTreeNode | undefined) => {
    while (node) { visible.add(node.id); node = node.parent ? nodes.get(node.parent) : undefined; }
  };
  for (const node of nodes.values()) if (!needle || node.kind === "note" && node.path.toLocaleLowerCase().includes(needle)) addAncestors(node);
  const roots = [...nodes.values()].filter((node) => !node.parent);
  const rows: AccessibleTreeRow[] = [];
  const append = (node: NotebookTreeNode, depth: number) => {
    if (!visible.has(node.id)) return;
    const open = Boolean(needle) || expanded.has(node.id);
    rows.push({ id: node.id, depth, label: node.name, secondary: node.path, expandable: node.kind === "directory", ...(node.kind === "directory" ? { expanded: open } : {}), selected: node.kind === "note" && node.path === selected, icon: node.kind === "directory" ? "◇" : "▤", metadata: node.kind === "directory" ? `${node.children.length}` : "MD" });
    if (node.kind === "directory" && open) for (const child of node.children.map((id) => nodes.get(id)!).sort((a, b) => a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === "directory" ? -1 : 1)) append(child, depth + 1);
  };
  for (const node of roots.sort((a, b) => a.kind === b.kind ? a.name.localeCompare(b.name) : a.kind === "directory" ? -1 : 1)) append(node, 0);
  return { rows, byId: nodes };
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
  const tree = useMemo(() => notebookTreeRows(paths, query, openDirectories, selected), [openDirectories, paths, query, selected]);
  useEffect(() => {
    if (!selected || !exists) return;
    const parts = selected.split("/");
    setOpenDirectories((current) => {
      const next = new Set(current);
      for (let index = 0; index < parts.length - 1; index += 1) next.add(`directory:${parts.slice(0, index + 1).join("/")}`);
      return next.size === current.size ? current : next;
    });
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
  const setDirectory = (id: string, expanded: boolean) => setOpenDirectories((current) => {
    const next = new Set(current); if (expanded) next.add(id); else next.delete(id); return next;
  });
  return <F3IndexReader label="人的笔记" state={page.notebook === null || page.sources.notebook?.ok === false ? "partial" : "normal"} onRetry={() => window.location.reload()} route={{ canonicalHref: notebookHref("source"), detailParam: "note", selectionActive: Boolean(selected || capturing), restorationKey: "knowledge-title" }}
    identity={<IdentityBand eyebrow="Space · Notebook · Obsidian" title="笔记" meta={<span>{page.notebook === null ? "索引不可达" : `${paths.length} 份已授权材料`} · 正文按需读取</span>} actions={<><button type="button" onClick={() => onNavigate(notebookAssistantHref(selected))}>用 Notebook Hermes</button><button type="button" onClick={() => { captureMutation.reset(); setCapturing(true); }}>＋ 快速记下</button></>} />}
    secondary={<section className="oc-m6-bound-index"><label><span>查找人的笔记</span><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder={`搜索 ${paths.length} 篇笔记`} /></label>
      {!tree.rows.length ? <p>{paths.length ? "当前范围没有匹配的笔记。" : "当前 Vault 还没有 Markdown 笔记。"}</p> : <AccessibleTree rows={tree.rows} label="Notebook Markdown 目录" onToggle={setDirectory} onSelect={(id) => { const node = tree.byId.get(id); if (node?.kind === "directory") setDirectory(id, !openDirectories.has(id)); else if (node) onNavigate(notebookHref("source", node.path)); }} />}</section>}
    primary={<div id="knowledge-title" tabIndex={-1}>{capturing ? <form className="oc-m6-note-capture" onSubmit={(event: FormEvent) => { event.preventDefault(); if (capture.body.trim()) captureMutation.mutate(); }}><header><button type="button" onClick={() => setCapturing(false)}>← 返回索引</button><span>CAPTURE TO NOTEBOOK</span><h2>快速记下</h2><p>这里保留 Obsidian 笔记的主动阅读、思考、收集与管理流程。</p></header><label>记录类型<select value={capture.kind} onChange={(event) => setCapture({ ...capture, kind: event.target.value as typeof capture.kind })}><option value="fleeting">随手想法</option><option value="deposit">带出处的结论</option><option value="idea">暂不推进的想法</option></select></label><label>标题<input maxLength={200} value={capture.title} onChange={(event) => setCapture({ ...capture, title: event.target.value })} /></label><label>正文<textarea required maxLength={20000} rows={10} value={capture.body} onChange={(event) => setCapture({ ...capture, body: event.target.value })} /></label>{capture.kind === "deposit" ? <label>出处<input required maxLength={256} value={capture.source} onChange={(event) => setCapture({ ...capture, source: event.target.value })} /></label> : null}<div><button type="submit" disabled={captureMutation.isPending || !capture.body.trim()}>{captureMutation.isPending ? "正在写入…" : "写入 Notebook"}</button><button type="button" onClick={() => setCapturing(false)}>取消</button></div>{captureMutation.isError ? <p role="alert">{captureMutation.error instanceof Error ? captureMutation.error.message : "写入失败"}</p> : null}</form> : <Reader title={selected ? titleOf(selected) : "笔记原文"} provenance={selected ? `notebook://${selected}` : "尚未选择路径"} selected={Boolean(selected)} pending={exists && body.isPending} error={selected && !exists ? new Error("这篇笔记不存在，或当前身份不可见。") : body.error} content={body.data?.content} truncated={body.data?.truncated ?? false} onBack={() => onNavigate(notebookHref("source"))} />}</div>}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "Index", value: "Notebook authority" }, { label: "Body", value: "single on-demand read" }]} />} />;
}

export function NotebookSurface({ route, onNavigate }: { readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const page = useQuery({ ...notebookQueries.page(), enabled: route.params.notebook !== "agent" });
  if (route.params.notebook === "agent") return <ChatSurface route={route} onNavigate={onNavigate} variant="notebook" />;
  if (page.isPending || page.isError) return <F3IndexReader label="人的笔记" state={page.isError ? "error" : "loading"} route={{ canonicalHref: notebookHref("source"), restorationKey: "knowledge-title" }} identity={<IdentityBand eyebrow="Space · Notebook · Obsidian" title="笔记" meta={<span>{page.isError ? "笔记索引暂不可达" : "正在读取笔记索引"}</span>} />} {...(page.isError ? { onRetry: () => void page.refetch() } : {})} />;
  return <NotebookSourceSurface page={page.data} route={route} onNavigate={onNavigate} />;
}
