import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { ArrowUpFromLine, File, Folder, FolderPlus, RefreshCw, Search, Trash2, Undo2, Upload } from "lucide-react";
import {
  ApiError, listDesk, mkdirDesk, moveDesk, readDesk, restoreDesk, statDesk,
  trashDesk, writeDesk, type DeskEntry,
} from "../../api";
import type { DeskProjection } from "../../types";
import { patchCurrentParams, useParam } from "../../url";

/**
 * The Central Desk browser.
 *
 * Desk is **principal-scoped and deliberately not project-scoped**: it holds
 * the unsorted and the common — files that belong to no project. An earlier
 * revision took a `rootPath` so a project page could mount `projects/<slug>`
 * as that project's files. That was wrong at the model level, not merely in
 * the UI: it invented a project↔Desk binding the storage layout does not have,
 * and pointed at a Desk directory convention no code enforces. What belongs to
 * a project is its memory (`project.memory`) and its work units (`work.unit`),
 * both under the Memory authority and addressed by project.
 *
 * So there is exactly one root, the principal's own, and no caller re-anchors it.
 *
 * The previous version had none of the ordinary affordances of a file browser —
 * no breadcrumb (only an "up" button), no search, no sorting despite mtime
 * being in the page all along, `window.prompt` for creating a directory,
 * and a restore box demanding a hand-typed 32-character id.
 */

type SortKey = "name" | "size" | "mtime";

/** A trash receipt from this session. The Desk authority deliberately keeps the
 trash area out of directory listings and exposes no way to enumerate it, so a
 browsable recycle bin cannot be built honestly. What can be built is this: the
 ids come from operations that actually happened in front of you, which makes
 the case that matters — undoing what you just deleted — one click instead of
 an id you never had. */
interface TrashReceipt {
  trashId: string;
  path: string;
  at: number;
}

export function DeskBrowser({
  desk,
}: {
  /** `null` = Desk Authority unreachable, which is not the same as empty. */
  desk?: DeskProjection | null;
}) {
  const [rel, setRel] = useState("");
  const [entries, setEntries] = useState<DeskEntry[]>([]);
  const [active, setActive] = useState<DeskEntry | null>(null);
  const [content, setContent] = useState<string | null>(null);
  const [query, setQuery] = useState("");
  const [sort, setSort] = useState<SortKey>("name");
  const [moveTarget, setMoveTarget] = useState("");
  const [newDir, setNewDir] = useState<string | null>(null);
  const [trashed, setTrashed] = useState<TrashReceipt[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [targetPath, setTargetPath] = useParam("desk_path", { replace: false });
  const [missingTarget, setMissingTarget] = useState(false);
  const requestSequence = useRef(0);

  const loadDirectory = useCallback(async (next: string, request = ++requestSequence.current) => {
    setError(null);
    setMissingTarget(false);
    try {
      const result = await listDesk(next);
      if (!result.ok) throw new Error("Desk 拒绝列目录");
      if (request !== requestSequence.current) return;
      setRel(next);
      setEntries(result.entries ?? []);
      setActive(null);
      setContent(null);
    } catch (reason) {
      if (request === requestSequence.current) {
        setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
      }
    }
  }, []);

  const loadTarget = useCallback(async (path: string) => {
    const request = ++requestSequence.current;
    if (!path) {
      await loadDirectory("", request);
      return;
    }
    setError(null);
    setMissingTarget(false);
    setContent(null);
    try {
      const strong = await statDesk(path);
      if (!strong.ok || !strong.entry) throw new ApiError(404, "Desk 对象不存在");
      if (strong.entry.kind === "directory") {
        await loadDirectory(path, request);
        return;
      }
      const parts = path.split("/");
      const parent = parts.slice(0, -1).join("/");
      const [listing, result] = await Promise.all([listDesk(parent), readDesk(path)]);
      if (!listing.ok) throw new Error("Desk 拒绝列目录");
      if (request !== requestSequence.current) return;
      setRel(parent);
      setEntries(listing.entries ?? []);
      setActive(strong.entry);
      const file = result.file;
      setContent(file?.encoding === "base64"
        ? `[binary base64]\n${file.content ?? ""}`
        : file?.content ?? "");
    } catch (reason) {
      if (request !== requestSequence.current) return;
      setActive(null);
      setMissingTarget(true);
      setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
    }
  }, [loadDirectory]);

  useEffect(() => {
    if (desk === null) return;
    void loadTarget(targetPath);
  }, [desk, targetPath, loadTarget]);

  function open(entry: DeskEntry) {
    const next = [rel, String(entry.name ?? "")].filter(Boolean).join("/");
    setTargetPath(next);
  }

  async function mutate(run: () => Promise<unknown>) {
    setError(null);
    try {
      await run();
      patchCurrentParams({ desk_path: rel || null }, true);
      await loadDirectory(rel);
    } catch (reason) {
      setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
    }
  }

  async function upload(file: globalThis.File) {
    const encoded = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(reader.error ?? new Error("读取上传文件失败"));
      reader.onload = () => {
        const result = String(reader.result ?? "");
        const comma = result.indexOf(",");
        if (comma < 0) reject(new Error("上传文件编码失败"));
        else resolve(result.slice(comma + 1));
      };
      reader.readAsDataURL(file);
    });
    await mutate(() => writeDesk([rel, file.name].filter(Boolean).join("/"), encoded, "base64"));
  }

  async function trash(entry: DeskEntry) {
    const path = [rel, String(entry.name ?? "")].filter(Boolean).join("/");
    setError(null);
    try {
      const result = await trashDesk(path, String(entry.etag)) as { trash_id?: string };
      if (result?.trash_id) {
        setTrashed((prior) => [{ trashId: result.trash_id!, path, at: Date.now() }, ...prior].slice(0, 10));
      }
      patchCurrentParams({ desk_path: rel || null }, true);
      await loadDirectory(rel);
    } catch (reason) {
      setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason));
    }
  }

  const crumbs = useMemo(() => {
    const parts = rel ? rel.split("/") : [];
    return parts.map((name, index) => ({ name, path: parts.slice(0, index + 1).join("/") }));
  }, [rel]);

  const rows = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filtered = needle
      ? entries.filter((entry) => String(entry.name ?? "").toLowerCase().includes(needle))
      : entries;
    // directories first — a mixed listing sorted purely by name makes a large
    // tree unreadable
    return [...filtered].sort((a, b) => {
      const dir = Number(b.kind === "directory") - Number(a.kind === "directory");
      if (dir !== 0) return dir;
      if (sort === "size") return (b.size ?? 0) - (a.size ?? 0);
      if (sort === "mtime") return (b.mtime_ns ?? 0) - (a.mtime_ns ?? 0);
      return String(a.name ?? "").localeCompare(String(b.name ?? ""));
    });
  }, [entries, query, sort]);

  if (desk === null) {
    return <p className="oc-empty">项目资料源暂不可达，不代表目录为空。</p>;
  }

  const selectedPath = active ? [rel, String(active.name ?? "")].filter(Boolean).join("/") : "";

  return (
    <div className="grid gap-2.5">
      <div className="flex flex-wrap items-center gap-x-1.5 gap-y-1 text-xs">
        <button
          type="button"
          className="oc-chip mono"
          onClick={() => setTargetPath("")}
          title="Desk 根"
        >
          Desk
        </button>
        {crumbs.map((crumb) => (
          <span key={crumb.path} className="inline-flex items-center gap-1.5">
            <span style={{ color: "var(--muted)" }}>/</span>
            <button type="button" className="oc-chip mono" onClick={() => setTargetPath(crumb.path)}>
              {crumb.name}
            </button>
          </span>
        ))}
      </div>

      <div className="oc-lensbar">
        <div className="flex flex-wrap gap-1.5">
          {rel && (
            <button
              type="button"
              className="oc-btn"
              onClick={() => setTargetPath(rel.split("/").slice(0, -1).join("/"))}
            >
              <ArrowUpFromLine size={13} aria-hidden />上一级
            </button>
          )}
          <button type="button" className="oc-btn" onClick={() => void loadTarget(targetPath)}>
            <RefreshCw size={13} aria-hidden />刷新
          </button>
          <button type="button" className="oc-btn" onClick={() => setNewDir("")}>
            <FolderPlus size={13} aria-hidden />新建目录
          </button>
          <label className="oc-btn">
            <Upload size={13} aria-hidden />上传
            <input
              className="sr-only"
              type="file"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void upload(file);
              }}
            />
          </label>
          {(["name", "size", "mtime"] as SortKey[]).map((key) => (
            <button
              key={key}
              type="button"
              className="oc-lens"
              aria-selected={sort === key}
              onClick={() => setSort(key)}
            >
              {key === "name" ? "按名称" : key === "size" ? "按大小" : "按时间"}
            </button>
          ))}
        </div>
        <span className="inline-flex items-center gap-1.5">
          <Search size={13} aria-hidden style={{ color: "var(--muted)" }} />
          <input
            className="oc-search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="在本目录中搜索…"
            aria-label="搜索文件"
          />
        </span>
      </div>

      {newDir !== null && (
        <div className="flex flex-wrap gap-2">
          <input
            className="oc-input"
            autoFocus
            value={newDir}
            onChange={(event) => setNewDir(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Escape") setNewDir(null);
              if (event.key === "Enter" && newDir.trim()) {
                void mutate(() => mkdirDesk([rel, newDir.trim()].filter(Boolean).join("/")));
                setNewDir(null);
              }
            }}
            placeholder="新目录名，回车创建，Esc 取消"
            aria-label="新目录名"
          />
          <button type="button" className="oc-btn" onClick={() => setNewDir(null)}>取消</button>
        </div>
      )}

      {error && <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="m-0 text-xs" style={{ color: "var(--danger)" }}>{error}</p>
        {missingTarget && <button type="button" className="oc-btn" onClick={() => setTargetPath("")}>清除失效定位</button>}
      </div>}

      <div className="oc-notebook">
        <div className="oc-notebook-index">
          {rows.length === 0 && (
            <p className="oc-empty">
              {query ? `本目录没有名字包含“${query}”的条目` : "这个目录是空的。"}
            </p>
          )}
          {rows.map((entry) => (
            <button
              type="button"
              key={entry.ref ?? entry.name}
              className={entry.name === active?.name ? "oc-notebook-item is-active" : "oc-notebook-item"}
              onClick={() => open(entry)}
            >
              {entry.kind === "directory"
                ? <Folder size={14} aria-hidden />
                : <File size={14} aria-hidden />}
              <span className="min-w-0 flex-1 truncate">{entry.name}</span>
              <small>{entry.kind === "directory" ? "" : `${entry.size ?? 0} B`}</small>
            </button>
          ))}
        </div>
        <div className="oc-notebook-body">
          {content !== null
            ? <pre className="oc-notebook-text">{content}</pre>
            : <p className="oc-empty">选择文件按需读取；目录不会递归扫描正文。</p>}
        </div>
      </div>

      {active && active.kind === "file" && (
        <div className="flex flex-wrap gap-2">
          <input
            className="oc-input"
            value={moveTarget}
            onChange={(event) => setMoveTarget(event.target.value)}
            placeholder="移动到 Desk 路径"
            aria-label="移动目标路径"
          />
          <button
            type="button"
            className="oc-btn"
            disabled={!moveTarget || !active.etag}
            onClick={() => void mutate(() =>
              moveDesk(selectedPath, moveTarget, String(active.etag)))}
          >
            移动 / 归档
          </button>
          <button
            type="button"
            className="oc-btn"
            disabled={!active.etag}
            onClick={() => void trash(active)}
          >
            <Trash2 size={13} aria-hidden />回收
          </button>
        </div>
      )}

      {trashed.length > 0 && (
        <div className="grid gap-1.5">
          <span className="oc-eyebrow" title="Desk 不提供枚举回收区的能力，所以这里只列本次会话中你亲手回收的条目">
            本次会话回收的（可撤销）
          </span>
          {trashed.map((receipt) => (
            <div key={receipt.trashId} className="oc-object-row">
              <span className="mono min-w-0 flex-1 truncate">{receipt.path}</span>
              <button
                type="button"
                className="oc-btn"
                onClick={() => void mutate(async () => {
                  await restoreDesk(receipt.trashId);
                  setTrashed((prior) => prior.filter((item) => item.trashId !== receipt.trashId));
                })}
              >
                <Undo2 size={13} aria-hidden />撤销
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
