import { useState } from "react";
import { BrandMark, Dialog, Menu } from "@/ui/primitives";
import { getPlatformBridge } from "@/platform/runtime";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { useHostIdentity } from "./host-identity";
import { openConnectionPage } from "./app-pages";
import "./host-mark.css";

/**
 * The top left corner: which host this window works on, and whether it is
 * reachable. Opens a short menu: the current host, 连接详情 (the 连接 page),
 * 换一台主机 and 断开. In a browser it names the host it was opened from.
 * When one account can enter several hosts, this menu lists them.
 */
export function HostMark({ collapsed = false }: { readonly collapsed?: boolean }) {
  const identity = useHostIdentity();
  const connection = getPlatformBridge().connection;
  const [confirm, setConfirm] = useState<"disconnect" | "switch" | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const name = identity.label ?? "正在确认主机";
  const disconnect = () => {
    if (!connection) return;
    setBusy(true); setError("");
    void connection.disconnect().then(() => setConfirm(null), (failure: unknown) =>
      setError(failure instanceof Error && failure.message ? failure.message : "没有断开，请重试。")).finally(() => setBusy(false));
  };
  const target = identity.placement === "local" ? "这台电脑上的 OC" : identity.label ?? "这台主机";
  return <div className="oc-host-mark" data-collapsed={collapsed || undefined} data-tone={identity.tone}>
    <Menu label="主机" side="bottom" align="start" className="oc-host-mark__menu"
      header={<div className="oc-host-mark__header">
        <span className="oc-host-mark__heading">当前主机</span>
        <span className="oc-host-mark__current" data-tone={identity.tone}><i className="oc-host-mark__dot" aria-hidden /><strong>{name}</strong><small>{identity.status}</small></span>
        {connection ? null : <small className="oc-host-mark__note">浏览器里打开的就是这台主机。换主机请打开另一台主机的地址。</small>}
      </div>}
      items={connection ? [
        { id: "details", label: "连接详情", onSelect: openConnectionPage },
        { id: "switch", label: "换一台主机…", onSelect: () => setConfirm("switch") },
        { id: "disconnect", label: "断开", tone: "danger", onSelect: () => setConfirm("disconnect") },
      ] : []}
      trigger={<button type="button" className="oc-host-mark__trigger" aria-label={`${PRODUCT_NAME} · 主机 ${name} · ${identity.status}`} title={`${name} · ${identity.status}`}>
        <BrandMark />
        <span className="oc-host-mark__text">
          <strong>{PRODUCT_NAME}</strong>
          <small><i className="oc-host-mark__dot" aria-hidden /><span>{identity.tone === "ok" ? name : `${name} · ${identity.status}`}</span></small>
        </span>
        <i className="oc-host-mark__chevron" aria-hidden>⌄</i>
        {collapsed ? <i className="oc-host-mark__dot oc-host-mark__dot--corner" aria-hidden /> : null}
      </button>} />
    <Dialog open={confirm !== null} role="alertdialog" className="oc-host-mark__confirm"
      title={confirm === "switch" ? "换一台主机？" : `断开这台电脑与 ${target} 的连接？`}
      onOpenChange={(open) => { if (!open && !busy) { setConfirm(null); setError(""); } }}>
      <h2>{confirm === "switch" ? "换一台主机？" : `断开这台电脑与 ${target} 的连接？`}</h2>
      <p>{confirm === "switch" ? `会先断开这台电脑与 ${target} 的连接，然后选择另一台。` : identity.placement === "local"
        ? "这台电脑不再显示这台主机上的 OC。数据完整保留在这台电脑上，可以随时重新开始使用。"
        : `这台电脑不再连接 ${target}。`}{identity.placement === "local" ? "" : "那边的数据、其他设备和 Agent 都不受影响。"}</p>
      {error ? <p role="alert">{error}</p> : null}
      <div><button type="button" disabled={busy} onClick={() => setConfirm(null)}>取消</button>
        <button type="button" className={confirm === "switch" ? "primary" : "danger"} disabled={busy} data-diagnostic-action={confirm === "switch" ? "换一台主机" : "断开"} onClick={disconnect}>
          {busy ? "正在断开…" : confirm === "switch" ? "断开并选择" : "断开"}</button></div>
    </Dialog>
  </div>;
}
