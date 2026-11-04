import { lazy, Suspense, useEffect, useLayoutEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { canonicalizeRoute, formatRoute, resolveSurface, type RouteSnapshot } from "@cockpit/frontend-core";
import type { HomeComponentId } from "@oc/contract/home";
import { admissionApi, homeQueries, probeQueries, queryClient, type PrincipalProbe } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { F0ContextShell } from "@/floorplans";
import { M5SpaceSurface, M6SystemSurface, M6TodaySurface, M7AssistantSurface, NotebookSurface } from "@/surfaces";
import { UnsupportedSurfaceHandoff } from "@/ui";
import { PreferencesProvider, WorkspaceUiProvider, selectContextNavCollapsed, usePreferences } from "@/state";
import { SystemTopBar } from "@/app/chrome/SystemTopBar";
import { handbookLink } from "@/app/handbook";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { activeDomain, activeNavigationLeaf, ALL_HOME_COMPONENTS, componentForSurface, navigationBranches, navigationBranchesFor, type DomainId, type NavigationBranch } from "@/app/navigation/navigation.model";
import { PRODUCT_NAME } from "@/platform/product-entry";
import { readCompatibilityReturn } from "@/mobile-next/mobile-compat";

const M8OperationsSurface = lazy(() => import("@/surfaces/operations").then((module) => ({ default: module.M8OperationsSurface })));
const M9WorkbenchSurface = lazy(() => import("@/surfaces/workbench").then((module) => ({ default: module.M9WorkbenchSurface })));

const appVersion = import.meta.env.VITE_APP_VERSION ?? "dev";
const buildRevision = import.meta.env.VITE_BUILD_REVISION ?? "local";

function currentHref(): string {
  return `${window.location.pathname}${window.location.search}${window.location.hash}`;
}

function requestFocusRestoration(): void {
  window.dispatchEvent(new Event("cockpit-focus-restoration"));
}

function navigate(href: string, restoreFocus: boolean): void {
  window.history.pushState(null, "", canonicalizeRoute(href).href);
  window.dispatchEvent(new Event("cockpit-route-change"));
  if (restoreFocus) window.setTimeout(requestFocusRestoration);
}

function useCurrentSurface() {
  const [href, setHref] = useState(currentHref);
  useEffect(() => {
    const canonical = canonicalizeRoute(currentHref());
    if (canonical.changed) window.history.replaceState(null, "", canonical.href);
    const update = () => setHref(currentHref());
    const restore = () => { update(); window.setTimeout(requestFocusRestoration); };
    window.addEventListener("popstate", restore);
    window.addEventListener("cockpit-route-change", update);
    return () => {
      window.removeEventListener("popstate", restore);
      window.removeEventListener("cockpit-route-change", update);
    };
  }, []);
  return resolveSurface(href);
}

function AppLink({ href, current, className, children, onNavigate }: {
  readonly href: string;
  readonly current?: boolean;
  readonly className?: string;
  readonly children: ReactNode;
  readonly onNavigate?: (() => void) | undefined;
}) {
  const follow = (event: MouseEvent<HTMLAnchorElement>) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    navigate(href, event.detail === 0);
    onNavigate?.();
  };
  return <a href={href} className={className} aria-current={current ? "page" : undefined} onClick={follow}>{children}</a>;
}

function SurfaceWorkspace({ route, active, enabledComponents }: {
  readonly route: RouteSnapshot;
  readonly active: DomainId;
  readonly enabledComponents: ReadonlySet<HomeComponentId>;
}) {
  const surface = resolveSurface(formatRoute(route));
  const domain = navigationBranches.find((item) => item.id === active) ?? navigationBranches[0]!;
  const item = activeNavigationLeaf(domain, surface.surfaceId);
  const title = item ? `${domain.label} / ${item.label}` : domain.label;
  const requiredComponent = componentForSurface(surface.surfaceId);
  useEffect(() => {
    document.title = `${title} · ${PRODUCT_NAME}`;
    const restore = () => document.querySelector<HTMLElement>("[data-restoration-key='surface-title']")?.focus({ preventScroll: true });
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [title]);
  if (!enabledComponents.has(requiredComponent)) {
    const componentName = requiredComponent === "expert_teams" ? "Expert Teams"
      : requiredComponent === "projects" ? "Projects" : requiredComponent === "work" ? "Work" : "Core";
    return <main className="oc-next-recovery" data-component-hidden={requiredComponent}>
      <span>COMPONENT HIDDEN</span><h1>{componentName} is hidden in this Workspace.</h1>
      <p>Your data is still present. Enable the Component in Console to restore its navigation and return here.</p>
      <a href="/console">Manage Components in Console</a>
    </main>;
  }
  const isM5Space = surface.surfaceId === "space.projects.index" || surface.surfaceId.startsWith("space.project.");
  const isToday = surface.surfaceId === "today.attention";
  const isNotebook = surface.surfaceId === "notebook";
  const isM6System = surface.surfaceId === "system.connections" || surface.surfaceId === "system.integrations" || surface.surfaceId === "system.health";
  const isM6 = isToday || isNotebook || isM6System;
  const isM7Assistant = surface.surfaceId === "chat.conversation" || surface.surfaceId === "automation.schedules";
  const isM8Operations = surface.surfaceId.startsWith("space.team.") || surface.surfaceId === "space.architecture" || surface.surfaceId === "system.infrastructure";
  const isM9Workbench = surface.surfaceId.startsWith("workbench.");
  return <div className={`oc-next-surface${isM9Workbench ? " oc-next-surface--workbench" : ""}`}>
    <header className="oc-next-mobile-bar"><strong>{title}</strong><span>{isM9Workbench ? "M9" : isM8Operations ? "M8" : isM7Assistant ? "M7" : isM6 ? "M6" : isM5Space ? "M5" : "NEXT"}</span></header>
    {isM9Workbench ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>WORKBENCH</span><h1>正在载入工作台</h1><p>现场与 Agent 工作区只在进入工作台时载入。</p></section>}><M9WorkbenchSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM8Operations ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>ROUTE CHUNK</span><h1>正在载入复杂工作面</h1><p>Graph 与大表只在需要时进入浏览器。</p></section>}><M8OperationsSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM7Assistant ? <M7AssistantSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isToday ? <M6TodaySurface route={route} onNavigate={(href) => navigate(href, false)} /> : isNotebook ? <NotebookSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isM6System ? <M6SystemSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isM5Space ? <M5SpaceSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : <UnsupportedSurfaceHandoff
      title={title}
      reason="这个产品面尚未开放。当前位置已保留，请从可用导航继续。"
    />}
  </div>;
}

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
  const primary = branches.filter((item) => ["today", "chat", "automation", "workbench"].includes(item.id));
  return <nav className="oc-next-mobile-nav" aria-label="手机主要导航" style={{ gridTemplateColumns: `repeat(${primary.length + 1}, 1fr)` }}>
    {primary.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}><span>{item.label.slice(0, 1)}</span><small>{item.label}</small></AppLink>)}
    <button ref={moreButtonRef} type="button" aria-current={active === "space" || active === "system" ? "page" : undefined} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onOpenMore}><span>•••</span><small>更多</small></button>
  </nav>;
}

function ApplicationShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const surface = useCurrentSurface();
  const active = activeDomain(surface.route);
  const officialHome = useQuery({ ...homeQueries.current(), retry: false });
  const enabledComponents = useMemo(() => {
    if (officialHome.data?.kind !== "ready") return new Set<HomeComponentId>(ALL_HOME_COMPONENTS);
    const home = officialHome.data.home;
    const instance = home.instances.find((candidate) => candidate.id === home.primary_instance_id)
      ?? home.instances[0];
    return new Set<HomeComponentId>(instance?.enabled_components ?? ALL_HOME_COMPONENTS);
  }, [officialHome.data]);
  const branches = useMemo(() => navigationBranchesFor(enabledComponents), [enabledComponents]);
  const [navigationOpen, setNavigationOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const [compactNavigation, setCompactNavigation] = useState(() => window.matchMedia("(max-width: 1023px)").matches);
  const navigationCollapsed = usePreferences(selectContextNavCollapsed);
  const setNavigationCollapsed = usePreferences((state) => state.setContextNavCollapsed);
  const moreButtonRef = useRef<HTMLButtonElement>(null);
  const principalScope = `${principal.principal?.kind ?? "account"}:${principal.principal?.id ?? principal.user ?? "anonymous"}`;
  const compatibilityReturn = readCompatibilityReturn(principalScope);
  const showCompatibilityReturn = compatibilityReturn?.targetHref === currentHref();
  useEffect(() => {
    const platform = getPlatformBridge();
    const stopDeepLink = platform.handleDeepLink((url) => navigate(`${url.pathname}${url.search}${url.hash}`, false));
    const stopNetwork = platform.observeNetwork((state) => {
      setOnline(state.connected);
      document.documentElement.dataset.ocNetwork = state.connected ? state.type : "none";
      window.dispatchEvent(new Event(state.connected ? "online" : "offline"));
    });
    const stopLifecycle = platform.observeLifecycle((state) => {
      document.documentElement.dataset.ocLifecycle = state;
      if (state === "foreground") window.dispatchEvent(new Event("cockpit-platform-resume"));
    });
    void platform.getNetworkState().then((state) => { document.documentElement.dataset.ocNetwork = state.connected ? state.type : "none"; });
    return () => { stopDeepLink(); stopNetwork(); stopLifecycle(); };
  }, []);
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
  if (principal.isError) return <main className="oc-next-recovery"><span>CONNECTION</span><h1>无法确认当前会话</h1><p>这是连接故障，不是“未登录”。当前位置仍然保留。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button></main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate />;
  const principalScope = `${principal.data.principal?.kind ?? "account"}:${principal.data.principal?.id ?? principal.data.user ?? "anonymous"}`;
  return <PreferencesProvider channel="next" principalScope={principalScope}><WorkspaceUiProvider><ApplicationShell principal={principal.data} onLogout={() => admissionApi.logout()} /></WorkspaceUiProvider></PreferencesProvider>;
}
