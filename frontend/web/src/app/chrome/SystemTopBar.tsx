import { BrandMark } from "@/ui/primitives";
import { NavigationIcon } from "@/ui/enterprise";
import { PRODUCT_NAME, WORKSPACE_HOME_PATH } from "@/platform/product-entry";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { AttentionBell } from "@/app/chrome/AttentionBell";
import { SyncStatus } from "@/app/chrome/QueryCacheStatus";
import { navigateWorkspace } from "@/app/workspace/workspace-route";
import { officialAccountHref, useOfficialOrigin } from "@/app/chrome/official-links";
import { executeCommand } from "@/app/commands";
import "./system-top-bar.css";

export function SystemTopBar({ navigationExpanded, accountEmail, accountName, handbookHref, onToggleNavigation, onLogout }: {
  readonly navigationExpanded: boolean;
  /** Shown by SyncStatus, which reads the connection state itself. */
  readonly online: boolean;
  readonly accountEmail: string;
  readonly accountName: string;
  readonly handbookHref: string;
  readonly onToggleNavigation: () => void;
  readonly onLogout: () => void;
}) {
  const officialOrigin = useOfficialOrigin();
  return <header className="oc-system-top-bar">
    <a className="oc-system-top-bar__brand" href={WORKSPACE_HOME_PATH} aria-label={`${PRODUCT_NAME} 首页`} title="回到项目">
      <BrandMark /><strong>{PRODUCT_NAME}</strong>
    </a>
    <button className="oc-system-top-bar__navigation-toggle" type="button" aria-label={navigationExpanded ? "收起业务导航" : "展开业务导航"} aria-expanded={navigationExpanded} onClick={onToggleNavigation}><NavigationIcon name="menu" /></button>
    <span className="oc-system-top-bar__spacer" />
    <SyncStatus />
    <button type="button" onClick={() => { void executeCommand("app.palette", "button"); }}>查找命令与内容</button>
    <AttentionBell onNavigate={navigateWorkspace} />
    <AccountMenu email={accountEmail || accountName} managementHref={officialAccountHref(officialOrigin)} managementLabel="账户与设置" productSiteHref={officialOrigin} handbookHref={handbookHref} onLogout={onLogout} />
  </header>;
}
