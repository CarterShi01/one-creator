import { useEffect, useState } from "react";
import { Dialog } from "../primitives";

export function FileDropReview({ enabled = true, target, onConfirm, validate }: {
  readonly enabled?: boolean; readonly target: string; readonly onConfirm: (file: File) => Promise<unknown>;
  readonly validate?: (file: File) => string | null;
}) {
  const [file, setFile] = useState<File | null>(null), [busy, setBusy] = useState(false), [error, setError] = useState("");
  useEffect(() => { setFile(null); setError(""); }, [target, enabled]);
  useEffect(() => {
    if (!enabled) return;
    const receive = (event: Event) => {
      if (!(event instanceof CustomEvent)) return;
      event.preventDefault();
      const value: unknown = event.detail;
      if (!Array.isArray(value) || value.length !== 1 || !(value[0] instanceof File)) {
        setError("请一次拖入一个文件。"); return;
      }
      if (busy) { setError("请先完成当前文件的导入。"); return; }
      setFile(value[0]); setError(validate?.(value[0]) ?? "");
    };
    window.addEventListener("cockpit-files-dropped", receive);
    return () => window.removeEventListener("cockpit-files-dropped", receive);
  }, [enabled, busy, validate]);
  const confirm = async () => {
    if (!file || busy || validate?.(file)) return;
    setBusy(true); setError("");
    try { await onConfirm(file); setFile(null); setError(""); }
    catch { setError("文件尚未导入，请检查连接、目录权限和文件内容后重试。"); }
    finally { setBusy(false); }
  };
  return <>
    {!file && error ? <p role="alert">{error}</p> : null}
    <Dialog open={file !== null} title="确认导入文件" onOpenChange={(open) => { if (!open && !busy) setFile(null); }}>
      <h2>确认导入文件</h2><p>{file?.name}</p><p>目标：{target}</p>
      <p>确认后交给现有文件接口处理；目录权限、重名和内容检查仍以服务端结果为准。</p>
      {error ? <p role="alert">{error}</p> : null}
      <button type="button" disabled={busy} onClick={() => setFile(null)}>取消</button>
      <button type="button" disabled={busy || !file || !!validate?.(file)} data-diagnostic-action="上传" onClick={() => { void confirm(); }}>{busy ? "正在导入…" : "确认导入"}</button>
    </Dialog>
  </>;
}
