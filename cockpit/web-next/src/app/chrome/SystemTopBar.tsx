import { NavigationIcon } from "@/ui/enterprise";
import { BrandMark } from "@/ui/primitives";
import { COCKPIT_HOME_PATH, CONSOLE_HOME_PATH, PRODUCT_NAME, PRODUCT_PROMISE } from "@/platform/product-entry";
import "./system-top-bar.css";

export function SystemTopBar({ navigationExpanded, online, accountKind, accountName, handbookHref, handbookTitle, onToggleNavigation, onLogout }: {
  readonly navigationExpanded: boolean;
  readonly online: boolean;
  readonly accountKind: string;
  readonly accountName: string;
  readonly handbookHref: string;
  readonly handbookTitle: string;
  readonly onToggleNavigation: () => void;
  readonly onLogout: () => void;
}) {
  return <header className="oc-system-top-bar">
    <a className="oc-system-top-bar__brand" href={COCKPIT_HOME_PATH} aria-label={`${PRODUCT_NAME} Cockpit home`} title="Cockpit home">
      <BrandMark /><span><strong>{PRODUCT_NAME}</strong><small>Cockpit</small></span>
    </a>
    <button className="oc-system-top-bar__navigation-toggle" type="button" aria-label={navigationExpanded ? "收起业务导航" : "展开业务导航"} aria-expanded={navigationExpanded} onClick={onToggleNavigation}><NavigationIcon name="menu" /></button>
    <p className="oc-system-top-bar__promise">{PRODUCT_PROMISE}</p>
    <div className="oc-system-top-bar__status" data-online={online || undefined}><NavigationIcon name="online" /><span>{online ? "已连接" : "离线"}</span></div>
    <a className="oc-system-top-bar__console" href={CONSOLE_HOME_PATH} title="Open Account, Plan, and Cockpit settings">Console <span aria-hidden="true">↗</span></a>
    <a className="oc-system-top-bar__handbook" href={handbookHref} target="_blank" rel="noreferrer" title={`打开使用手册：${handbookTitle}`} aria-label={`使用手册：${handbookTitle}`}><span aria-hidden>?</span><strong>使用手册</strong></a>
    <div className="oc-system-top-bar__account"><b aria-hidden="true">{accountName.trim().slice(0, 1).toUpperCase()}</b><span>{accountKind}</span><strong>{accountName}</strong></div>
    <button className="oc-system-top-bar__logout" type="button" onClick={onLogout} title="退出当前账号"><NavigationIcon name="logout" /><span>退出</span></button>
  </header>;
}
