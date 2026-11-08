import { BrandMark } from "@/ui/primitives";
import { NavigationIcon } from "@/ui/enterprise";
import { PRODUCT_NAME, PRODUCT_PROMISE, WORKSPACE_HOME_PATH, WORKSPACE_NAME } from "@/platform/product-entry";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { officialAccountHref, useOfficialOrigin } from "@/app/chrome/official-links";
import "./system-top-bar.css";

export function SystemTopBar({ navigationExpanded, online, accountEmail, accountName, handbookHref, onToggleNavigation, onLogout }: {
  readonly navigationExpanded: boolean;
  readonly online: boolean;
  readonly accountEmail: string;
  readonly accountName: string;
  readonly handbookHref: string;
  readonly onToggleNavigation: () => void;
  readonly onLogout: () => void;
}) {
  const officialOrigin = useOfficialOrigin();
  return <header className="oc-system-top-bar">
    <a className="oc-system-top-bar__brand" href={WORKSPACE_HOME_PATH} aria-label={`${PRODUCT_NAME} Workspace home`} title="Workspace home">
      <BrandMark /><span><strong>{PRODUCT_NAME}</strong><small>{WORKSPACE_NAME}</small></span>
    </a>
    <button className="oc-system-top-bar__navigation-toggle" type="button" aria-label={navigationExpanded ? "收起业务导航" : "展开业务导航"} aria-expanded={navigationExpanded} onClick={onToggleNavigation}><NavigationIcon name="menu" /></button>
    <p className="oc-system-top-bar__promise">{PRODUCT_PROMISE}</p>
    <div className="oc-system-top-bar__status" data-online={online || undefined}><NavigationIcon name="online" /><span>{online ? "已连接" : "离线"}</span></div>
    <AccountMenu email={accountEmail || accountName} managementHref={officialAccountHref(officialOrigin)} managementLabel="Account & settings" productSiteHref={officialOrigin} handbookHref={handbookHref} onLogout={onLogout} />
  </header>;
}
