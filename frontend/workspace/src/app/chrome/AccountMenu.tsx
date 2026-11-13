import { useState } from "react";
import { Menu } from "../../ui/primitives";
import "./account-menu.css";

export function AccountMenu({
  email,
  managementHref,
  onManage,
  managementLabel,
  productSiteHref,
  handbookHref = "/handbook/",
  onLogout,
  onDiagnostics,
  onDesktopSettings,
  placement = "below",
  displayName,
}: {
  readonly email: string;
  readonly managementHref?: string;
  /** Native hosts open Account management through the platform bridge instead of a link. */
  readonly onManage?: () => void;
  readonly managementLabel?: string;
  /** Official product site; hidden when this OC server announces none. */
  readonly productSiteHref?: string | null;
  readonly handbookHref?: string;
  readonly onLogout: () => void;
  readonly onDiagnostics?: (() => void) | undefined;
  readonly onDesktopSettings?: (() => void) | undefined;
  readonly placement?: "below" | "above";
  readonly displayName?: string;
}) {
  const label = displayName?.trim() || email.trim() || "账户";
  const initial = label.trim().slice(0, 1).toUpperCase() || "A";
  const [open, setOpen] = useState(false);
  return <div className="oc-account-menu" data-open={open || undefined} data-placement={placement}>
    <Menu open={open} onOpenChange={setOpen} label="账户菜单" side={placement === "above" ? "top" : "bottom"}
      className="oc-account-menu__popover" header={<header><span>当前账户</span><strong>{email || label}</strong></header>}
      items={[
        ...(onManage && managementLabel ? [{ id: "manage", label: managementLabel, onSelect: onManage }]
          : managementHref && managementLabel ? [{ id: "manage", label: managementLabel, href: managementHref }] : []),
        ...(productSiteHref ? [{ id: "site", label: "官网", href: productSiteHref }] : []),
        { id: "help", label: "帮助与文档", href: handbookHref },
        ...(onDiagnostics ? [{ id: "diagnostics", label: "设置 · 诊断", onSelect: onDiagnostics }] : []),
        ...(onDesktopSettings ? [{ id: "desktop-settings", label: "桌面设置", onSelect: onDesktopSettings }] : []),
        { id: "logout", label: "退出登录", onSelect: onLogout },
      ]} trigger={<button className="oc-account-menu__trigger" type="button">
      <b aria-hidden="true">{initial}</b>
      <span><strong>{label}</strong>{email && email !== label ? <small>{email}</small> : null}<em className="oc-visually-hidden"> 账户菜单</em></span>
      <i aria-hidden="true">⌄</i>
    </button>} />
  </div>;
}
