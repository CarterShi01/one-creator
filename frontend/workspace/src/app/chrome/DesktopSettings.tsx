import { useEffect, useRef, useState } from "react";
import { getPlatformBridge } from "../../platform/runtime";
import type { DesktopStatus } from "../../platform/desktop";
import { Dialog } from "../../ui/primitives";
import { currentOperationId } from "../../platform/diagnostics";
import { requestConnectionEpoch } from "../../platform/request-context";

export function openDesktopSettings(): void {
  window.dispatchEvent(new CustomEvent("cockpit-desktop-settings-open", { detail: {
    operationId: currentOperationId(), epoch: requestConnectionEpoch(),
  } }));
}

export function DesktopSettings() {
  const desktop = getPlatformBridge().desktop;
  const [open, setOpen] = useState(false), [status, setStatus] = useState<DesktopStatus | null>(null);
  const [shortcut, setShortcut] = useState(""), [busy, setBusy] = useState(false), [error, setError] = useState("");
  const [install, setInstall] = useState(false);
  const opening = useRef<{ operationId: string | null; epoch: number | null }>({ operationId: null, epoch: null });
  useEffect(() => {
    if (!desktop) return;
    const show = (event: Event) => {
      const value: unknown = event instanceof CustomEvent ? event.detail : null;
      if (!value || typeof value !== "object" || !("operationId" in value) || !("epoch" in value)
        || !(value.operationId === null || typeof value.operationId === "string")
        || !(value.epoch === null || typeof value.epoch === "number" && Number.isSafeInteger(value.epoch) && value.epoch >= 0)) {
        setError("无法确认设置操作来源，请从应用菜单重试。"); setOpen(true); return;
      }
      opening.current = { operationId: value.operationId, epoch: value.epoch };
      setOpen(true);
    };
    window.addEventListener("cockpit-desktop-settings-open", show);
    const stop = desktop.observe(setStatus);
    return () => { window.removeEventListener("cockpit-desktop-settings-open", show); stop(); };
  }, [desktop]);
  useEffect(() => {
    if (!desktop || !open) return;
    let active = true;
    void desktop.state(opening.current.operationId, opening.current.epoch).then((value) => {
      if (!active) return;
      setStatus(value);
      setShortcut(value.shortcut.accelerator.replace("CommandOrControl", /Mac/.test(navigator.platform) ? "Cmd" : "Ctrl")
        .replace("Control", "Ctrl").replace("Command", "Cmd"));
    }, () => { if (active) setError("无法读取桌面设置，请重试。"); });
    return () => { active = false; };
  }, [desktop, open]);
  if (!desktop || !open) return null;
  const act = async (operation: () => Promise<DesktopStatus>) => {
    const operationId = currentOperationId(), epoch = requestConnectionEpoch();
    setBusy(true); setError("");
    try { setStatus(await operation()); }
    catch {
      setError("操作没有完成，请检查下面的提示或修改设置后重试。");
      try { setStatus(await desktop.state(operationId, epoch)); } catch { setError("桌面设置暂时无法读取，请稍后重试。"); }
    } finally { setBusy(false); }
  };
  const update = status?.updates;
  const phase = {
    unsupported: "当前运行方式不支持安装更新", idle: "尚未检查", checking: "正在检查更新…", available: "有新版本",
    current: "当前已是最新版本", downloading: "正在下载…", downloaded: "更新已下载，等待重启", error: "更新没有完成",
  } as const;
  return <Dialog open title="桌面设置" onOpenChange={(value) => { if (!value && !busy) setOpen(false); }} className="oc-desktop-settings">
    <header><h2>桌面设置</h2><button type="button" disabled={busy} onClick={() => setOpen(false)}>关闭</button></header>
    {!status ? <p role="status">正在读取桌面设置…</p> : <>
      <section><h3>系统通知</h3><p>仅在 OC 不在前台时提示需要处理的未读消息，不显示正文；点击直达对应消息。</p>
        <label><input type="checkbox" checked={status.notifications.enabled} disabled={busy || !status.notifications.supported}
          onChange={(event) => { const enabled = event.target.checked; void act(() => desktop.configure({ notifications: enabled })); }} />启用系统通知</label>
        {!status.notifications.supported ? <p role="status">当前系统不支持桌面通知。</p> : null}
        <button type="button" disabled={busy || !status.notifications.supported || !status.notifications.enabled} onClick={() => {
          setError(""); void desktop.notify().then((value) => { if (!value.shown) setError("系统通知未能提交，请检查系统设置。"); },
            () => setError("测试通知没有完成，请检查系统设置。"));
        }}>发送测试通知</button>
        {status.notifications.error ? <p role="alert">{status.notifications.error}</p> : null}
        <p>关闭窗口时可选择留在后台接收通知；完全退出后不再接收。</p>
      </section>
      <section><h3>全局唤起</h3><form onSubmit={(event) => { event.preventDefault(); void act(() => desktop.configure({ shortcut })); }}>
        <label>唤起快捷键<input value={shortcut} maxLength={80} onChange={(event) => setShortcut(event.target.value)} placeholder={/Mac/.test(navigator.platform) ? "Cmd+Shift+Space" : "Ctrl+Shift+Space"} /></label>
        <button type="submit" disabled={busy || !shortcut.trim()}>保存快捷键</button>
      </form><p role="status">{status.shortcut.registered ? "快捷键已生效。" : "快捷键尚未注册。"}</p>
        {status.shortcut.error ? <p role="alert">{status.shortcut.error}</p> : null}
      </section>
      <section><h3>应用更新</h3><p role="status">{update ? phase[update.phase] : "正在读取…"}{update?.version ? ` · ${update.version}` : ""}</p>
        {update?.percent !== null && update?.percent !== undefined ? <progress aria-label="更新下载进度" value={update.percent} max={100} /> : null}
        <button type="button" disabled={busy || !update?.supported || ["checking", "downloading"].includes(update.phase)}
          onClick={() => { void act(() => desktop.checkUpdate()); }}>检查更新</button>
        {update?.phase === "available" ? <button type="button" disabled={busy} onClick={() => { void act(() => desktop.downloadUpdate()); }}>下载更新</button> : null}
        {update?.phase === "downloaded" ? <p>安装包已完成发布描述签名、文件大小和 SHA-256 校验；平台签名状态符合当前发布通道要求。</p> : null}
        {update?.phase === "downloaded" ? <button type="button" disabled={busy} onClick={() => setInstall(true)}>重启并安装</button> : null}
        {update?.error ? <p role="alert">{update.error}</p> : null}
        <p>只连接官方 HTTPS 更新站，不向其发送你的 OC 登录凭据。</p>
      </section>
      {status.storageError ? <p role="alert">{status.storageError}</p> : null}
    </>}
    {error ? <p role="alert">{error}</p> : null}
    <Dialog open={install} title="确认安装更新" role="alertdialog" onOpenChange={(value) => { if (!busy) setInstall(value); }}>
      <p>保存当前工作并重启安装更新？本机 OC 如需停止，会先按已有流程安全停止；项目、账号和连接设置都会保留。</p>
      {error ? <p role="alert">{error}</p> : null}
      <button type="button" disabled={busy} onClick={() => setInstall(false)}>取消</button>
      <button type="button" disabled={busy} data-diagnostic-action="重启并安装" onClick={() => { void act(() => desktop.installUpdate()); }}>确认重启并安装</button>
    </Dialog>
  </Dialog>;
}
