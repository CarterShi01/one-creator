import { useEffect, useState } from "react";
import { File, Folder, FolderPlus, RefreshCw, Trash2, Upload } from "lucide-react";
import { ApiError, listDesk, mkdirDesk, moveDesk, readDesk, restoreDesk, statDesk,
  trashDesk, writeDesk, type DeskEntry } from "../api";
import type { CockpitSnapshot } from "../types";

export function DeskDomain({ snapshot }: { snapshot: CockpitSnapshot }) {
  const [path, setPath] = useState("");
  const [entries, setEntries] = useState<DeskEntry[]>([]);
  const [active, setActive] = useState<DeskEntry | null>(null);
  const [content, setContent] = useState<string | null>(null);
  const [target, setTarget] = useState("");
  const [trashId, setTrashId] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function refresh(next = path) {
    setError(null);
    try {
      const result = await listDesk(next);
      if (!result.ok) throw new Error("Desk 拒绝列目录");
      setPath(next); setEntries(result.entries ?? []); setActive(null); setContent(null);
    } catch (reason) { setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason)); }
  }

  useEffect(() => { if (snapshot.desk !== null) void refresh(""); }, [snapshot.desk]);

  async function open(entry: DeskEntry) {
    const next = path ? `${path}/${entry.name}` : String(entry.name ?? "");
    if (entry.kind === "directory") return refresh(next);
    setActive(entry); setContent(null); setError(null);
    try {
      const result = await readDesk(next);
      const file = result.file;
      setContent(file?.encoding === "base64" ? `[binary base64]\n${file.content ?? ""}` : file?.content ?? "");
      const strong = await statDesk(next);
      if (strong.entry) setActive(strong.entry);
    } catch (reason) { setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason)); }
  }

  async function mutate(run: () => Promise<unknown>) {
    setError(null);
    try { await run(); await refresh(path); }
    catch (reason) { setError(reason instanceof ApiError ? `${reason.status}:${reason.message}` : String(reason)); }
  }

  async function upload(file: File) {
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
    await mutate(() => writeDesk(path ? `${path}/${file.name}` : file.name, encoded, "base64"));
  }

  if (snapshot.desk === null) {
    return <section className="oc-page"><h1>Desk</h1><p className="oc-empty">Desk Authority 不可达，不等于目录为空。</p></section>;
  }
  const selectedPath = active ? (path ? `${path}/${active.name}` : String(active.name ?? "")) : "";
  return <section className="oc-page">
    <header className="oc-page-head"><div><span className="oc-eyebrow">文件入口</span><h1>Central Desk</h1></div>
      <button className="oc-btn" type="button" onClick={() => void refresh()}><RefreshCw size={13} />刷新</button></header>
    <p className="oc-muted">{path ? `desk://${path}` : snapshot.desk.root_ref}</p>
    <div className="flex flex-wrap gap-2">
      {path && <button className="oc-btn" type="button" onClick={() => void refresh(path.split("/").slice(0, -1).join("/"))}>上一级</button>}
      <button className="oc-btn" type="button" onClick={() => { const name = window.prompt("新目录名"); if (name) void mutate(() => mkdirDesk(path ? `${path}/${name}` : name)); }}><FolderPlus size={13} />新建目录</button>
      <label className="oc-btn"><Upload size={13} />上传文件<input className="sr-only" type="file" onChange={(event) => {
        const file = event.target.files?.[0]; if (!file) return;
        void upload(file);
      }} /></label>
    </div>
    {error && <p style={{ color: "var(--danger)" }}>{error}</p>}
    <div className="oc-notebook">
      <div className="oc-notebook-index">{entries.map((entry) => <button type="button" key={entry.ref ?? entry.name}
        className={entry.name === active?.name ? "oc-notebook-item is-active" : "oc-notebook-item"}
        onClick={() => void open(entry)}>{entry.kind === "directory" ? <Folder size={14} /> : <File size={14} />}{entry.name}<small>{entry.size ?? 0} B</small></button>)}</div>
      <div className="oc-notebook-body">{content !== null ? <pre className="oc-notebook-text">{content}</pre> : <p className="oc-empty">选择文件按需读取；目录不会递归扫描正文。</p>}</div>
    </div>
    {active && active.kind === "file" && <div className="flex flex-wrap gap-2">
      <input className="oc-input" value={target} onChange={(event) => setTarget(event.target.value)} placeholder="移动到 Desk 路径（可填 projects/<slug>/…）" />
      <button className="oc-btn" disabled={!target || !active.etag} type="button" onClick={() => void mutate(() => moveDesk(selectedPath, target, String(active.etag)))}>移动 / 归档</button>
      <button className="oc-btn" disabled={!active.etag} type="button" onClick={() => void mutate(() => trashDesk(selectedPath, String(active.etag)))}><Trash2 size={13} />回收</button>
    </div>}
    <div className="flex gap-2"><input className="oc-input" value={trashId} onChange={(event) => setTrashId(event.target.value)} placeholder="32 位 trash id" />
      <button className="oc-btn" disabled={!trashId} type="button" onClick={() => void mutate(() => restoreDesk(trashId))}>恢复</button></div>
  </section>;
}
