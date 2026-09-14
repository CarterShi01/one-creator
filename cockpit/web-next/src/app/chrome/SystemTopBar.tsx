import { NavigationIcon } from "@/ui/enterprise";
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
    <a className="oc-system-top-bar__brand" href="/" aria-label="One Creator 首页"><span>OC</span><strong>One Creator</strong></a>
    <button className="oc-system-top-bar__navigation-toggle" type="button" aria-label={navigationExpanded ? "收起业务导航" : "展开业务导航"} aria-expanded={navigationExpanded} onClick={onToggleNavigation}><NavigationIcon name="menu" /></button>
    <span className="oc-system-top-bar__product">Cockpit Next</span>
    <div className="oc-system-top-bar__status" data-online={online || undefined}><NavigationIcon name="online" /><span>{online ? "已连接" : "离线"}</span></div>
    <a className="oc-system-top-bar__handbook" href={handbookHref} target="_blank" rel="noreferrer" title={`打开使用手册：${handbookTitle}`} aria-label={`使用手册：${handbookTitle}`}><span aria-hidden>?</span><strong>使用手册</strong></a>
    <div className="oc-system-top-bar__account"><NavigationIcon name="account" /><span>{accountKind}</span><strong>{accountName}</strong></div>
    <button className="oc-system-top-bar__logout" type="button" onClick={onLogout} title="退出当前账号"><NavigationIcon name="logout" /><span>退出</span></button>
  </header>;
}
