import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { WorkspaceApplication, type WorkspaceShellProps } from "@frontend/workspace";
import { F0ContextShell } from "@/floorplans";
import { selectContextNavCollapsed, usePreferences } from "@/state";
import { SystemTopBar } from "../chrome/SystemTopBar";
import { handbookLink } from "@/app/handbook";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { type DomainId, type NavigationBranch } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { readCompatibilityReturn } from "../../mobile-next/mobile-compat";
import { SurfaceWorkspace } from "@/app/workspace/SurfaceWorkspace";
import { WorkspaceLink as AppLink, currentWorkspaceHref as currentHref, navigateWorkspace as navigate } from "@/app/workspace/workspace-route";

const appVersion = import.meta.env.VITE_APP_VERSION ?? "dev";
const buildRevision = import.meta.env.VITE_BUILD_REVISION ?? "local";
export { AdmissionGate } from "@frontend/workspace";

function MobileSheet({ label, onClose, children }: { readonly label: string; readonly onClose: () => void; readonly children: ReactNode }) {
  const panel = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const previous = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const root = panel.current; root?.querySelector<HTMLElement>("button, a, input")?.focus();
    const keydown = (event: KeyboardEvent) => {
      if (event.key === "Escape") { event.preventDefault(); onClose(); return; }
      if (event.key !== "Tab" || !root) return;
      const focusable = [...root.querySelectorAll<HTMLElement>("button:not([disabled]),a[href],input:not([disabled]),select:not([disabled])")];
      const first = focusable[0]; const last = focusable.at(-1); if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
      else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
    };
    const overflow = document.body.style.overflow; document.body.style.overflow = "hidden"; document.addEventListener("keydown", keydown);
    return () => { document.removeEventListener("keydown", keydown); document.body.style.overflow = overflow; previous?.focus(); };
  }, [onClose]);
  return <div className="oc-next-sheet-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><div ref={panel} className="oc-next-mobile-sheet" role="dialog" aria-modal="true" aria-label={label}>{children}</div></div>;
}

const PRIMARY_MOBILE_DOMAINS: readonly DomainId[] = ["today", "agent", "work"];

function MobileNavigation({ active, branches, moreOpen, onOpenMore, moreButtonRef }: { readonly active: DomainId; readonly branches: readonly NavigationBranch[]; readonly moreOpen: boolean; readonly onOpenMore: () => void; readonly moreButtonRef: RefObject<HTMLButtonElement | null> }) {
  // 消息 · Agent · 工作 on the bar; 项目, 团队 and 系统 live under 更多.
  const primary = branches.filter((item) => PRIMARY_MOBILE_DOMAINS.includes(item.id));
  return <nav className="oc-next-mobile-nav" aria-label="手机主要导航" style={{ gridTemplateColumns: `repeat(${primary.length + 1}, 1fr)` }}>
    {primary.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}><span>{item.label.slice(0, 1)}</span><small>{item.label}</small></AppLink>)}
    <button ref={moreButtonRef} type="button" aria-current={!PRIMARY_MOBILE_DOMAINS.includes(active) ? "page" : undefined} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onOpenMore}><span>•••</span><small>更多</small></button>
  </nav>;
}

function BrowserWorkspaceShell({ principal, onLogout, controller }: WorkspaceShellProps) {
  const { surface, active, enabledComponents, branches, online } = controller;
  const [navigationOpen, setNavigationOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [compactNavigation, setCompactNavigation] = useState(() => window.matchMedia("(max-width: 1023px)").matches);
  const navigationCollapsed = usePreferences(selectContextNavCollapsed);
  const setNavigationCollapsed = usePreferences((state) => state.setContextNavCollapsed);
  const moreButtonRef = useRef<HTMLButtonElement>(null);
  const principalScope = `${principal.principal?.kind ?? "account"}:${principal.principal?.id ?? principal.user ?? "anonymous"}`;
  const compatibilityReturn = readCompatibilityReturn(principalScope);
  const showCompatibilityReturn = compatibilityReturn?.targetHref === currentHref();
  useEffect(() => {
    const query = window.matchMedia("(max-width: 1023px)");
    const update = (event: MediaQueryListEvent) => {
      setCompactNavigation(event.matches);
      if (!event.matches) setNavigationOpen(false);
    };
    query.addEventListener("change", update);
    return () => query.removeEventListener("change", update);
  }, []);
  const navigateFromTree = (href: string, restoreFocus: boolean, closeSheet = false) => {
    navigate(href, restoreFocus);
    if (closeSheet) setNavigationOpen(false);
  };
  const toggleNavigation = () => {
    if (compactNavigation) setNavigationOpen((open) => !open);
    else setNavigationCollapsed(!navigationCollapsed);
  };
  const currentSurfaceId = surface.surfaceId;
  const handbook = handbookLink(currentSurfaceId, surface.route);
  const accountEmail = principal.principal?.identity?.email ?? "";
  const accountName = principal.principal?.identity?.display_name
    || accountEmail
    || (principal.bypass ? "Local preview" : "Local account");
  return <>
    {showCompatibilityReturn ? <aside className="oc-mobile-compatibility" aria-label="Mobile Next 兼容返回"><a href="/m/chat">← 返回对话</a><span>兼容页面 · {compatibilityReturn.context?.label ?? "完整 Web 工作面"}</span></aside> : null}
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <F0ContextShell
      label={`${PRODUCT_NAME} 工作台应用壳`}
      systemBar={<SystemTopBar navigationExpanded={compactNavigation ? navigationOpen : !navigationCollapsed} online={online} accountEmail={accountEmail} accountName={accountName} handbookHref={handbook.href} onToggleNavigation={toggleNavigation} onLogout={onLogout} />}
      navigation={<ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={navigationCollapsed} version={appVersion} buildRevision={buildRevision} branches={branches} onNavigate={navigateFromTree} />}
      navigationCollapsed={navigationCollapsed}
      workspace={<div id="oc-next-workspace"><SurfaceWorkspace route={surface.route} active={active} enabledComponents={enabledComponents} /></div>}
      transientLayer={navigationOpen ? <MobileSheet label="业务导航" onClose={() => setNavigationOpen(false)}><div className="oc-next-context-sheet">
        <button type="button" onClick={() => setNavigationOpen(false)} aria-label="关闭业务导航">×</button><ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={false} version={appVersion} buildRevision={buildRevision} branches={branches} onNavigate={(href, restoreFocus) => navigateFromTree(href, restoreFocus, true)} />
      </div></MobileSheet> : moreOpen ? <MobileSheet label="更多产品入口" onClose={() => setMoreOpen(false)}><div className="oc-next-more-sheet"><header><span>MORE / PRODUCT AREAS</span><strong>项目、团队与系统</strong><button type="button" onClick={() => setMoreOpen(false)} aria-label="关闭更多产品入口">×</button></header><ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={false} version={appVersion} buildRevision={buildRevision} branches={branches.filter((item) => !PRIMARY_MOBILE_DOMAINS.includes(item.id))} onNavigate={(href, restoreFocus) => { navigate(href, restoreFocus); setMoreOpen(false); }} /></div></MobileSheet> : undefined}
    />
    <p className="oc-next-mobile-network" hidden={online} role="status">当前离线；读取与写入不会被显示为成功。</p>
    <MobileNavigation active={active} branches={branches} moreOpen={moreOpen} moreButtonRef={moreButtonRef} onOpenMore={() => setMoreOpen(true)} />
  </>;
}

export function CockpitNextApplication() {
  return <WorkspaceApplication shell={BrowserWorkspaceShell} />;
}
