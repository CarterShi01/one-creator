import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Dialog, Menu } from "../../ui/primitives";
import { systemQueries } from "@/query";
import { navigateWorkspace } from "@/app/workspace/workspace-route";
import "./account-menu.css";

const ROLE_LABELS: Record<string, string> = { owner: "这台主机的所有者", admin: "这台主机的管理员", member: "这台主机的成员", auditor: "这台主机的审计员" };

/**
 * The top right corner: only the person. Who they are, their role on this host,
 * their OC account (which lives on the official site) and signing this computer
 * out. This application's settings live at the bottom left, the host in the
 * sidebar and the connection at the top left.
 */
export function AccountMenu({
  email,
  managementHref,
  onManage,
  onLogout,
  hostLabel,
  placement = "below",
  displayName,
}: {
  readonly email: string;
  readonly managementHref?: string;
  /** Native hosts open the OC account through the platform bridge instead of a link. */
  readonly onManage?: () => void;
  readonly onLogout: () => void;
  /** The host this computer signs out of, as the person knows it (host name or 这台电脑). */
  readonly hostLabel?: string | null;
  readonly placement?: "below" | "above";
  readonly displayName?: string;
}) {
  const label = displayName?.trim() || email.trim() || "账户";
  const initial = label.trim().slice(0, 1).toUpperCase() || "A";
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  // Read only while the menu is open: the role is shown there, and no page pays for it otherwise.
  const role = useQuery({ ...systemQueries.myAccess(), enabled: open }).data?.tenant_role;
  const target = hostLabel || "这台主机";
  return <div className="oc-account-menu" data-open={open || undefined} data-placement={placement}>
    <Menu open={open} onOpenChange={setOpen} label="账户菜单" side={placement === "above" ? "top" : "bottom"}
      className="oc-account-menu__popover" header={<header>
        <strong>{label}</strong>
        {email && email !== label ? <span>{email}</span> : null}
        {role && ROLE_LABELS[role] ? <span data-account-role={role}>{ROLE_LABELS[role]}</span> : null}
      </header>}
      items={[
        { id: "user-center", label: "用户中心", detail: "分享往来、账号信息与绑定", onSelect: () => navigateWorkspace("/cockpit?v=user&user_view=account") },
        ...(onManage ? [{ id: "account", label: "OC 账户 ↗", detail: "在浏览器中打开", onSelect: onManage }]
          : managementHref ? [{ id: "account", label: "OC 账户 ↗", detail: "在浏览器中打开", href: managementHref }] : []),
        { id: "logout", label: "退出登录", separated: true, onSelect: () => setConfirming(true) },
      ]} trigger={<button className="oc-account-menu__trigger" type="button">
      <b aria-hidden="true">{initial}</b>
      <span><strong>{label}</strong>{email && email !== label ? <small>{email}</small> : null}<em className="oc-visually-hidden"> 账户菜单</em></span>
      <i aria-hidden="true">⌄</i>
    </button>} />
    <Dialog open={confirming} role="alertdialog" title="在这台电脑上退出登录？" className="oc-account-menu__confirm"
      onOpenChange={(value) => { if (!value) setConfirming(false); }}>
      <h2>在这台电脑上退出登录？</h2>
      <p>这台电脑将不能再访问 {target}，下次使用需要重新在浏览器里确认。</p>
      <p>你的 OC 账户、其他设备和所有数据都不受影响。</p>
      <div>
        <button type="button" onClick={() => setConfirming(false)}>取消</button>
        <button type="button" className="primary" data-diagnostic-action="退出登录" onClick={() => { setConfirming(false); onLogout(); }}>退出登录</button>
      </div>
    </Dialog>
  </div>;
}
