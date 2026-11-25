import { NavigationIcon } from "@/ui/enterprise";
import { PAGE_SUMMARY_SLOT } from "@/ui";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { AttentionBell } from "@/app/chrome/AttentionBell";
import { HostMark } from "@/app/chrome/HostMark";
import { useHostIdentity } from "@/app/chrome/host-identity";
import { SyncStatus } from "@/app/chrome/QueryCacheStatus";
import { WorkspaceLink, navigateWorkspace } from "@/app/workspace/workspace-route";
import { officialAccountHref, useOfficialOrigin } from "@/app/chrome/official-links";
import { executeCommand } from "@/app/commands";
import type { NavigationNode } from "@/app/navigation/navigation.model";
import "./system-top-bar.css";

/**
 * The browser's top bar. Left: the host this page belongs to (its address).
 * Then module / page and the page's one-line summary. Right: the person only.
 */
export function SystemTopBar({ navigationExpanded, accountEmail, accountName, path, onToggleNavigation, onLogout }: {
  readonly navigationExpanded: boolean;
  /** Shown by SyncStatus, which reads the connection state itself. */
  readonly online: boolean;
  readonly accountEmail: string;
  readonly accountName: string;
  readonly handbookHref: string;
  readonly path: readonly NavigationNode[];
  readonly onToggleNavigation: () => void;
  readonly onLogout: () => void;
}) {
  const officialOrigin = useOfficialOrigin();
  const host = useHostIdentity();
  return <header className="oc-system-top-bar">
    <div className="oc-system-top-bar__brand"><HostMark /></div>
    <button className="oc-system-top-bar__navigation-toggle" type="button" aria-label={navigationExpanded ? "收起业务导航" : "展开业务导航"} aria-expanded={navigationExpanded} onClick={onToggleNavigation}><NavigationIcon name="menu" /></button>
    <span className="oc-system-top-bar__page">
      <nav aria-label="工作面路径" className="oc-system-top-bar__breadcrumb">
        {path.map((node, index) => <span key={node.id}>{index ? <i aria-hidden="true">/</i> : null}{index === path.length - 1 ? <strong aria-current="page">{node.label}</strong> : <WorkspaceLink href={node.href}>{node.label}</WorkspaceLink>}</span>)}
      </nav>
      <span className="oc-system-top-bar__summary" id={PAGE_SUMMARY_SLOT} />
    </span>
    <SyncStatus />
    <button type="button" onClick={() => { void executeCommand("app.palette", "button"); }}>查找命令与内容</button>
    <AttentionBell onNavigate={navigateWorkspace} />
    <AccountMenu email={accountEmail || accountName} displayName={accountName} managementHref={officialAccountHref(officialOrigin)} hostLabel={host.label} onLogout={onLogout} />
  </header>;
}
