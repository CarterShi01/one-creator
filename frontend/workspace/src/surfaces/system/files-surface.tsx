import { useEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";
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
import { AccessibleTree, HistoryTimeline, IdentityBand, LineDiffView, MarkdownView, isMarkdownPath, type AccessibleTreeRow } from "@/ui";
import "./files-surface.css";
import { ContextMenu, Dialog, Skeleton, type MenuItem } from "@/ui/primitives";
import { FileDropReview } from "@/ui/patterns/FileDropReview";

// Team versions have no page of their own since 治理 was removed (2026-11); link to the Team.
const TEAM_HREF = "/cockpit?v=team";
const MAX_IMPORT_BYTES = 64 * 1024 * 1024;

export function filesHref(path = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "system", system: "files", ...(path ? { path } : {}) }).toString()}`;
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
  "move-directory": "移动目录", "trash-directory": "回收目录", metadata: "资料元数据",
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

/** Which entry was selected in each folder, so coming back from an opened file lands on it again. */
const lastSelection = new Map<string, string>();

type SortKey = "name" | "modified" | "actor" | "size";
const SORT_LABELS: Record<SortKey, string> = { name: "名称", modified: "修改时间", actor: "修改者", size: "大小" };

function compareEntries(sort: SortKey, ascending: boolean, actors: ReadonlyMap<string, string>) {
  return (a: SpaceEntry, b: SpaceEntry): number => {
    // Folders stay above files, as in the system file managers.
    if (a.kind !== b.kind) return a.kind === "dir" ? -1 : 1;
    const value = sort === "name" ? a.name.localeCompare(b.name, "zh-CN", { numeric: true })
      : sort === "modified" ? (a.modified_at ?? "").localeCompare(b.modified_at ?? "")
      : sort === "actor" ? (actors.get(a.path) ?? "").localeCompare(actors.get(b.path) ?? "", "zh-CN")
      : (a.size ?? -1) - (b.size ?? -1);
    return ascending ? value : -value;
  };
}

/** ← → ↑ and the clickable path of the current folder or file. */
function PathBar({ path, onNavigate }: { readonly path: string; readonly onNavigate: (href: string) => void }) {
  const parts = path.split("/").filter(Boolean);
  const go = (target: string) => (event: { preventDefault(): void }) => { event.preventDefault(); onNavigate(filesHref(target)); };
  return <div className="oc-files-pathbar">
    <span className="oc-files-pathbar__buttons">
      <button type="button" className="quiet" aria-label="后退" title="后退（Alt+←）" onClick={() => window.history.back()}>←</button>
      <button type="button" className="quiet" aria-label="前进" title="前进（Alt+→）" onClick={() => window.history.forward()}>→</button>
      <button type="button" className="quiet" aria-label="上一级" title="上一级（Alt+↑）" disabled={!path} onClick={() => onNavigate(filesHref(spaceParent(path)))}>↑</button>
    </span>
    <nav aria-label="当前路径"><ol>
      <li><a href={filesHref()} aria-current={!path ? "page" : undefined} onClick={go("")}>空间</a></li>
      {parts.map((part, index) => {
        const target = parts.slice(0, index + 1).join("/");
        return <li key={target}><a href={filesHref(target)} aria-current={target === path ? "page" : undefined} onClick={go(target)}>{part}</a></li>;
      })}
    </ol></nav>
  </div>;
}

/**
 * The folder's contents as the system file managers show them: sortable
 * columns, folders first; click selects, double click or Enter opens,
 * Backspace goes up, the right button opens the item's menu.
 */
function FileList({ entries, actors, selected, filter, onSelect, onOpen, onUp, onMenu }: {
  readonly entries: readonly SpaceEntry[];
  readonly actors: ReadonlyMap<string, string>;
  readonly selected: string;
  readonly filter: string;
  readonly onSelect: (path: string) => void;
  readonly onOpen: (entry: SpaceEntry) => void;
  readonly onUp: () => void;
  readonly onMenu: (entry: SpaceEntry) => readonly MenuItem[];
}) {
  const [sort, setSort] = useState<{ key: SortKey; ascending: boolean }>({ key: "name", ascending: true });
  const rowRefs = useRef(new Map<string, HTMLTableRowElement>());
  const needle = filter.trim().toLocaleLowerCase();
  const rows = useMemo(() => [...entries].filter((entry) => !needle || entry.name.toLocaleLowerCase().includes(needle))
    .sort(compareEntries(sort.key, sort.ascending, actors)), [entries, needle, sort, actors]);
  useEffect(() => { if (selected) rowRefs.current.get(selected)?.scrollIntoView({ block: "nearest" }); }, [selected]);
  if (!entries.length) return <p className="oc-files-empty" role="status">这个文件夹是空的。</p>;
  if (!rows.length) return <p className="oc-files-empty" role="status">这个文件夹里没有名字包含「{filter.trim()}」的项目。</p>;
  const move = (step: number) => {
    const index = rows.findIndex((entry) => entry.path === selected);
    const next = rows[Math.min(rows.length - 1, Math.max(0, index < 0 ? 0 : index + step))];
    if (next) { onSelect(next.path); rowRefs.current.get(next.path)?.focus(); }
  };
  const onKeyDown = (event: KeyboardEvent<HTMLTableSectionElement>) => {
    const current = rows.find((entry) => entry.path === selected);
    if (event.key === "ArrowDown") { event.preventDefault(); move(1); }
    else if (event.key === "ArrowUp" && !event.altKey) { event.preventDefault(); move(-1); }
    else if (event.key === "Home") { event.preventDefault(); move(-rows.length); }
    else if (event.key === "End") { event.preventDefault(); move(rows.length); }
    else if (event.key === "Enter" && current) { event.preventDefault(); onOpen(current); }
    else if (event.key === "Backspace" || (event.key === "ArrowUp" && event.altKey)) { event.preventDefault(); onUp(); }
  };
  const header = (key: SortKey) => <th scope="col" aria-sort={sort.key === key ? (sort.ascending ? "ascending" : "descending") : "none"}>
    <button type="button" onClick={() => setSort((value) => ({ key, ascending: value.key === key ? !value.ascending : true }))}>
      {SORT_LABELS[key]}{sort.key === key ? <span aria-hidden>{sort.ascending ? " ▴" : " ▾"}</span> : null}</button></th>;
  return <div className="oc-files-table-wrap"><table className="oc-files-table" aria-label="文件夹内容">
    <thead><tr>{header("name")}{header("modified")}{header("actor")}{header("size")}</tr></thead>
    <tbody onKeyDown={onKeyDown}>{rows.map((entry) => <ContextMenu key={entry.path} label={`${entry.name} 的操作`} items={onMenu(entry)}>
      <tr ref={(element) => { if (element) rowRefs.current.set(entry.path, element); else rowRefs.current.delete(entry.path); }}
        data-kind={entry.kind} data-space-area={entry.area} aria-selected={entry.path === selected} tabIndex={entry.path === selected || (!selected && entry === rows[0]) ? 0 : -1}
        onClick={() => onSelect(entry.path)} onDoubleClick={() => onOpen(entry)} onContextMenu={() => onSelect(entry.path)}>
        <th scope="row"><span className="oc-files-icon" data-kind={entry.kind} aria-hidden />{entry.name}
          {!entry.editable && entry.area !== "projects" ? <small className="oc-files-lock" aria-label="只读">只读</small> : null}</th>
        <td>{entry.modified_at ? instantLabel(entry.modified_at) : "—"}</td>
        <td>{actors.get(entry.path) ?? "—"}</td>
        <td>{entry.kind === "dir" ? "—" : sizeLabel(entry.size)}</td>
      </tr>
    </ContextMenu>)}</tbody>
  </table></div>;
}

/** The right-hand pane: what is selected, a look inside it, and its latest changes. */
function PreviewPane({ entry, folder, onOpen, onNavigate }: {
  readonly entry: SpaceEntry | undefined; readonly folder: string;
  readonly onOpen: (entry: SpaceEntry) => void; readonly onNavigate: (href: string) => void;
}) {
  const target = entry?.path ?? folder;
  const file = useQuery({ ...spaceFilesQueries.file(target), enabled: entry?.kind === "file" });
  const history = useInfiniteQuery(spaceFilesQueries.history(target));
  const recent = (history.data?.pages[0]?.entries ?? []).slice(0, 4);
  const markdown = file.data ? isMarkdownPath(file.data.path, file.data.media_type) : false;
  return <aside className="oc-files-preview" aria-label="预览">
    <header>
      <strong>{entry ? entry.name : folder ? folder.split("/").at(-1) : "空间"}</strong>
      <small>{entry ? `${typeLabel(entry)}${entry.kind === "file" ? ` · ${sizeLabel(entry.size)}` : ""}` : "文件夹"}{readOnlyHint(target) ? " · 只读" : ""}</small>
    </header>
    {entry?.kind === "file" ? <div className="oc-files-preview__body">
      {file.isPending ? <p aria-busy="true">正在读取…</p>
        : file.isError && !file.data ? <p role="alert">{textError(file.error)}</p>
        : typeof file.data?.text !== "string" ? <p>二进制文件，不在这里预览。</p>
        : markdown ? <MarkdownView source={file.data.text.slice(0, 4000)} label={`${entry.name} 预览`} />
        : <pre>{file.data.text.slice(0, 4000)}</pre>}
    </div> : <p className="oc-files-preview__hint">{entry ? "双击或按 Enter 打开这个文件夹。" : "选中一个文件，在这里预览它。"}</p>}
    {entry ? <button type="button" onClick={() => onOpen(entry)}>{entry.kind === "dir" ? "打开文件夹" : "打开"}</button> : null}
    <section aria-label="最近变更">
      <h3>最近变更</h3>
      {history.isPending ? <p aria-busy="true">正在读取…</p>
        : !recent.length ? <p>还没有变更记录。</p>
        : <ol>{recent.map((item) => <li key={item.id}><span>{item.actor}</span><small>{opLabels[item.op] ?? item.op} · {instantLabel(item.at)}</small></li>)}</ol>}
      {entry?.kind === "file" ? <a href={filesHref(entry.path)} onClick={(event) => { event.preventDefault(); onNavigate(filesHref(entry.path)); }}>全部变更记录 ›</a> : null}
    </section>
  </aside>;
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
      {["move-directory", "trash-directory"].includes(confirm.op)
        ? <p>目录版本会恢复其中记录的文件和空目录，不删除后来新增的其他材料。</p> : null}
      {restore.isError ? <p role="alert">{textError(restore.error)}</p> : null}
      <div><button type="button" disabled={restore.isPending} onClick={() => restore.mutate(confirm.id)}>{restore.isPending ? "正在恢复…" : "确认恢复"}</button>
        <button type="button" onClick={() => setConfirm(null)}>取消</button></div>
    </Dialog> : null}
    {history.isPending ? <p aria-busy="true">正在读取变更记录…</p>
      : (history.isError && history.data === undefined) ? <p role="alert">{textError(history.error)}<button type="button" onClick={() => void history.refetch()}>重新读取</button></p>
      : <HistoryTimeline label="变更记录" empty="这里还没有变更记录。" items={entries.map((entry) => {
        const directory = ["move-directory", "trash-directory"].includes(entry.op);
        const hasVersion = entry.after !== null || entry.before !== null;
        const viewable = entry.source === "files" && hasVersion && !directory;
        const material = spaceArea(entry.path) === "projects"
          && !/(?:^|\/)project-resources\.json$/i.test(entry.path)
          && !/^projects\/[^/]+\/project\.(?:md|json)$/i.test(entry.path);
        const restorable = entry.source === "files" && hasVersion && material;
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
              {restorable ? <button type="button" disabled={restore.isPending} onClick={() => setConfirm(entry)}>
                {directory ? "恢复目录版本" : "恢复到此版本"}</button> : null}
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
  const title = receipt ? receipt.complete === true ? "导入完成" : receipt.complete === false ? "导入未全部完成" : "导入结果待核对" : "导入预览";
  return <Dialog open className="oc-files-dialog" title={title} aria-labelledby="files-import-title"
    onOpenChange={(open) => { if (!open && !busy) onClose(); }}>
    <header><h2 id="files-import-title">{title}</h2></header>
    {receipt ? <><dl className="oc-files-counts">
      <div><dt>新建项目</dt><dd>{receipt.projects.created}</dd></div>
      <div><dt>写入文件</dt><dd>{receipt.projects.files_written}</dd></div>
      <div><dt>团队</dt><dd>{receipt.team.revision != null ? `已提交 r${receipt.team.revision}` : "没有变化"}</dd></div>
    </dl>
      {receipt.failed.length ? <section role="alert" className="oc-files-refused" aria-label="未完成的导入">
        <h3>未完成 · {receipt.failed.length} 项</h3><ul>{receipt.failed.map((row, index) =>
          <li key={`${row.path}:${index}`}><code>{row.path || "(未命名)"}</code><span>{row.reason}
            {row.committed ? "；已有写入，先核对恢复状态，不要直接重放。" : ""}</span></li>)}</ul>
      </section> : null}
      {receipt.complete !== true ? <p role="status">已提交的内容不会自动回滚。请核对变更记录与恢复状态，再重新预览未完成的部分。</p>
        : <p>预览中允许导入的内容已完成；跳过项没有被导入，也不会继承来源的本地认可。</p>}
    </> : <>
      <dl className="oc-files-counts">
        <div><dt>新建项目</dt><dd>{preview.projects.create.length}</dd></div>
        <div><dt>更新文件</dt><dd>{preview.projects.update}</dd></div>
        <div><dt>未变化</dt><dd>{preview.projects.unchanged}</dd></div>
        <div><dt>目录</dt><dd>{preview.projects.directories}</dd></div>
        <div><dt>分类与来源</dt><dd>{preview.projects.metadata}</dd></div>
        <div><dt>团队变更</dt><dd>{preview.team.changes}</dd></div>
        <div><dt>工作记录（跳过）</dt><dd>{preview.work.skipped}</dd></div>
        {preview.agents.skipped ? <div><dt>Agent 自述（跳过）</dt><dd>{preview.agents.skipped}</dd></div> : null}
      </dl>
      {preview.projects.create.length ? <p>将新建：{preview.projects.create.join("、")}</p> : null}
      {preview.projects.metadata_preview.length ? <details><summary>核对资料分类与来源 · {preview.projects.metadata} 项</summary>
        <p>来源记录只说明来处，不代表本地认可；覆盖资源的现有认可记录会保留在历史中。</p>
        <ul>{preview.projects.metadata_preview.map((row) => <li key={row.path}>
          <code>{row.path}</code><p>分类：{row.before.doc_type ?? "未分类"} → {row.after.doc_type ?? "未分类"}；
            标签：{row.before.tags.join("、") || "无"} → {row.after.tags.join("、") || "无"}</p>
          {row.before.curated ? <p>包含本地认可记录，导入后会清空当前绑定；历史仍保留。</p> : null}
        </li>)}</ul>
        {preview.projects.metadata_preview_truncated ? <p>这里只列出前 128 项，清单尚未完全展开；可取消后缩小导入范围再核对。</p> : null}
      </details> : null}
      {preview.limits.length ? <ul className="oc-files-hint">{preview.limits.map((line) => <li key={line}>{line}</li>)}</ul> : null}
      <p className="oc-files-hint">团队部分走受治理的提交，需要相应权限。</p>
    </>}
    {refused.length ? <section className="oc-files-refused" aria-label="不会导入的内容"><h3>不会导入 · {refused.length} 项</h3>
      <ul>{refused.map((row, index) => <li key={`${row.path}:${index}`}><code>{row.path || "(未命名)"}</code><span>{row.area} · {row.reason}</span></li>)}</ul></section> : null}
    {error ? <p role="alert">{textError(error)}</p> : null}
    <div>{receipt ? <button type="button" onClick={onClose}>{receipt.complete === true ? "完成" : "关闭"}</button> : <>
      <button type="button" disabled={busy} onClick={onConfirm}>{busy ? "正在导入…" : "确认导入"}</button>
      <button type="button" disabled={busy} onClick={onClose}>取消</button></>}</div>
  </Dialog>;
}

/**
 * 主机 › 文件: the space as a plain folder (ADR 0157), laid out like the
 * system file managers people already know: folders on the left, the path and
 * the folder's contents in the middle, a preview on the right. Opening a file
 * shows it on the whole page with its change history.
 */
export function FilesSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const path = (route.params.path ?? "").replace(/\/+$/, "");
  const parent = spaceParent(path);
  const [expanded, setExpanded] = useState<ReadonlySet<string>>(() => new Set(ancestors(path)));
  useEffect(() => { setExpanded((current) => new Set([...current, ...ancestors(path)])); }, [path]);
  const [withHistory, setWithHistory] = useState(false);
  const [notice, setNotice] = useState("");
  const [filter, setFilter] = useState("");
  const [previewOpen, setPreviewOpen] = useState(true);
  const searchRef = useRef<HTMLInputElement>(null);

  const root = useQuery(spaceFilesQueries.tree(""));
  const parentListing = useQuery({ ...spaceFilesQueries.tree(parent), enabled: Boolean(path) });
  const selectedEntry = path ? parentListing.data?.entries.find((entry) => entry.path === path) : undefined;
  const kind: "dir" | "file" | "unknown" = !path ? "dir" : selectedEntry?.kind ?? (parentListing.isSuccess ? "dir" : "unknown");
  const listing = useQuery({ ...spaceFilesQueries.tree(path), enabled: kind === "dir" });
  const file = useQuery({ ...spaceFilesQueries.file(path), enabled: kind === "file" });
  const expandedDirs = useMemo(() => [...expanded], [expanded]);
  const branches = useQueries({ queries: expandedDirs.map((dir) => spaceFilesQueries.tree(dir)) });
  // Who changed each entry last, from the folder's own change history (one read, no guessing).
  const folderHistory = useInfiniteQuery({ ...spaceFilesQueries.history(path), enabled: kind === "dir" });
  const actors = useMemo(() => {
    const map = new Map<string, string>();
    for (const entry of folderHistory.data?.pages.flatMap((page) => page.entries) ?? []) {
      const parts = entry.path.split("/");
      const depth = path ? path.split("/").length + 1 : 1;
      const child = parts.slice(0, depth).join("/");
      if (child && !map.has(child)) map.set(child, entry.actor);
    }
    return map;
  }, [folderHistory.data, path]);

  const [selected, setSelected] = useState(() => lastSelection.get(path) ?? "");
  useEffect(() => { setSelected(lastSelection.get(path) ?? ""); setFilter(""); }, [path]);
  const select = (target: string) => { setSelected(target); lastSelection.set(path, target); };
  const entries = listing.data?.entries ?? [];
  const current = entries.find((entry) => entry.path === selected);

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
    mutationFn: (target: string) => bridge.openPath(localSpacePath(localPath!, target)),
    onSuccess: (opened) => setNotice(opened ? "" : "无法在文件管理器中打开这个位置。"),
  });
  const copyPath = (target: string) => {
    const value = target || "/";
    void bridge.copyText(value).then(() => setNotice(`已复制路径：${value}`), () => setNotice("没有复制成功，请重试。"));
  };
  const open = (entry: SpaceEntry) => { lastSelection.set(path, entry.path); onNavigate(filesHref(entry.path)); };
  const up = () => { if (path) onNavigate(filesHref(parent)); };
  const canEdit = (entry: SpaceEntry | undefined) => entry?.kind === "file" && spaceFileEditable(entry.path, entry.editable);
  const menuFor = (entry: SpaceEntry): readonly MenuItem[] => [
    { id: "open", label: entry.kind === "dir" ? "打开文件夹" : "打开", onSelect: () => open(entry) },
    ...(canEdit(entry) ? [{ id: "edit", label: "编辑", onSelect: () => onNavigate(filesHref(entry.path)) }] : []),
    ...(entry.kind === "file" ? [{ id: "history", label: "变更记录", onSelect: () => onNavigate(filesHref(entry.path)) }] : []),
    { id: "copy", label: "复制路径", separated: true, onSelect: () => copyPath(entry.path) },
    ...(bridge.capabilities.openPath && localPath ? [{ id: "reveal", label: "在文件管理器中显示", onSelect: () => openFolder.mutate(entry.kind === "dir" ? entry.path : spaceParent(entry.path)) }] : []),
  ];

  useEffect(() => {
    // Ctrl/Cmd+F searches this folder; Space opens or closes the preview. (Alt+← / Alt+→ are the application's 后退 / 前进.)
    const onKey = (event: globalThis.KeyboardEvent) => {
      const typing = event.target instanceof HTMLElement && (event.target.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName));
      if ((event.ctrlKey || event.metaKey) && !event.altKey && event.key.toLowerCase() === "f" && kind === "dir") { event.preventDefault(); searchRef.current?.focus(); return; }
      if (typing) return;
      if (event.key === " " && kind === "dir" && event.target instanceof HTMLElement && event.target.closest(".oc-files-table")) { event.preventDefault(); setPreviewOpen((value) => !value); }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [kind]);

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
      // The tree lists folders only; their files are in the middle.
      for (const entry of branch.data.entries.filter((item) => item.kind === "dir")) {
        const locked = entry.area === "team" || entry.area === "work" || entry.area === "agents";
        out.push({
          id: entry.path, depth, label: entry.name,
          expandable: true, expanded: expanded.has(entry.path),
          selected: entry.path === path || (kind === "file" && entry.path === parent), current: entry.path === path ? "page" : undefined,
          icon: "▤",
          metadata: locked && depth === 1 ? <span className="oc-files-lock" aria-label="只读">只读</span> : undefined,
          dataAttributes: { "data-space-area": entry.area },
        });
        visit(entry.path, depth + 1);
      }
    };
    visit("", 1);
    return out;
  }, [branches, expanded, expandedDirs, kind, localPath, parent, path]);

  if (root.isPending) return <section className="oc-m6-system-state"><Skeleton label="正在读取空间" rows={8} /></section>;
  if ((root.isError && root.data === undefined)) return <section className="oc-m6-system-state" role="alert"><h1>空间文件没有到达</h1><p>{textError(root.error)}</p><button type="button" onClick={() => void root.refetch()}>重新读取</button></section>;

  const hint = readOnlyHint(path);
  const missing = Boolean(path) && parentListing.isSuccess && !selectedEntry && (listing.isError && listing.data === undefined);
  const folderView = kind === "dir" && !missing;
  const listingBody = listing.isPending ? <Skeleton label="正在读取文件夹" rows={6} />
    : (listing.isError && listing.data === undefined) ? <p role="alert" className="oc-files-empty">{textError(listing.error)}<button type="button" onClick={() => void listing.refetch()}>重新读取</button></p>
    : <FileList entries={entries} actors={actors} selected={selected} filter={filter} onSelect={select} onOpen={open} onUp={up} onMenu={menuFor} />;
  const shown = filter.trim() ? entries.filter((entry) => entry.name.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase())).length : entries.length;
  const primary = kind === "unknown" ? <p aria-busy="true" className="oc-files-empty">正在定位 {path}…</p>
    : missing ? <p role="alert" className="oc-files-empty">{path} 不存在或当前身份不可见。</p>
    : folderView ? <div className="oc-files-browser" data-preview={previewOpen || undefined}><div className="oc-files-folder">
      <PathBar path={path} onNavigate={onNavigate} />
      {hint ? <p className="oc-files-lock" data-locked="true"><span aria-hidden>⊘</span>只读 · {hint}</p> : null}
      {listingBody}
      <footer className="oc-files-status" aria-live="polite">{listing.data ? `${shown} 项${shown !== entries.length ? `（共 ${entries.length} 项）` : ""}` : ""}
        {current ? ` · 选中 1 项${current.kind === "file" ? ` · ${sizeLabel(current.size)}` : ""}` : ""}</footer>
    </div>{previewOpen ? <PreviewPane entry={current} folder={path} onOpen={open} onNavigate={onNavigate} /> : null}</div>
    : file.isPending ? <p aria-busy="true" className="oc-files-empty">正在读取文件…</p>
    : (file.isError && file.data === undefined) ? <p role="alert" className="oc-files-empty">{textError(file.error)}<button type="button" onClick={() => void file.refetch()}>重新读取</button></p>
    : <div className="oc-files-folder"><PathBar path={path} onNavigate={onNavigate} /><FileContent file={file.data} onSaved={refresh} /></div>;

  const selection = kind === "file" ? selectedEntry : current;
  const toolbar = <div className="oc-files-toolbar">
    {/* Left: the whole space. Then: the selected item (greyed out, never hidden, when nothing is selected). Right: search. */}
    <button type="button" disabled={previewImport.isPending} data-diagnostic-action="导入" onClick={() => previewImport.mutate(undefined)}>{previewImport.isPending ? "正在预览…" : "导入"}</button>
    <button type="button" disabled={exportArchive.isPending} data-diagnostic-action="导出" onClick={() => exportArchive.mutate()}>{exportArchive.isPending ? "正在导出…" : "导出"}</button>
    <label className="oc-files-check"><input type="checkbox" checked={withHistory} onChange={(event) => setWithHistory(event.target.checked)} />含历史</label>
    {bridge.capabilities.openPath && localPath ? <button type="button" disabled={openFolder.isPending} onClick={() => openFolder.mutate(kind === "file" ? parent : path)}>在文件管理器中打开</button> : null}
    <span className="oc-files-toolbar__divider" aria-hidden />
    {/* An opened file has its own 编辑 and its change history beside it; a folder acts on the selected entry. */}
    {kind === "dir" ? <>
      <button type="button" disabled={!current} onClick={() => current && open(current)}>打开</button>
      <button type="button" disabled={!current || current.kind !== "file"} onClick={() => current && onNavigate(filesHref(current.path))}>变更记录</button>
    </> : null}
    <button type="button" disabled={!selection && !path} onClick={() => copyPath(selection?.path ?? path)}>复制路径</button>
    <span className="oc-toolbar-spacer" />
    {kind === "dir" ? <input ref={searchRef} type="search" className="oc-files-search" aria-label="在当前文件夹中筛选" placeholder="在当前文件夹中筛选"
      value={filter} onChange={(event) => setFilter(event.target.value)} /> : null}
    <button type="button" className="quiet" onClick={() => void refresh()}>刷新</button>
    {exportArchive.isError || previewImport.isError || openFolder.isError || notice
      ? <p className="oc-files-toolbar__note" role={exportArchive.isError || previewImport.isError || openFolder.isError ? "alert" : "status"}>
        {exportArchive.isError ? textError(exportArchive.error) : previewImport.isError ? textError(previewImport.error) : openFolder.isError ? textError(openFolder.error) : notice}</p> : null}
  </div>;

  return <>
    <FileDropReview target="空间压缩包预览" validate={(file) => !file.name.toLowerCase().endsWith(".zip") ? "请拖入空间 ZIP 压缩包。"
      : file.size > MAX_IMPORT_BYTES ? "导入包超过 64 MB，请拆分后再导入。" : null}
      onConfirm={(file) => previewImport.mutateAsync(file)} />
    <F4HierarchyBrowser label="运行中心 · 文件" state={(listing.isError && listing.data === undefined) || (file.isError && file.data === undefined) ? "partial" : "normal"}
      route={{ canonicalHref: filesHref(path), restorationKey: "files-title", secondarySelectionActive: Boolean(path) }} onNavigate={onNavigate}
      identity={<IdentityBand title="文件" meta={<span>{kind === "file" ? path : "projects/ 可以编辑，team/ 与 work/ 由 OC 生成，只能查看"}</span>} />}
      toolbar={toolbar}
      // On a phone the tree is the index; choosing a folder swaps to its contents (the path bar returns).
      secondary={<section className="oc-files-tree" aria-label="文件夹">
        <AccessibleTree label="文件夹" rows={rows}
          onSelect={(id) => { if (!id.startsWith("loading:") && !id.startsWith("error:")) onNavigate(filesHref(id)); }}
          onToggle={(id, isOpen) => setExpanded((value) => { const next = new Set(value); if (isOpen) next.add(id); else next.delete(id); return next; })} />
      </section>}
      primary={<section className="oc-files-main" id="files-title" tabIndex={-1}>{primary}</section>}
      // A folder shows its preview inside the page (folders | list | preview); an opened file shows its change history beside it.
      detail={kind === "file" && !missing ? <HistoryPanel path={path} isFile current={file.data} onNavigate={onNavigate} onRestored={refresh} /> : null} />
    {preview ? <ImportDialog preview={preview} receipt={receipt} busy={commitImport.isPending} error={commitImport.error}
      onConfirm={() => commitImport.mutate(preview.import_id)} onClose={() => { setPreview(null); setReceipt(null); commitImport.reset(); }} /> : null}
  </>;
}
