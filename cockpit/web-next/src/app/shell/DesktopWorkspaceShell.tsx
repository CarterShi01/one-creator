import { useEffect, useState } from "react";
import type { PrincipalProbe } from "@/query";
import { selectContextNavCollapsed, usePreferences } from "@/state";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { activeNavigationPath } from "@/app/navigation/navigation.model";
import { AccountMenu } from "@/app/chrome/AccountMenu";
import { WorkspaceCommandPalette } from "@/app/chrome/WorkspaceCommandPalette";
import { handbookLink } from "@/app/handbook";
import { SurfaceWorkspace } from "@/app/workspace/SurfaceWorkspace";
import { WorkspaceLink, navigateWorkspace } from "@/app/workspace/workspace-route";
import type { useWorkspaceController } from "@/app/workspace/useWorkspaceController";
import { DESKTOP_ACCOUNT_HREF, DESKTOP_CONNECTION_HREF } from "@/platform/presentation";
import { PRODUCT_NAME } from "@/platform/product-entry";
import "./desktop-workspace-shell.css";

export function DesktopWorkspaceShell({ principal, onLogout, controller }: {
  readonly principal: PrincipalProbe;
  readonly onLogout: () => void;
  readonly controller: ReturnType<typeof useWorkspaceController>;
}) {
  const { surface, active, branches, enabledComponents, online } = controller;
  const collapsed = usePreferences(selectContextNavCollapsed);
  const setCollapsed = usePreferences((state) => state.setContextNavCollapsed);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const branch = branches.find((item) => item.id === active);
  const path = branch ? [branch, ...activeNavigationPath(branch, surface.surfaceId)] : [];
  const handbook = handbookLink(surface.surfaceId, surface.route);
  useEffect(() => {
    const keydown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k" && !event.altKey && !event.isComposing) {
        event.preventDefault(); setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, []);
  const email = principal.principal?.identity?.email ?? "";
  const accountName = principal.principal?.identity?.display_name || email || (principal.bypass ? "Local preview" : "Local account");
  return <div className="oc-desktop-workspace" data-workspace-shell="desktop" data-sidebar-collapsed={collapsed}>
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <aside className="oc-desktop-workspace__sidebar" data-desktop-sidebar aria-label="Workspace 导航与账户">
      <header className="oc-desktop-workspace__identity" title={PRODUCT_NAME}><span aria-hidden="true">OC</span><strong>Workspace</strong></header>
      <ApplicationNavigation active={active} currentSurfaceId={surface.surfaceId} branches={branches} collapsed={collapsed}
        version="" buildRevision="" presentation="desktop" onNavigate={navigateWorkspace} />
      <footer className="oc-desktop-workspace__footer" data-desktop-account>
        <a href={DESKTOP_CONNECTION_HREF} target="_blank" rel="noopener noreferrer" title="连接设置"><span aria-hidden="true">⛭</span><span>连接设置</span></a>
        <a href={handbook.href} title="帮助与文档"><span aria-hidden="true">?</span><span>帮助与文档</span></a>
        <AccountMenu email={email} displayName={accountName} placement="above" managementHref={DESKTOP_ACCOUNT_HREF}
          managementLabel="Account & settings" handbookHref={handbook.href} onLogout={onLogout} />
      </footer>
    </aside>
    <div className="oc-desktop-workspace__work">
      <header className="oc-desktop-workspace__header" data-desktop-header>
        <button type="button" className="oc-desktop-workspace__collapse" data-desktop-collapse aria-label={collapsed ? "展开侧栏" : "收起侧栏"} aria-expanded={!collapsed} onClick={() => setCollapsed(!collapsed)}>
          <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true"><rect x="2.5" y="3.5" width="15" height="13" rx="2" /><path d="M7 4v12" /></svg>
        </button>
        <nav aria-label="工作面路径" className="oc-desktop-workspace__breadcrumb">
          <span>Workspace</span>{path.map((node, index) => <span key={node.id}><i aria-hidden="true">/</i>{index === path.length - 1 ? <strong aria-current="page">{node.label}</strong> : <WorkspaceLink href={node.href}>{node.label}</WorkspaceLink>}</span>)}
        </nav>
        <button type="button" className="oc-desktop-workspace__jump" data-desktop-command-trigger aria-haspopup="dialog" aria-expanded={paletteOpen} onClick={() => setPaletteOpen(true)}>
          前往<kbd>{/Mac|iPhone|iPad/.test(navigator.platform) ? "⌘ K" : "Ctrl K"}</kbd>
        </button>
      </header>
      {!online ? <div className="oc-desktop-workspace__offline" role="status">当前离线；读取与写入不会被显示为成功。<a href={DESKTOP_CONNECTION_HREF} target="_blank" rel="noopener noreferrer">检查连接</a></div> : null}
      <div id="oc-next-workspace" className="oc-desktop-workspace__canvas" data-desktop-canvas tabIndex={-1}>
        <SurfaceWorkspace route={surface.route} active={active} enabledComponents={enabledComponents} />
      </div>
    </div>
    {paletteOpen ? <WorkspaceCommandPalette branches={branches} onClose={() => setPaletteOpen(false)} /> : null}
  </div>;
}
