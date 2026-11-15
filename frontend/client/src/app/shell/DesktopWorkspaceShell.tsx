import { useEffect, useState } from "react";
import type { WorkspaceShellProps } from "@frontend/workspace";
import { DESKTOP_PROJECT_DIRECTORY_NODE, selectContextNavCollapsed, usePreferences, useWorkspaceUi } from "@/state";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { activeNavigationPath, type DomainId } from "@/app/navigation/navigation.model";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { AttentionBell } from "@/app/chrome/AttentionBell";
import { QueryCacheStatus } from "@/app/chrome/QueryCacheStatus";
import { openDesktopSettings } from "@/app/chrome/DesktopSettings";
import { openDiagnostics } from "@/app/chrome/DiagnosticsPanel";
import { executeCommand } from "@/app/commands";
import { useCommandPaletteOpen } from "@/app/workspace/commands";
import { handbookLink } from "@/app/handbook";
import { SurfaceWorkspace } from "@/app/workspace/SurfaceWorkspace";
import { WorkspaceLink, navigateWorkspace } from "@/app/workspace/workspace-route";
import { getPlatformBridge } from "@/platform/runtime";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { BrandMark } from "@/ui/primitives";
import { NavigationIcon } from "@/ui/enterprise";
import { nativeHost } from "../../native";
import "./desktop-workspace-shell.css";

export function DesktopWorkspaceShell({ principal, onLogout, controller }: WorkspaceShellProps) {
  const { surface, active, branches, enabledComponents, online } = controller;
  const collapsed = usePreferences(selectContextNavCollapsed);
  const setCollapsed = usePreferences((state) => state.setContextNavCollapsed);
  const paletteOpen = useCommandPaletteOpen();
  const diagnostics = getPlatformBridge().diagnostics;
  const [expandedDomain, setExpandedDomain] = useState<DomainId | undefined>(active);
  const expandedNodes = useWorkspaceUi((state) => state.expandedNodeIds);
  const setNodeExpanded = useWorkspaceUi((state) => state.setNodeExpanded);
  const branch = branches.find((item) => item.id === active);
  const localPath = branch ? activeNavigationPath(branch, surface.surfaceId) : [];
  const path = branch ? [branch, ...localPath] : [];
  const activeNavigationVisible = !collapsed && expandedDomain === active
    && localPath.slice(0, -1).every((node) => expandedNodes.has(`navigation:${active}:${node.id}`));
  const hasProjectDirectory = surface.surfaceId.startsWith("projects.") && enabledComponents.has("projects");
  const directoryOpen = expandedNodes.has(DESKTOP_PROJECT_DIRECTORY_NODE);
  const handbook = handbookLink(surface.surfaceId, surface.route);
  // Only the native client has its own connection screen; elsewhere these controls would be inert.
  const connectionSettings = getPlatformBridge().capabilities.connectionSettings;
  useEffect(() => { setExpandedDomain(active); }, [active, surface.surfaceId]);
  const email = principal.principal?.identity?.email ?? "";
  const accountName = principal.principal?.identity?.display_name || email || (principal.bypass ? "本地预览" : "本机账户");
  return <div className="oc-desktop-workspace" data-workspace-shell="desktop" data-platform={nativeHost(window)?.platform} data-sidebar-collapsed={collapsed} data-active-navigation-visible={activeNavigationVisible}>
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <aside className="oc-desktop-workspace__sidebar" data-desktop-sidebar aria-label="Workspace 导航与账户">
      <header className="oc-desktop-workspace__identity" title={PRODUCT_NAME}><BrandMark /><strong>{PRODUCT_NAME}</strong></header>
      <ApplicationNavigation active={active} currentSurfaceId={surface.surfaceId} branches={branches} collapsed={collapsed}
        version="" buildRevision="" presentation="desktop" onNavigate={navigateWorkspace} expandedDomain={expandedDomain} onExpandDomain={setExpandedDomain} />
      <footer className="oc-desktop-workspace__footer">
        <div className="oc-desktop-workspace__utilities">
          {connectionSettings ? <button type="button" title="连接设置" onClick={() => { void getPlatformBridge().openConnection(); }}><NavigationIcon name="connection" /><span>连接设置</span></button> : null}
          <a href={handbook.href} title="帮助与文档" aria-label="帮助与文档"><NavigationIcon name="help" />{connectionSettings ? null : <span>帮助与文档</span>}</a>
        </div>
      </footer>
    </aside>
    <div className="oc-desktop-workspace__work">
      <header className="oc-desktop-workspace__header" data-desktop-header>
        <button type="button" className="oc-desktop-workspace__collapse" data-desktop-collapse aria-label={collapsed ? "展开侧栏" : "收起侧栏"} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2" /><path d="M7 4v12" /></svg>
        </button>
        {hasProjectDirectory ? <button type="button" className="oc-desktop-workspace__directory" data-desktop-project-directory-trigger aria-expanded={directoryOpen} aria-controls="project-directory-panel" onClick={() => setNodeExpanded(DESKTOP_PROJECT_DIRECTORY_NODE, !directoryOpen)}>
          项目目录<span aria-hidden="true">{directoryOpen ? "‹" : "›"}</span>
        </button> : null}
        <nav aria-label="工作面路径" className="oc-desktop-workspace__breadcrumb">
          {path.map((node, index) => <span key={node.id}>{index ? <i aria-hidden="true">/</i> : null}{index === path.length - 1 ? <strong aria-current="page">{node.label}</strong> : <WorkspaceLink href={node.href}>{node.label}</WorkspaceLink>}</span>)}
        </nav>
        <button type="button" className="oc-desktop-workspace__jump" data-desktop-command-trigger aria-haspopup="dialog" aria-expanded={paletteOpen} onClick={() => { void executeCommand("app.palette", "button"); }}>
          前往<kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K"}</kbd>
        </button>
        {getPlatformBridge().capabilities.windows ? <button type="button" onClick={() => { void executeCommand("app.new-window", "button"); }} aria-label="在新窗口打开">新窗口</button> : null}
        <AttentionBell onNavigate={navigateWorkspace} />
        {/* Once the person is in, their account lives at the top right. */}
        <div className="oc-desktop-workspace__account" data-desktop-account>
          <AccountMenu email={email} displayName={accountName} onManage={() => { void getPlatformBridge().openAccount(); }}
            onDiagnostics={diagnostics ? openDiagnostics : undefined}
            onDesktopSettings={getPlatformBridge().desktop ? openDesktopSettings : undefined}
            managementLabel="账户与设置" handbookHref={handbook.href} onLogout={onLogout} />
        </div>
      </header>
      <QueryCacheStatus />
      {!online ? <div className="oc-desktop-workspace__offline" role="status">当前离线，可继续查看上次读取的内容，写入不会提交。{connectionSettings ? <button type="button" onClick={() => { void getPlatformBridge().openConnection(); }}>检查连接</button> : null}</div> : null}
      <div id="oc-next-workspace" className="oc-desktop-workspace__canvas" data-desktop-canvas tabIndex={-1}>
        <SurfaceWorkspace route={surface.route} active={active} enabledComponents={enabledComponents} />
      </div>
    </div>
  </div>;
}
