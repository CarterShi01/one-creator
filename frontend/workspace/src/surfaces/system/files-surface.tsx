import { useEffect, useMemo, useState } from "react";
import { useInfiniteQuery, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { F4HierarchyBrowser } from "@/floorplans";
import { getPlatformBridge } from "@/platform/runtime";
import {
  bytesToBase64, instantLabel, localSpacePath, queryKeys, sizeLabel, spaceApi, spaceArea,
  spaceFileEditable, spaceFilesApi, spaceFilesQueries, spaceParent, spaceProject,
  type SpaceEntry, type SpaceFile, type SpaceHistoryEntry, type SpaceImportPreview, type SpaceImportReceipt,
} from "@/query";
import { AccessibleTree, EvidenceFooter, HistoryTimeline, IdentityBand, LineDiffView, MarkdownView, isMarkdownPath, type AccessibleTreeRow } from "@/ui";
import "./files-surface.css";
import { Dialog } from "@/ui/primitives";
import { FileDropReview } from "@/ui/patterns/FileDropReview";

// Team versions have no page of their own since 治理 was removed (2026-11); link to the Team.
const TEAM_HREF = "/cockpit?v=team";
const MAX_IMPORT_BYTES = 64 * 1024 * 1024;

export function filesHref(path = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "onboarding", system: "files", ...(path ? { path } : {}) }).toString()}`;
}

function textError(error: unknown): string { return error instanceof Error ? error.message : "请求没有完成"; }

function ancestors(path: string): string[] {
  const parts = path.split("/").filter(Boolean);
  return ["", ...parts.slice(0, -1).map((_, index) => parts.slice(0, index + 1).join("/"))];
}

function readOnlyHint(path: string): string | null {
  const area = spaceArea(path);
  if (area === "team") return "团队内容通过导入修改";
  if (area === "work") return "工作记录只读";
  if (area === "agents") return "Agent 的自述由它自己写，这里只读";
  return null;
}

const opLabels: Readonly<Record<string, string>> = {
  write: "写入", create: "新建", mkdir: "新建目录", move: "移动", delete: "删除", trash: "回收", restore: "恢复",
  external: "外部修改", commit: "提交", revert: "回滚", import: "导入",
};

function typeLabel(entry: SpaceEntry): string {
  if (entry.kind === "dir") return "文件夹";
  const extension = /\.([A-Za-z0-9]{1,8})$/.exec(entry.name)?.[1];
  return extension ? `${extension.toUpperCase()} 文件` : "文件";
}

function exportName(): string {
  const day = new Date().toISOString().slice(0, 10).replaceAll("-", "");
  return `oc-space-${day}.zip`;
}

function saveBytes(name: string, bytes: Uint8Array): Promise<boolean> {
  const bridge = getPlatformBridge();
  if (bridge.capabilities.fileSave) return bridge.saveFile({ suggestedName: name, type: "application/zip", bytes });
  const href = URL.createObjectURL(new Blob([bytes as BlobPart], { type: "application/zip" }));
  const anchor = document.createElement("a");
  anchor.href = href;
  anchor.download = name;
  anchor.click();
  URL.revokeObjectURL(href);
  return Promise.resolve(true);
}

function Breadcrumb({ path, localPath, onNavigate }: { readonly path: string; readonly localPath: string | null; readonly onNavigate: (href: string) => void }) {
  const [copied, setCopied] = useState<"" | "done" | "failed">("");
  useEffect(() => setCopied(""), [path]);
  const parts = path.split("/").filter(Boolean);
  const copyValue = path || "/";
  return <nav className="oc-files-breadcrumb" aria-label="当前路径">
    <ol>
      <li><a href={filesHref()} aria-current={!path ? "page" : undefined} onClick={(event) => { event.preventDefault(); onNavigate(filesHref()); }}>空间</a></li>
      {parts.map((part, index) => {
        const target = parts.slice(0, index + 1).join("/");
        return <li key={target}><a href={filesHref(target)} aria-current={target === path ? "page" : undefined} onClick={(event) => { event.preventDefault(); onNavigate(filesHref(target)); }}>{part}</a></li>;
      })}
    </ol>
    <code title={localPath ? localSpacePath(localPath, path) : undefined}>{copyValue}</code>
    <button type="button" onClick={() => { void getPlatformBridge().copyText(copyValue).then(() => setCopied("done"), () => setCopied("failed")); }}>
      {copied === "done" ? "已复制" : copied === "failed" ? "复制失败" : "复制路径"}
    </button>
  </nav>;
}

function FolderListing({ entries, onNavigate }: { readonly entries: readonly SpaceEntry[]; readonly onNavigate: (href: string) => void }) {
  if (!entries.length) return <p className="oc-files-empty" role="status">这个文件夹是空的。</p>;
  return <div className="oc-files-table-wrap"><table className="oc-files-table">
    <thead><tr><th scope="col">名称</th><th scope="col">类型</th><th scope="col">修改时间</th><th scope="col">大小</th></tr></thead>
    <tbody>{entries.map((entry) => <tr key={entry.path} data-kind={entry.kind}>
      <th scope="row"><a href={filesHref(entry.path)} onClick={(event) => { event.preventDefault(); onNavigate(filesHref(entry.path)); }}>
        <span aria-hidden>{entry.kind === "dir" ? "▤" : "▫"}</span>{entry.name}{entry.kind === "dir" ? "/" : ""}</a>
        {!entry.editable && entry.area !== "projects" ? <small className="oc-files-lock" aria-label="只读">只读</small> : null}</th>
      <td>{typeLabel(entry)}</td>
      <td>{entry.modified_at ? instantLabel(entry.modified_at) : "—"}</td>
      <td>{entry.kind === "dir" ? "—" : sizeLabel(entry.size)}</td>
    </tr>)}</tbody>
  </table></div>;
}

function FileContent({ file, onSaved }: { readonly file: SpaceFile; readonly onSaved: () => Promise<void> }) {
  const project = spaceProject(file.path);
  const editable = spaceFileEditable(file.path, file.editable) && typeof file.text === "string" && !file.truncated;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(file.text ?? "");
  useEffect(() => { setEditing(false); setDraft(file.text ?? ""); }, [file.path, file.etag, file.text]);
  // The space file etag is the same bare SHA-256 the project-resources write checks; the
  // write takes the space path itself.
  const save = useMutation({
    mutationFn: () => spaceApi.writeResource(project!, file.path, draft, file.etag || undefined),
    onSuccess: async () => { setEditing(false); await onSaved(); },
  });
  const markdown = isMarkdownPath(file.path, file.media_type);
  const hint = readOnlyHint(file.path);
  return <article className="oc-files-document">
    <header>
      <div><span>{file.media_type} · {sizeLabel(file.size)}</span><h2>{file.path.split("/").at(-1)}</h2></div>
      {hint ? <p className="oc-files-lock" data-locked="true"><span aria-hidden>⊘</span>只读 · {hint}</p> : null}
      {editable && !editing ? <button type="button" onClick={() => setEditing(true)}>编辑</button> : null}
    </header>
    {file.truncated ? <p className="oc-files-hint">内容已按读取预算截断，不能在这里编辑。</p> : null}
    {!editable && !hint && !file.truncated && spaceArea(file.path) === "projects" ? <p className="oc-files-hint">这个文件不在项目资料（notes/、resources/）中，在这里只读。</p> : null}
    {editing ? <form className="oc-files-editor" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <label><span>编辑 {file.path}</span><textarea rows={22} value={draft} onChange={(event) => setDraft(event.target.value)} /></label>
      {save.isError ? <p role="alert">{textError(save.error)}</p> : null}
      <div><button type="submit" disabled={save.isPending || draft === file.text}>{save.isPending ? "正在保存…" : "保存"}</button>
        <button type="button" onClick={() => { setEditing(false); setDraft(file.text ?? ""); }}>取消</button></div>
    </form>
      : typeof file.text !== "string" ? <p className="oc-files-empty">二进制文件（{sizeLabel(file.size)}），不在这里预览。</p>
      : markdown ? <MarkdownView source={file.text} label={file.path} />
      : <pre className="oc-files-text">{file.text}</pre>}
  </article>;
}

function VersionBody({ id, current, mode }: { readonly id: string; readonly current: SpaceFile | undefined; readonly mode: "view" | "diff" }) {
  const version = useQuery(spaceFilesQueries.version(id));
  if (version.isPending) return <p aria-busy="true">正在读取这个版本…</p>;
  if ((version.isError && version.data === undefined)) return <p role="alert">{textError(version.error)}</p>;
  if (typeof version.data.text !== "string") return <p className="oc-files-empty">二进制版本（{sizeLabel(version.data.size)}），不在这里预览。</p>;
  if (mode === "diff") {
    if (typeof current?.text !== "string") return <p className="oc-files-empty">当前文件不可比较（不存在或是二进制）。</p>;
    return <LineDiffView before={version.data.text} after={current.text} label="此版本与当前内容的差异" />;
  }
  return <pre className="oc-files-text" aria-label="版本内容">{version.data.text}</pre>;
}

function HistoryPanel({ path, isFile, current, onNavigate, onRestored }: {
  readonly path: string; readonly isFile: boolean; readonly current: SpaceFile | undefined;
  readonly onNavigate: (href: string) => void; readonly onRestored: () => Promise<void>;
}) {
  const history = useInfiniteQuery(spaceFilesQueries.history(path));
  const [open, setOpen] = useState<{ readonly id: string; readonly mode: "view" | "diff" } | null>(null);
  const [confirm, setConfirm] = useState<SpaceHistoryEntry | null>(null);
  useEffect(() => { setOpen(null); setConfirm(null); }, [path]);
  const restore = useMutation({
    mutationFn: (id: string) => spaceFilesApi.restore(id),
    onSuccess: async () => { setConfirm(null); setOpen(null); await onRestored(); },
  });
  const entries = history.data?.pages.flatMap((page) => page.entries) ?? [];
  const toggle = (id: string, mode: "view" | "diff") => setOpen(open?.id === id && open.mode === mode ? null : { id, mode });
  return <section className="oc-files-history" aria-labelledby="files-history-title">
    <header><h2 id="files-history-title">变更记录</h2><small>{path || "整个空间"}</small></header>
    {confirm ? <Dialog open className="oc-files-dialog" role="alertdialog" title="确认恢复" onOpenChange={(open) => { if (!open && !restore.isPending) setConfirm(null); }}>
      <strong>把 {confirm.path} 恢复到 {instantLabel(confirm.at)} 的版本？</strong>
      <p>恢复会作为一次新的写入记录下来，当前内容仍保留在变更记录里。</p>
      {restore.isError ? <p role="alert">{textError(restore.error)}</p> : null}
      <div><button type="button" disabled={restore.isPending} onClick={() => restore.mutate(confirm.id)}>{restore.isPending ? "正在恢复…" : "确认恢复"}</button>
        <button type="button" onClick={() => setConfirm(null)}>取消</button></div>
    </Dialog> : null}
    {history.isPending ? <p aria-busy="true">正在读取变更记录…</p>
      : (history.isError && history.data === undefined) ? <p role="alert">{textError(history.error)}<button type="button" onClick={() => void history.refetch()}>重新读取</button></p>
      : <HistoryTimeline label="变更记录" empty="这里还没有变更记录。" items={entries.map((entry) => {
        const viewable = entry.source === "files" && entry.after !== null && entry.op !== "delete" && entry.op !== "trash";
        const sameFile = isFile && entry.path === path;
        return {
          id: entry.id,
          label: `${opLabels[entry.op] ?? entry.op} · ${entry.source === "team" ? `团队${entry.revision != null ? ` r${entry.revision}` : ""}` : "文件"}`,
          title: entry.path || "空间",
          meta: `${instantLabel(entry.at)} · ${entry.actor}${entry.size != null ? ` · ${sizeLabel(entry.size)}` : ""}`,
          actions: entry.source === "team"
            ? <a href={TEAM_HREF} onClick={(event) => { event.preventDefault(); onNavigate(TEAM_HREF); }}>打开团队 →</a>
            : <>
              {viewable ? <button type="button" aria-expanded={open?.id === entry.id && open.mode === "view"} onClick={() => toggle(entry.id, "view")}>查看此版本</button> : null}
              {viewable && sameFile ? <button type="button" aria-expanded={open?.id === entry.id && open.mode === "diff"} onClick={() => toggle(entry.id, "diff")}>与当前比较</button> : null}
              {viewable && spaceArea(entry.path) === "projects" ? <button type="button" disabled={restore.isPending} onClick={() => setConfirm(entry)}>恢复到此版本</button> : null}
              {!sameFile && entry.path ? <a href={filesHref(entry.path)} onClick={(event) => { event.preventDefault(); onNavigate(filesHref(entry.path)); }}>打开</a> : null}
            </>,
          children: open?.id === entry.id ? <VersionBody id={entry.id} current={sameFile ? current : undefined} mode={open.mode} /> : null,
        };
      })} footer={history.hasNextPage ? <button type="button" disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()}>{history.isFetchingNextPage ? "正在加载…" : "加载更早的记录"}</button> : null} />}
  </section>;
}

function ImportDialog({ preview, receipt, busy, error, onConfirm, onClose }: {
  readonly preview: SpaceImportPreview; readonly receipt: SpaceImportReceipt | null; readonly busy: boolean;
  readonly error: unknown; readonly onConfirm: () => void; readonly onClose: () => void;
}) {
  const refused = [...preview.projects.refused.map((row) => ({ ...row, area: "项目" })), ...preview.team.refused.map((row) => ({ ...row, area: "团队" }))];
  return <Dialog open className="oc-files-dialog" title={receipt ? "导入完成" : "导入预览"} aria-labelledby="files-import-title"
    onOpenChange={(open) => { if (!open && !busy) onClose(); }}>
    <header><h2 id="files-import-title">{receipt ? "导入完成" : "导入预览"}</h2></header>
    {receipt ? <dl className="oc-files-counts">
      <div><dt>新建项目</dt><dd>{receipt.projects.created}</dd></div>
      <div><dt>写入文件</dt><dd>{receipt.projects.files_written}</dd></div>
      <div><dt>团队</dt><dd>{receipt.team.revision != null ? `已提交 r${receipt.team.revision}` : "没有变化"}</dd></div>
    </dl> : <>
      <dl className="oc-files-counts">
        <div><dt>新建项目</dt><dd>{preview.projects.create.length}</dd></div>
        <div><dt>更新文件</dt><dd>{preview.projects.update}</dd></div>
        <div><dt>未变化</dt><dd>{preview.projects.unchanged}</dd></div>
        <div><dt>团队变更</dt><dd>{preview.team.changes}</dd></div>
        <div><dt>工作记录（跳过）</dt><dd>{preview.work.skipped}</dd></div>
        {preview.agents.skipped ? <div><dt>Agent 自述（跳过）</dt><dd>{preview.agents.skipped}</dd></div> : null}
      </dl>
      {preview.projects.create.length ? <p>将新建：{preview.projects.create.join("、")}</p> : null}
      {refused.length ? <section className="oc-files-refused" aria-label="不会导入的内容"><h3>不会导入 · {refused.length} 项</h3>
        <ul>{refused.map((row, index) => <li key={`${row.path}:${index}`}><code>{row.path || "(未命名)"}</code><span>{row.area} · {row.reason}</span></li>)}</ul></section> : null}
      {preview.limits.length ? <ul className="oc-files-hint">{preview.limits.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      <p className="oc-files-hint">团队部分走受治理的提交，需要相应权限。</p>
    </>}
    {error ? <p role="alert">{textError(error)}</p> : null}
    <div>{receipt ? <button type="button" onClick={onClose}>完成</button> : <>
      <button type="button" disabled={busy} onClick={onConfirm}>{busy ? "正在导入…" : "确认导入"}</button>
      <button type="button" disabled={busy} onClick={onClose}>取消</button></>}</div>
  </Dialog>;
}

/** 系统 › 文件: the space as a plain folder (ADR 0157). */
export function FilesSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const path = (route.params.path ?? "").replace(/\/+$/, "");
  const parent = spaceParent(path);
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set(ancestors(path)));
  useEffect(() => { setExpanded((current) => new Set([...current, ...ancestors(path)])); }, [path]);
  const [withHistory, setWithHistory] = useState(false);
  const [notice, setNotice] = useState("");

  const root = useQuery(spaceFilesQueries.tree(""));
  const parentListing = useQuery({ ...spaceFilesQueries.tree(parent), enabled: Boolean(path) });
  const selectedEntry = path ? parentListing.data?.entries.find((entry) => entry.path === path) : undefined;
  const kind: "dir" | "file" | "unknown" = !path ? "dir" : selectedEntry?.kind ?? (parentListing.isSuccess ? "dir" : "unknown");
  const listing = useQuery({ ...spaceFilesQueries.tree(path), enabled: kind === "dir" });
  const file = useQuery({ ...spaceFilesQueries.file(path), enabled: kind === "file" });
  const expandedDirs = useMemo(() => [...expanded], [expanded]);
  const branches = useQueries({ queries: expandedDirs.map((dir) => spaceFilesQueries.tree(dir)) });

  const refresh = async () => {
    await client.invalidateQueries({ queryKey: queryKeys.spaceFiles.all });
    const project = spaceProject(path);
    if (project) await client.invalidateQueries({ queryKey: ["space", "project", project, "resources"] });
  };

  const exportArchive = useMutation({
    mutationFn: async () => saveBytes(exportName(), await spaceFilesApi.exportArchive(withHistory)),
    onSuccess: (saved) => setNotice(saved ? "空间已导出。" : "导出已取消。"),
  });
  const [preview, setPreview] = useState<SpaceImportPreview | null>(null);
  const [receipt, setReceipt] = useState<SpaceImportReceipt | null>(null);
  const previewImport = useMutation({
    mutationFn: async (dropped: File | undefined, operation) => {
      if (dropped && dropped.size > MAX_IMPORT_BYTES) throw new Error("导入包超过 64 MB，请拆分后再导入。");
      const picked = dropped ? { name: dropped.name, type: dropped.type, bytes: new Uint8Array(await dropped.arrayBuffer()) }
        : await getPlatformBridge().pickFile([".zip", "application/zip"]);
      if (!picked) return null;
      if (picked.bytes.length > MAX_IMPORT_BYTES) throw new Error("导入包超过 64 MB，请拆分后再导入。");
      return operation.run(() => spaceFilesApi.previewImport(bytesToBase64(picked.bytes)));
    },
    onSuccess: (value) => { setReceipt(null); setPreview(value); },
  });
  const commitImport = useMutation({
    mutationFn: (importId: string) => spaceFilesApi.commitImport(importId),
    onSuccess: async (value) => { setReceipt(value); await client.invalidateQueries(); },
  });
  const bridge = getPlatformBridge();
  const localPath = root.data?.local_path ?? null;
  const openFolder = useMutation({
    mutationFn: () => bridge.openPath(localSpacePath(localPath!, kind === "file" ? parent : path)),
    onSuccess: (opened) => setNotice(opened ? "" : "无法在文件管理器中打开这个位置。"),
  });

  const rows = useMemo(() => {
    const byDir = new Map(expandedDirs.map((dir, index) => [dir, branches[index]] as const));
    const out: AccessibleTreeRow[] = [{
      id: "", depth: 0, label: "空间", ...(localPath ? { secondary: localPath } : {}), expandable: true, expanded: expanded.has(""),
      selected: path === "", current: path === "" ? "page" : undefined, icon: "◈",
    }];
    const visit = (dir: string, depth: number) => {
      if (!expanded.has(dir)) return;
      const branch = byDir.get(dir);
      if (!branch || branch.isPending) { out.push({ id: `loading:${dir}`, depth, label: "正在读取…", disabled: true }); return; }
      if (branch.isError) { out.push({ id: `error:${dir}`, depth, label: "读取失败", secondary: textError(branch.error), disabled: true }); return; }
      for (const entry of branch.data.entries) {
        const locked = entry.area === "team" || entry.area === "work" || entry.area === "agents";
        out.push({
          id: entry.path, depth, label: entry.kind === "dir" ? `${entry.name}/` : entry.name,
          expandable: entry.kind === "dir", expanded: entry.kind === "dir" ? expanded.has(entry.path) : undefined,
          selected: entry.path === path, current: entry.path === path ? "page" : undefined,
          icon: entry.kind === "dir" ? "▤" : "▫",
          metadata: locked && depth === 1 ? <span className="oc-files-lock" aria-label="只读">只读</span> : undefined,
          dataAttributes: { "data-space-area": entry.area },
        });
        if (entry.kind === "dir") visit(entry.path, depth + 1);
      }
    };
    visit("", 1);
    return out;
  }, [branches, expanded, expandedDirs, localPath, path]);

  if (root.isPending) return <section className="oc-m6-system-state" role="status"><h1>正在读取空间</h1><p>不会用上次的结果填补当前未知。</p></section>;
  if ((root.isError && root.data === undefined)) return <section className="oc-m6-system-state" role="alert"><h1>空间文件没有到达</h1><p>{textError(root.error)}</p><button type="button" onClick={() => void root.refetch()}>重新读取</button></section>;

  const hint = readOnlyHint(path);
  const missing = Boolean(path) && parentListing.isSuccess && !selectedEntry && (listing.isError && listing.data === undefined);
  const primary = kind === "unknown" ? <p aria-busy="true" className="oc-files-empty">正在定位 {path}…</p>
    : missing ? <p role="alert" className="oc-files-empty">{path} 不存在或当前身份不可见。</p>
    : kind === "dir" ? listing.isPending ? <p aria-busy="true" className="oc-files-empty">正在读取文件夹…</p>
      : (listing.isError && listing.data === undefined) ? <p role="alert" className="oc-files-empty">{textError(listing.error)}<button type="button" onClick={() => void listing.refetch()}>重新读取</button></p>
      : <>{hint ? <p className="oc-files-lock" data-locked="true"><span aria-hidden>⊘</span>只读 · {hint}</p> : null}<FolderListing entries={listing.data.entries} onNavigate={onNavigate} /></>
    : file.isPending ? <p aria-busy="true" className="oc-files-empty">正在读取文件…</p>
    : (file.isError && file.data === undefined) ? <p role="alert" className="oc-files-empty">{textError(file.error)}<button type="button" onClick={() => void file.refetch()}>重新读取</button></p>
    : <FileContent file={file.data} onSaved={refresh} />;

  return <>
    <FileDropReview target="空间压缩包预览" validate={(file) => !file.name.toLowerCase().endsWith(".zip") ? "请拖入空间 ZIP 压缩包。"
      : file.size > MAX_IMPORT_BYTES ? "导入包超过 64 MB，请拆分后再导入。" : null}
      onConfirm={(file) => previewImport.mutateAsync(file)} />
    <F4HierarchyBrowser label="系统 · 文件" state={(listing.isError && listing.data === undefined) || (file.isError && file.data === undefined) ? "partial" : "normal"}
      route={{ canonicalHref: filesHref(path), restorationKey: "files-title", secondarySelectionActive: Boolean(path) }} onNavigate={onNavigate}
      identity={<IdentityBand eyebrow="System · Space" title="文件" meta={<span>空间就是一个普通文件夹：projects/ 可编辑，team/ 与 work/ 只读。</span>} />}
      toolbar={<div className="oc-files-toolbar">
        <Breadcrumb path={path} localPath={localPath} onNavigate={onNavigate} />
        <div className="oc-files-actions">
          <label className="oc-files-check"><input type="checkbox" checked={withHistory} onChange={(event) => setWithHistory(event.target.checked)} />包含历史</label>
          <button type="button" disabled={exportArchive.isPending} onClick={() => exportArchive.mutate()}>{exportArchive.isPending ? "正在导出…" : "导出"}</button>
          <button type="button" disabled={previewImport.isPending} onClick={() => previewImport.mutate(undefined)}>{previewImport.isPending ? "正在预览…" : "导入"}</button>
          {bridge.capabilities.openPath && localPath ? <button type="button" disabled={openFolder.isPending} onClick={() => openFolder.mutate()}>在文件管理器中打开</button> : null}
          <button type="button" onClick={() => void refresh()}>刷新</button>
        </div>
        {exportArchive.isError ? <p role="alert">{textError(exportArchive.error)}</p> : null}
        {previewImport.isError ? <p role="alert">{textError(previewImport.error)}</p> : null}
        {openFolder.isError ? <p role="alert">{textError(openFolder.error)}</p> : null}
        {notice ? <p role="status">{notice}</p> : null}
      </div>}
      // On a phone the tree is the index; choosing a path swaps to its listing or content (breadcrumb returns).
      secondary={<section className="oc-files-tree" aria-label="空间目录">
        <AccessibleTree label="空间目录树" rows={rows}
          onSelect={(id) => { if (!id.startsWith("loading:") && !id.startsWith("error:")) onNavigate(filesHref(id)); }}
          onToggle={(id, open) => setExpanded((current) => { const next = new Set(current); if (open) next.add(id); else next.delete(id); return next; })} />
      </section>}
      primary={<section className="oc-files-main" id="files-title" tabIndex={-1}>{primary}</section>}
      detail={kind === "unknown" || missing ? null : <HistoryPanel path={path} isFile={kind === "file"} current={file.data} onNavigate={onNavigate} onRestored={refresh} />}
      evidence={<EvidenceFooter items={[{ label: "Space", value: localPath ?? "remote server" }, { label: "Selected", value: path || "root" }, { label: "Area", value: path ? spaceArea(path) : "root" }]} />} />
    {preview ? <ImportDialog preview={preview} receipt={receipt} busy={commitImport.isPending} error={commitImport.error}
      onConfirm={() => commitImport.mutate(preview.import_id)} onClose={() => { setPreview(null); setReceipt(null); commitImport.reset(); }} /> : null}
  </>;
}
