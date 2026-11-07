import { useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { admissionApi, probeQueries, queryClient, type PrincipalProbe } from "@/query";
import { F0ContextShell } from "@/floorplans";
import { PreferencesProvider, WorkspaceUiProvider, selectContextNavCollapsed, usePreferences } from "@/state";
import { SystemTopBar } from "@/app/chrome/SystemTopBar";
import { handbookLink } from "@/app/handbook";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { type DomainId, type NavigationBranch } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { DESKTOP_CONNECTION_HREF, getWorkspacePresentation } from "@/platform/presentation";
import { readCompatibilityReturn } from "@/mobile-next/mobile-compat";
import { SurfaceWorkspace } from "@/app/workspace/SurfaceWorkspace";
import { useWorkspaceController } from "@/app/workspace/useWorkspaceController";
import { WorkspaceLink as AppLink, currentWorkspaceHref as currentHref, navigateWorkspace as navigate } from "@/app/workspace/workspace-route";
import { DesktopWorkspaceShell } from "./DesktopWorkspaceShell";

const appVersion = import.meta.env.VITE_APP_VERSION ?? "dev";
const buildRevision = import.meta.env.VITE_BUILD_REVISION ?? "local";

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

function MobileNavigation({ active, branches, moreOpen, onOpenMore, moreButtonRef }: { readonly active: DomainId; readonly branches: readonly NavigationBranch[]; readonly moreOpen: boolean; readonly onOpenMore: () => void; readonly moreButtonRef: RefObject<HTMLButtonElement | null> }) {
  const primary = branches.filter((item) => ["today", "chat", "agent"].includes(item.id));
  return <nav className="oc-next-mobile-nav" aria-label="手机主要导航" style={{ gridTemplateColumns: `repeat(${primary.length + 1}, 1fr)` }}>
    {primary.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}><span>{item.label.slice(0, 1)}</span><small>{item.label}</small></AppLink>)}
    <button ref={moreButtonRef} type="button" aria-current={active === "space" || active === "system" ? "page" : undefined} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onOpenMore}><span>•••</span><small>更多</small></button>
  </nav>;
}

function BrowserWorkspaceShell({ principal, onLogout, controller }: { readonly principal: PrincipalProbe; readonly onLogout: () => void; readonly controller: ReturnType<typeof useWorkspaceController> }) {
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
      </div></MobileSheet> : moreOpen ? <MobileSheet label="更多产品入口" onClose={() => setMoreOpen(false)}><div className="oc-next-more-sheet"><header><span>MORE / PRODUCT AREAS</span><strong>空间与系统</strong><button type="button" onClick={() => setMoreOpen(false)} aria-label="关闭更多产品入口">×</button></header><ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={false} version={appVersion} buildRevision={buildRevision} branches={branches} onNavigate={(href, restoreFocus) => { navigate(href, restoreFocus); setMoreOpen(false); }} /></div></MobileSheet> : undefined}
    />
    <p className="oc-next-mobile-network" hidden={online} role="status">当前离线；读取与写入不会被显示为成功。</p>
    <MobileNavigation active={active} branches={branches} moreOpen={moreOpen} moreButtonRef={moreButtonRef} onOpenMore={() => setMoreOpen(true)} />
  </>;
}

function ApplicationShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const controller = useWorkspaceController();
  return getWorkspacePresentation() === "desktop"
    ? <DesktopWorkspaceShell principal={principal} onLogout={onLogout} controller={controller} />
    : <BrowserWorkspaceShell principal={principal} onLogout={onLogout} controller={controller} />;
}

export function AdmissionGate() {
  const entry = useMemo(() => {
    const current = new URL(window.location.href);
    const error = current.searchParams.get("auth_error");
    current.searchParams.delete("auth_error");
    const returnTo = `${current.pathname}${current.search}${current.hash}`;
    return { error, loginUrl: admissionApi.loginUrl(returnTo) };
  }, []);
  useEffect(() => {
    if (!entry.error) window.location.replace(entry.loginUrl);
  }, [entry]);
  const message = entry.error === "identity_not_linked"
    ? "身份已经验证，但此邮箱尚未获准进入这个 ContextOctopus 实例。请联系实例 Owner。"
    : entry.error === "cancelled"
      ? "你已取消登录；没有任何内容发生变化。"
      : entry.error === "sign_in_expired"
        ? "本次登录请求已经过期，请重新开始。"
        : entry.error ? "登录没有完成，请重新尝试。" : "正在前往安全登录页…";
  return <main className="oc-admission-gate"><section>
    <header><span>CONTEXTOCTOPUS / IDENTITY</span><strong>{PRODUCT_NAME}</strong><p>{message}</p></header>
    {entry.error ? <p className="oc-admission-gate__error" role="alert">{message}</p> : <p role="status">你可以使用 Google 账号或邮箱继续。</p>}
    <a className="oc-admission-gate__continue" href={entry.loginUrl}>继续登录</a>
  </section></main>;
}

export function CockpitNextApplication() {
  const principal = useQuery(probeQueries.principal());
  const refetchPrincipal = principal.refetch;
  const priorAccess = useRef<string | null>(null);
  const accessKey = principal.data?.principal
    ? `${principal.data.principal.id}:${principal.data.principal.permission_revision ?? 0}:${principal.data.principal.access_revision ?? 0}`
    : "anonymous";
  useEffect(() => {
    // A full-page boot has no previous identity to invalidate. Waiting for the
    // principal probe prevents the pending state from becoming a false
    // `anonymous -> account` transition that resets newly mounted queries.
    if (principal.isPending) return;
    if (priorAccess.current !== null && priorAccess.current !== accessKey) {
      // Reset (and therefore refetch) active principal-scoped queries only for
      // a real in-document login or live permission-revision transition.
      void queryClient.resetQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
    }
    priorAccess.current = accessKey;
  }, [accessKey, principal.isPending]);
  useLayoutEffect(() => {
    const refreshPrincipal = () => {
      // Coalesce simultaneous 401s without resetting the query that produced
      // them. Resetting business queries here would immediately replay each
      // unauthorized request and continuously cancel the principal probe.
      void refetchPrincipal({ cancelRefetch: false });
    };
    const refreshAll = () => {
      void queryClient.resetQueries({ predicate: (query) => query.queryKey[0] !== "deployment-probe" });
      refreshPrincipal();
    };
    const resume = () => { if (document.visibilityState === "visible") refreshAll(); };
    window.addEventListener("cockpit-authentication-required", refreshPrincipal);
    window.addEventListener("cockpit-platform-resume", refreshAll);
    document.addEventListener("visibilitychange", resume);
    return () => { window.removeEventListener("cockpit-authentication-required", refreshPrincipal); window.removeEventListener("cockpit-platform-resume", refreshAll); document.removeEventListener("visibilitychange", resume); };
  }, [refetchPrincipal]);
  if (principal.isPending) return <main className="oc-next-recovery" aria-busy="true"><span>IDENTITY</span><h1>正在恢复工作面</h1><p>验证服务端会话后继续，不会先显示错误身份。</p></main>;
  if (principal.isError) return <main className="oc-next-recovery"><span>CONNECTION</span><h1>无法确认当前会话</h1><p>这是连接故障，不是“未登录”。当前位置仍然保留。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button>{getWorkspacePresentation() === "desktop" ? <a href={DESKTOP_CONNECTION_HREF} target="_blank" rel="noopener noreferrer">连接设置</a> : null}</main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate />;
  const principalScope = `${principal.data.principal?.kind ?? "account"}:${principal.data.principal?.id ?? principal.data.user ?? "anonymous"}`;
  return <PreferencesProvider channel="next" principalScope={principalScope}><WorkspaceUiProvider><ApplicationShell principal={principal.data} onLogout={() => admissionApi.logout()} /></WorkspaceUiProvider></PreferencesProvider>;
}
