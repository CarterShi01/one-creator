import { useEffect, useState, type ReactNode } from "react";
import { getPlatformBridge } from "@/platform/runtime";
import type { DiagnosticSnapshot } from "@/platform/diagnostics";
import { Dialog } from "../../ui/primitives";
import "./diagnostics-panel.css";

export function openDiagnostics(): void {
  window.dispatchEvent(new Event("cockpit-diagnostics-open"));
}

export function DiagnosticsSettings({ children }: { readonly children: ReactNode }) {
  const bridge = getPlatformBridge().diagnostics;
  const [open, setOpen] = useState(false);
  useEffect(() => {
    if (!bridge) return;
    const show = () => setOpen(true);
    const stop = bridge.onOpen?.(show);
    window.addEventListener("cockpit-diagnostics-open", show);
    return () => { stop?.(); window.removeEventListener("cockpit-diagnostics-open", show); };
  }, [bridge]);
  return <>{children}{open && bridge ? <DiagnosticsPanel onClose={() => setOpen(false)} /> : null}</>;
}

export function DiagnosticsPanel({ onClose }: { readonly onClose: () => void }) {
  const bridge = getPlatformBridge().diagnostics;
  const [snapshot, setSnapshot] = useState<DiagnosticSnapshot | null>(null);
  const [operationId, setOperationId] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [confirmClear, setConfirmClear] = useState(false);
  const act = async (action: () => Promise<DiagnosticSnapshot | void>) => {
    setBusy(true); setError("");
    try { const result = await action(); if (result) setSnapshot(result); }
    catch { setError("诊断操作没有完成，请检查数据目录权限或重试。"); }
    finally { setBusy(false); }
  };
  useEffect(() => {
    if (bridge) void act(() => bridge.read());
  }, [bridge]);
  return <Dialog open title="设置 › 诊断" className="oc-diagnostics" aria-labelledby="oc-diagnostics-title"
    onOpenChange={(open) => { if (!open && !busy) onClose(); }}>
    <header><h2 id="oc-diagnostics-title">设置 › 诊断</h2><button type="button" onClick={onClose}>关闭</button></header>
    <p>日志只保存在本机，不含输入文字、文件内容或凭证，不会自动上传。最多保留 7 天或 20 MB。</p>
    <fieldset disabled={busy || !bridge}>
      <label><input type="checkbox" checked={snapshot?.enabled ?? true} onChange={(event) => { if (bridge) void act(() => bridge.setEnabled(event.target.checked)); }} />记录操作日志</label>
      <form onSubmit={(event) => { event.preventDefault(); if (bridge) void act(() => bridge.read(operationId.trim() || null)); }}>
        <label>操作号<input aria-label="按操作号筛选" value={operationId} onChange={(event) => setOperationId(event.target.value)} placeholder="留空显示最近 500 条" /></label>
        <button type="submit">刷新日志</button>
      </form>
      <button type="button" data-diagnostic-action="导出诊断日志" onClick={() => { if (bridge) void act(async () => { await bridge.export(); }); }}>导出诊断日志</button>
      <button type="button" data-diagnostic-action="清空日志" onClick={() => setConfirmClear(true)}>清空日志</button>
    </fieldset>
    {error || snapshot?.error ? <p role="alert">{error || snapshot?.error}</p> : null}
    <pre role="region" tabIndex={0} aria-label="只读操作日志" aria-busy={busy}>{snapshot?.records.map((record) => JSON.stringify(record)).join("\n") || "暂无日志。"}</pre>
    <Dialog open={confirmClear} title="确认清空日志" role="alertdialog" onOpenChange={(open) => { if (!busy) setConfirmClear(open); }}>
      <p>清空本机全部诊断日志？此操作无法撤销。</p>
      <button type="button" disabled={busy} onClick={() => setConfirmClear(false)}>取消</button>
      <button type="button" disabled={busy} onClick={() => { if (bridge) void act(async () => { const result = await bridge.clear(); setConfirmClear(false); return result; }); }}>确认清空</button>
    </Dialog>
  </Dialog>;
}
