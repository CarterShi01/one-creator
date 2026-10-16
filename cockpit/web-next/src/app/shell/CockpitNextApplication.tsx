import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useState, type FormEvent, type MouseEvent, type ReactNode, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { CockpitApiError, canonicalizeRoute, formatRoute, resolveSurface, type RouteSnapshot } from "@cockpit/frontend-core";
import { admissionApi, probeQueries, queryClient, type PrincipalProbe } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { F0ContextShell } from "@/floorplans";
import { M5SpaceSurface, M6KnowledgeSurface, M6SystemSurface, M6TodaySurface, M7AssistantSurface, SpaceTasksSurface } from "@/surfaces";
import { UnsupportedSurfaceHandoff } from "@/ui";
import { PreferencesProvider, WorkspaceUiProvider, selectContextNavCollapsed, usePreferences } from "@/state";
import { SystemTopBar } from "@/app/chrome/SystemTopBar";
import { handbookLink } from "@/app/handbook";
import { ApplicationNavigation } from "@/app/navigation/ApplicationNavigation";
import { activeDomain, activeNavigationLeaf, navigationBranches, type DomainId } from "@/app/navigation/navigation.model";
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

function SurfaceWorkspace({ route, active }: {
  readonly route: RouteSnapshot;
  readonly active: DomainId;
}) {
  const surface = resolveSurface(formatRoute(route));
  const domain = navigationBranches.find((item) => item.id === active) ?? navigationBranches[0]!;
  const item = activeNavigationLeaf(domain, surface.surfaceId);
  const title = item ? `${domain.label} / ${item.label}` : domain.label;
  useEffect(() => {
    document.title = `${title} · Cockpit Next`;
    const restore = () => document.querySelector<HTMLElement>("[data-restoration-key='surface-title']")?.focus({ preventScroll: true });
    window.addEventListener("cockpit-focus-restoration", restore);
    return () => window.removeEventListener("cockpit-focus-restoration", restore);
  }, [title]);
  const isM5Space = surface.surfaceId === "space.goals.index"
    || surface.surfaceId === "space.goal.object"
    || surface.surfaceId === "space.projects.index"
    || surface.surfaceId === "space.tasks"
    || surface.surfaceId.startsWith("space.project.");
  const isToday = surface.surfaceId === "today.attention";
  const isKnowledge = surface.surfaceId === "knowledge.memory" || surface.surfaceId === "knowledge.notebook";
  const isM6System = surface.surfaceId === "system.connections" || surface.surfaceId === "system.integrations" || surface.surfaceId === "system.health";
  const isM6 = isToday || isKnowledge || isM6System;
  const isM7Assistant = surface.surfaceId === "chat.conversation" || surface.surfaceId === "automation.schedules";
  const isM8Operations = surface.surfaceId.startsWith("space.team.") || surface.surfaceId === "space.architecture" || surface.surfaceId === "system.infrastructure";
  const isM9Workbench = surface.surfaceId.startsWith("workbench.");
  return <div className={`oc-next-surface${isM9Workbench ? " oc-next-surface--workbench" : ""}`}>
    <header className="oc-next-mobile-bar"><strong>{title}</strong><span>{isM9Workbench ? "M9" : isM8Operations ? "M8" : isM7Assistant ? "M7" : isM6 ? "M6" : isM5Space ? "M5" : "NEXT"}</span></header>
    {isM9Workbench ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>WORKBENCH</span><h1>正在载入工作台</h1><p>现场与 Agent 工作区只在进入工作台时载入。</p></section>}><M9WorkbenchSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM8Operations ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>ROUTE CHUNK</span><h1>正在载入复杂工作面</h1><p>Graph 与大表只在需要时进入浏览器。</p></section>}><M8OperationsSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM7Assistant ? <M7AssistantSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isToday ? <M6TodaySurface route={route} onNavigate={(href) => navigate(href, false)} /> : isKnowledge ? <M6KnowledgeSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isM6System ? <M6SystemSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : surface.surfaceId === "space.tasks" ? <SpaceTasksSurface route={route} onNavigate={(href) => navigate(href, false)} /> : isM5Space ? <M5SpaceSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : <UnsupportedSurfaceHandoff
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

function MobileNavigation({ active, moreOpen, onOpenMore, moreButtonRef }: { readonly active: DomainId; readonly moreOpen: boolean; readonly onOpenMore: () => void; readonly moreButtonRef: RefObject<HTMLButtonElement | null> }) {
  const primary = navigationBranches.filter((item) => ["today", "chat", "automation", "workbench"].includes(item.id));
  return <nav className="oc-next-mobile-nav" aria-label="手机主要导航">
    {primary.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}><span>{item.label.slice(0, 1)}</span><small>{item.label}</small></AppLink>)}
    <button ref={moreButtonRef} type="button" aria-current={active === "space" || active === "knowledge" || active === "system" ? "page" : undefined} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onOpenMore}><span>•••</span><small>更多</small></button>
  </nav>;
}

function ApplicationShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const surface = useCurrentSurface();
  const active = activeDomain(surface.route);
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
  const accountKind = principal.bypass ? "BYPASS" : principal.principal?.kind ?? "ACCOUNT";
  const accountName = principal.user ?? principal.principal?.id ?? "unknown";
  return <>
    {showCompatibilityReturn ? <aside className="oc-mobile-compatibility" aria-label="Mobile Next 兼容返回"><a href="/m/chat">← 返回对话</a><span>兼容页面 · {compatibilityReturn.context?.label ?? "完整 Web 工作面"}</span></aside> : null}
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <F0ContextShell
      label="Cockpit Next 应用壳"
      systemBar={<SystemTopBar navigationExpanded={compactNavigation ? navigationOpen : !navigationCollapsed} online={online} accountKind={accountKind} accountName={accountName} handbookHref={handbook.href} handbookTitle={handbook.title} onToggleNavigation={toggleNavigation} onLogout={onLogout} />}
      navigation={<ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={navigationCollapsed} version={appVersion} buildRevision={buildRevision} onNavigate={navigateFromTree} />}
      navigationCollapsed={navigationCollapsed}
      workspace={<div id="oc-next-workspace"><SurfaceWorkspace route={surface.route} active={active} /></div>}
      transientLayer={navigationOpen ? <MobileSheet label="业务导航" onClose={() => setNavigationOpen(false)}><div className="oc-next-context-sheet">
        <button type="button" onClick={() => setNavigationOpen(false)} aria-label="关闭业务导航">×</button><ApplicationNavigation active={active} currentSurfaceId={currentSurfaceId} collapsed={false} version={appVersion} buildRevision={buildRevision} onNavigate={(href, restoreFocus) => navigateFromTree(href, restoreFocus, true)} />
      </div></MobileSheet> : moreOpen ? <MobileSheet label="更多产品入口" onClose={() => setMoreOpen(false)}><div className="oc-next-more-sheet"><header><span>MORE / PRODUCT AREAS</span><strong>空间、知识与系统</strong><button type="button" onClick={() => setMoreOpen(false)} aria-label="关闭更多产品入口">×</button></header>{navigationBranches.filter((item) => item.id === "space" || item.id === "knowledge" || item.id === "system").map((item) => <AppLink key={item.id} href={item.href} current={item.id === active} onNavigate={() => setMoreOpen(false)}><span>{item.label.slice(0, 1)}</span><strong>{item.label}</strong></AppLink>)}</div></MobileSheet> : undefined}
    />
    <p className="oc-next-mobile-network" hidden={online} role="status">当前离线；读取与写入不会被显示为成功。</p>
    <MobileNavigation active={active} moreOpen={moreOpen} moreButtonRef={moreButtonRef} onOpenMore={() => setMoreOpen(true)} />
  </>;
}

type AdmissionMode = "login" | "activate" | "recovery-request" | "reset" | "bootstrap";

function admissionError(error: unknown, mode: AdmissionMode): string {
  const message = error instanceof Error ? error.message : "无法完成准入，请稍后重试。";
  const status = error instanceof CockpitApiError ? error.status : undefined;
  if (mode === "activate" && status === 400) return "邀请码无效、已过期或已使用，请申请新的邀请码。";
  if (mode === "reset" && status === 400) return "重置链接无效、已过期或已使用，请让 Owner 重新签发。";
  if (mode === "bootstrap" && status === 400) return "安装链接无效、已过期或首个 Owner 已经建立。";
  if ((mode === "reset" || mode === "bootstrap") && status === 422) return "请检查账号 ID 和密码要求后重试。";
  if (status === 401) return "账号 ID 或密码不正确。";
  if (status === 429) return "尝试过于频繁，请稍后再试。";
  return message;
}

export function AdmissionGate({ onDone }: { readonly onDone: () => void }) {
  const [entry] = useState(() => {
    const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
    const bootstrap = hash.get("bootstrap") ?? "";
    const reset = hash.get("reset") ?? "";
    const invite = hash.get("invite") ?? "";
    return bootstrap ? { mode: "bootstrap" as const, code: bootstrap }
      : reset ? { mode: "reset" as const, code: reset }
        : invite ? { mode: "activate" as const, code: invite }
          : { mode: "login" as const, code: "" };
  });
  const [mode, setMode] = useState<AdmissionMode>(entry.mode);
  const [user, setUser] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [code, setCode] = useState(entry.code);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [requestAccepted, setRequestAccepted] = useState(false);
  const [bootstrapState, setBootstrapState] = useState<"checking" | "available" | "closed" | "error">(entry.mode === "bootstrap" ? "checking" : "available");
  const activating = mode === "activate";
  const settingPassword = activating || mode === "reset" || mode === "bootstrap";
  useEffect(() => {
    const acceptFragment = () => {
      const hash = new URLSearchParams(window.location.hash.replace(/^#/, ""));
      const bootstrap = hash.get("bootstrap") ?? "";
      const reset = hash.get("reset") ?? "";
      const invite = hash.get("invite") ?? "";
      const next = bootstrap ? { mode: "bootstrap" as const, code: bootstrap }
        : reset ? { mode: "reset" as const, code: reset }
          : invite ? { mode: "activate" as const, code: invite }
            : null;
      if (!next) return;
      setMode(next.mode); setCode(next.code); setRequestAccepted(false); setError("");
      window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`);
    };
    acceptFragment();
    window.addEventListener("hashchange", acceptFragment);
    return () => window.removeEventListener("hashchange", acceptFragment);
  }, []);
  useEffect(() => {
    if (mode !== "bootstrap") return;
    setBootstrapState("checking");
    void admissionApi.bootstrapStatus(code).then((result) => {
      setBootstrapState(result.state);
    }).catch((caught) => {
      setError(admissionError(caught, "bootstrap")); setBootstrapState("error");
    });
  }, [code, mode]);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (settingPassword && password !== confirm) return setError("两次输入的密码不一致。");
    if (settingPassword && password.length < 8) return setError("密码至少需要 8 位。");
    setBusy(true); setError("");
    try {
      if (mode === "activate") await admissionApi.activate(code.trim(), password);
      else if (mode === "reset") await admissionApi.resetPassword(code, password);
      else if (mode === "bootstrap") await admissionApi.bootstrapOwner(code, user.trim(), displayName.trim(), password);
      else if (mode === "recovery-request") {
        await admissionApi.requestPasswordReset(user.trim());
        setRequestAccepted(true);
        return;
      } else await admissionApi.login(user.trim(), password);
      onDone();
    } catch (caught) {
      setError(admissionError(caught, mode)); setPassword(""); setConfirm("");
    } finally { setBusy(false); }
  };
  const heading = mode === "bootstrap" ? "建立首个 Owner"
    : mode === "reset" ? "设置新密码"
      : mode === "recovery-request" ? "找回登录"
        : "Cockpit Next";
  const description = mode === "bootstrap" ? "这是一条短期安装会话。成功建立首个 Owner 后，入口将永久关闭。"
    : mode === "reset" ? "新密码生效时，旧会话和其他未完成重置链接会同时失效。"
      : mode === "recovery-request" ? "提交账号 ID 后，Owner 会在成员与权限中看到恢复请求。"
        : activating ? "使用一次性邀请码建立你的账号密码。" : "先确认身份，再恢复你离开的工作面。";
  if (mode === "recovery-request" && requestAccepted) return <main className="oc-admission-gate"><form><header><span>OC / RECOVERY</span><strong>如果账号存在，Owner 会看到请求</strong><p>请通过独立安全渠道联系 Owner。系统不会在这里确认账号是否存在。</p></header><button type="button" onClick={() => { setMode("login"); setRequestAccepted(false); }}>返回登录</button></form></main>;
  return <main className="oc-admission-gate"><form onSubmit={(event) => void submit(event)}>
    <header><span>{mode === "bootstrap" ? "OC / INSTALL SESSION" : mode === "reset" || mode === "recovery-request" ? "OC / RECOVERY" : "OC / ADMISSION"}</span><strong>{heading}</strong><p>{description}</p></header>
    {activating ? <label>邀请码<input value={code} onChange={(event) => setCode(event.target.value)} autoComplete="one-time-code" autoFocus /></label> : null}
    {mode === "login" || mode === "recovery-request" || mode === "bootstrap" ? <label>账号 ID<input required value={user} pattern={mode === "bootstrap" ? "[a-z][a-z0-9-]{0,30}[a-z0-9]" : undefined} onChange={(event) => setUser(event.target.value)} autoComplete="username" autoFocus /></label> : null}
    {mode === "bootstrap" ? <label>显示名称<input value={displayName} onChange={(event) => setDisplayName(event.target.value)} autoComplete="name" /></label> : null}
    {mode !== "recovery-request" ? <label>{settingPassword ? "设置密码" : "密码"}<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={settingPassword ? "new-password" : "current-password"} /></label> : null}
    {settingPassword ? <label>再次输入<input type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" /></label> : null}
    {mode === "bootstrap" && bootstrapState === "checking" ? <p role="status">正在验证安装会话…</p> : null}
    {mode === "bootstrap" && bootstrapState === "closed" ? <p className="oc-admission-gate__error" role="alert">安装链接无效、已过期或首个 Owner 已经建立。</p> : null}
    {error ? <p className="oc-admission-gate__error" role="alert">{error}</p> : null}
    <button type="submit" disabled={busy || (mode === "bootstrap" && bootstrapState !== "available") || (settingPassword ? (!code || !password || !confirm || mode === "bootstrap" && !user) : !user || mode === "login" && !password)}>{busy ? "正在验证…" : mode === "bootstrap" ? "建立 Owner 并进入" : mode === "reset" ? "设置新密码并进入" : mode === "recovery-request" ? "提交恢复请求" : activating ? "激活并进入" : "进入 Cockpit"}</button>
    {mode === "login" ? <><button type="button" className="oc-admission-gate__mode" onClick={() => { setMode("recovery-request"); setError(""); }}>无法登录</button><button type="button" className="oc-admission-gate__mode" onClick={() => { setMode("activate"); setError(""); }}>我有一个邀请码</button></> : mode === "activate" || mode === "recovery-request" ? <button type="button" className="oc-admission-gate__mode" onClick={() => { setMode("login"); setError(""); }}>返回登录</button> : null}
  </form></main>;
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
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate onDone={() => void principal.refetch()} />;
  const principalScope = `${principal.data.principal?.kind ?? "account"}:${principal.data.principal?.id ?? principal.data.user ?? "anonymous"}`;
  return <PreferencesProvider channel="next" principalScope={principalScope}><WorkspaceUiProvider><ApplicationShell principal={principal.data} onLogout={() => { void admissionApi.logout().finally(() => { queryClient.removeQueries(); void principal.refetch(); }); }} /></WorkspaceUiProvider></PreferencesProvider>;
}
