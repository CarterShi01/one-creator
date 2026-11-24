import { useEffect, useState } from "react";
import type { WorkspaceShellProps } from "@frontend/workspace";
import { selectContextNavCollapsed, usePreferences, useWorkspaceUi } from "@/state";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { activeNavigationPath, breadcrumbFor, type DomainId } from "@/app/navigation/navigation.model";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { AppCorner } from "@/app/chrome/AppCorner";
import { AttentionBell } from "@/app/chrome/AttentionBell";
import { HostMark } from "@/app/chrome/HostMark";
import { useHostIdentity } from "@/app/chrome/host-identity";
import { openConnectionPage } from "@/app/chrome/app-pages";
import { QueryCacheStatus, SyncStatus } from "@/app/chrome/QueryCacheStatus";
import { executeCommand } from "@/app/commands";
import { useCommandPaletteOpen } from "@/app/workspace/commands";
import { handbookLink } from "@/app/handbook";
import { SurfaceWorkspace } from "@/app/workspace/SurfaceWorkspace";
import { WorkspaceLink, navigateWorkspace } from "@/app/workspace/workspace-route";
import { getPlatformBridge } from "@/platform/runtime";
import { PAGE_SUMMARY_SLOT } from "@/ui";
import { nativeHost } from "../../native";
import "./desktop-workspace-shell.css";

/**
 * The installed application's window. Three corners, one object each: the top
 * left names the host this window works on (and opens 连接), the bottom left is
 * this application (应用设置, 帮助), the top right is the person. The sidebar's
 * sixth module, 主机, is the host itself.
 */
export function DesktopWorkspaceShell({ principal, onLogout, controller }: WorkspaceShellProps) {
  const { surface, active, branches, online } = controller;
  const collapsed = usePreferences(selectContextNavCollapsed);
  const setCollapsed = usePreferences((state) => state.setContextNavCollapsed);
  const paletteOpen = useCommandPaletteOpen();
  const host = useHostIdentity();
  const [expandedDomain, setExpandedDomain] = useState<DomainId | undefined>(active ?? undefined);
  const expandedNodes = useWorkspaceUi((state) => state.expandedNodeIds);
  const branch = active ? branches.find((item) => item.id === active) : undefined;
  const localPath = branch ? activeNavigationPath(branch, surface.surfaceId) : [];
  const path = breadcrumbFor(branches, active, surface.surfaceId);
  const activeNavigationVisible = !collapsed && Boolean(active) && expandedDomain === active
    && localPath.slice(0, -1).every((node) => expandedNodes.has(`navigation:${active}:${node.id}`));
  const handbook = handbookLink(surface.surfaceId, surface.route);
  const connectionPage = getPlatformBridge().connection !== null;
  useEffect(() => { if (active) setExpandedDomain(active); }, [active, surface.surfaceId]);
  const email = principal.principal?.identity?.email ?? "";
  const accountName = principal.principal?.identity?.display_name || email || (principal.bypass ? "本地预览" : "本机账户");
  return <div className="oc-desktop-workspace" data-workspace-shell="desktop" data-platform={nativeHost(window)?.platform} data-sidebar-collapsed={collapsed} data-active-navigation-visible={activeNavigationVisible}>
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <aside className="oc-desktop-workspace__sidebar" data-desktop-sidebar aria-label="主机、导航与应用">
      <header className="oc-desktop-workspace__identity" data-desktop-host><HostMark collapsed={collapsed} /></header>
      <ApplicationNavigation active={active} currentSurfaceId={surface.surfaceId} branches={branches} collapsed={collapsed}
        version="" buildRevision="" presentation="desktop" onNavigate={navigateWorkspace} expandedDomain={expandedDomain} onExpandDomain={setExpandedDomain} />
      <footer className="oc-desktop-workspace__footer" data-desktop-app-corner>
        <AppCorner handbookHref={handbook.href} current={surface.surfaceId === "app.settings"} collapsed={collapsed} />
      </footer>
    </aside>
    <div className="oc-desktop-workspace__work">
      <header className="oc-desktop-workspace__header" data-desktop-header>
        <button type="button" className="oc-desktop-workspace__collapse" data-desktop-collapse aria-label={collapsed ? "展开侧栏" : "收起侧栏"} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2" /><path d="M7 4v12" /></svg>
        </button>
        <nav aria-label="工作面路径" className="oc-desktop-workspace__breadcrumb">
          {path.map((node, index) => <span key={node.id}>{index ? <i aria-hidden="true">/</i> : null}{index === path.length - 1 ? <strong aria-current="page">{node.label}</strong> : <WorkspaceLink href={node.href}>{node.label}</WorkspaceLink>}</span>)}
        </nav>
        {/* The page's one-line summary lands here (the page itself has no title row). */}
        <span className="oc-desktop-workspace__summary" id={PAGE_SUMMARY_SLOT} />
        <span className="oc-desktop-workspace__sync"><SyncStatus /></span>
        <button type="button" className="oc-desktop-workspace__jump" data-desktop-command-trigger aria-haspopup="dialog" aria-expanded={paletteOpen} onClick={() => { void executeCommand("app.palette", "button"); }}>
          前往<kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K"}</kbd>
        </button>
        {getPlatformBridge().capabilities.windows ? <button type="button" onClick={() => { void executeCommand("app.new-window", "button"); }} aria-label="在新窗口打开">新窗口</button> : null}
        <AttentionBell onNavigate={navigateWorkspace} />
        {/* The top right is the person only. */}
        <div className="oc-desktop-workspace__account" data-desktop-account>
          <AccountMenu email={email} displayName={accountName} onManage={() => { void getPlatformBridge().openAccount(); }}
            hostLabel={host.label} onLogout={onLogout} />
        </div>
      </header>
      <QueryCacheStatus />
      {!online ? <div className="oc-desktop-workspace__offline" role="status">{host.label ? `${host.label} 暂时连不上` : "当前离线"}，可继续查看上次读取的内容，写入不会提交。{connectionPage ? <button type="button" onClick={openConnectionPage}>检查连接</button> : null}</div> : null}
      <div id="oc-next-workspace" className="oc-desktop-workspace__canvas" data-desktop-canvas tabIndex={-1}>
        <SurfaceWorkspace route={surface.route} active={active} />
      </div>
    </div>
  </div>;
}
