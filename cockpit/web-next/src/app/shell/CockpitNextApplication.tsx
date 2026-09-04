import { lazy, Suspense, useEffect, useRef, useState, type FormEvent, type MouseEvent, type ReactNode, type RefObject } from "react";
import { useQuery } from "@tanstack/react-query";
import { canonicalizeRoute, formatRoute, resolveSurface, type RouteSnapshot } from "@cockpit/frontend-core";
import { legacyHref } from "@/legacy-bridge";
import { admissionApi, probeQueries, type PrincipalProbe } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { F0ContextShell } from "@/floorplans";
import { M5SpaceSurface, M6KnowledgeSurface, M6SystemSurface, M6TodaySurface, M7AssistantSurface } from "@/surfaces";
import { ContextTrace, UnsupportedSurfaceHandoff, type ContextTraceSegment } from "@/ui";

const M8OperationsSurface = lazy(() => import("@/surfaces/operations").then((module) => ({ default: module.M8OperationsSurface })));
const M9WorkbenchSurface = lazy(() => import("@/surfaces/workbench").then((module) => ({ default: module.M9WorkbenchSurface })));

const legacyOrigin = import.meta.env.VITE_LEGACY_ORIGIN ?? "https://oc.enjoyapier.cloud";

interface Destination {
  readonly id: string;
  readonly label: string;
  readonly short: string;
  readonly href: string;
  readonly description: string;
}

const destinations: readonly Destination[] = [
  { id: "today", label: "今日", short: "今", href: "/", description: "分诊与注意力" },
  { id: "assistant", label: "助理", short: "助", href: "/?v=assistant", description: "对话与自动化" },
  { id: "workbench", label: "工作台", short: "工", href: "/?v=workbench", description: "运行与执行" },
  { id: "space", label: "空间", short: "空", href: "/?v=map&kind=projects", description: "目标、项目、团队、基础设施" },
  { id: "knowledge", label: "知识", short: "知", href: "/?v=memory", description: "记忆与笔记" },
  { id: "system", label: "系统", short: "系", href: "/?v=onboarding", description: "连接、文件、健康与架构" },
];

const contextDestinations: Readonly<Record<string, readonly Destination[]>> = {
  today: [{ id: "attention", label: "注意力", short: "队", href: "/", description: "当前需要判断的事项" }],
  assistant: [
    { id: "chat", label: "对话", short: "话", href: "/?v=assistant", description: "Resident Assistant" },
    { id: "automation", label: "自动化", short: "自", href: "/?v=assistant&assistant=automation", description: "计划与运行记录" },
    { id: "capabilities", label: "能力与连接", short: "能", href: "/?v=assistant&assistant=capabilities", description: "Skill、MCP 与 Plugin" },
  ],
  workbench: [
    { id: "center", label: "运行中心", short: "中", href: "/?v=workbench", description: "运行资源" },
    { id: "execution", label: "执行台", short: "执", href: "/?v=workbench&workbench=execution", description: "Session 与 Provider" },
  ],
  space: [
    { id: "goals", label: "目标", short: "目", href: "/?v=map&kind=goals", description: "方向与差距" },
    { id: "projects", label: "项目", short: "项", href: "/?v=map&kind=projects", description: "工作与证据" },
    { id: "team", label: "团队", short: "团", href: "/?v=map&kind=team", description: "能力与治理" },
    { id: "infra", label: "基础设施", short: "基", href: "/?v=map&kind=infra", description: "机器与连接" },
  ],
  knowledge: [
    { id: "memory", label: "记忆", short: "忆", href: "/?v=memory", description: "可追溯知识" },
    { id: "notebook", label: "笔记", short: "记", href: "/?v=memory&knowledge=notebook", description: "只读材料" },
  ],
  system: [
    { id: "connections", label: "连接", short: "连", href: "/?v=onboarding", description: "账号与 Hand" },
    { id: "files", label: "文件", short: "文", href: "/?v=onboarding&system=files", description: "Storage Desk" },
    { id: "health", label: "健康", short: "健", href: "/?v=onboarding&system=health", description: "来源与新鲜度" },
    { id: "architecture", label: "架构", short: "架", href: "/?v=onboarding&system=map", description: "角色与运行边界" },
  ],
};

function activeDestination(route: RouteSnapshot): string {
  if (!route.params.v) return "today";
  if (route.params.v === "map") return "space";
  if (route.params.v === "memory") return "knowledge";
  if (route.params.v === "onboarding") return "system";
  return route.params.v;
}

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

function GlobalNavigation({ active }: { readonly active: string }) {
  return <div className="oc-next-global-nav">
    <a className="oc-next-global-nav__mark" href="/milestones/m1" aria-label="Cockpit Next 里程碑状态">OC</a>
    {destinations.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}>
      <span>{item.short}</span><small>{item.label}</small>
    </AppLink>)}
  </div>;
}

function itemIsCurrent(item: Destination, currentSurfaceId: string): boolean {
  const target = resolveSurface(item.href).surfaceId;
  if (target === currentSurfaceId) return true;
  return item.id === "projects" && currentSurfaceId.startsWith("space.project.");
}

function ContextNavigation({ active, route, onNavigate }: {
  readonly active: string;
  readonly route: RouteSnapshot;
  readonly onNavigate?: () => void;
}) {
  const [query, setQuery] = useState("");
  const domain = destinations.find((item) => item.id === active) ?? destinations[0]!;
  const currentSurfaceId = resolveSurface(formatRoute(route)).surfaceId;
  const visible = (contextDestinations[active] ?? []).filter((item) =>
    `${item.label} ${item.description}`.toLowerCase().includes(query.trim().toLowerCase()));
  return <div className="oc-next-context-nav">
    <header><span>CONTEXT / {active.toUpperCase()}</span><strong>{domain.label}</strong><p>{domain.description}</p></header>
    <label htmlFor={onNavigate ? "oc-context-search-sheet" : "oc-context-search"}>查找当前空间</label>
    <input id={onNavigate ? "oc-context-search-sheet" : "oc-context-search"} type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="名称或用途" />
    <nav aria-label={`${domain.label}材料`}><ul>{visible.map((item) => <li key={item.id}>
      <AppLink href={item.href} current={itemIsCurrent(item, currentSurfaceId)} onNavigate={onNavigate}>
        <span>{item.label}</span><small>{item.description}</small><em>{item.short}</em>
      </AppLink>
    </li>)}</ul></nav>
    {!visible.length ? <p className="oc-next-context-nav__empty">没有匹配的入口。清空搜索后查看全部。</p> : null}
  </div>;
}

function routeTrace(route: RouteSnapshot, active: string): readonly ContextTraceSegment[] {
  const domain = destinations.find((item) => item.id === active) ?? destinations[0]!;
  const currentSurfaceId = resolveSurface(formatRoute(route)).surfaceId;
  const contextItem = (contextDestinations[active] ?? []).find((item) => itemIsCurrent(item, currentSurfaceId));
  const segments: ContextTraceSegment[] = [{ id: "context", label: "Context", value: domain.label, href: domain.href }];
  if (contextItem) segments.push({ id: "surface", label: "Surface", value: contextItem.label, current: !route.params.obj });
  if (route.params.obj) segments.push({ id: "object", label: "Object", value: route.params.obj, current: true });
  return segments;
}

function SurfaceWorkspace({ route, active, onOpenContext }: {
  readonly route: RouteSnapshot;
  readonly active: string;
  readonly onOpenContext: () => void;
}) {
  const surface = resolveSurface(formatRoute(route));
  const domain = destinations.find((item) => item.id === active) ?? destinations[0]!;
  const item = (contextDestinations[active] ?? []).find((candidate) => itemIsCurrent(candidate, surface.surfaceId));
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
    || surface.surfaceId.startsWith("space.project.");
  const isToday = surface.surfaceId === "today.attention";
  const isKnowledge = surface.surfaceId === "knowledge.memory" || surface.surfaceId === "knowledge.notebook";
  const isM6System = surface.surfaceId === "system.connections" || surface.surfaceId === "system.files" || surface.surfaceId === "system.health";
  const isM6 = isToday || isKnowledge || isM6System;
  const isM7Assistant = surface.surfaceId === "assistant.chat" || surface.surfaceId === "assistant.automation" || surface.surfaceId === "assistant.capabilities";
  const isM8Operations = surface.surfaceId.startsWith("space.team.") || surface.surfaceId === "space.infra" || surface.surfaceId === "system.architecture";
  const isM9Workbench = surface.surfaceId.startsWith("workbench.");
  return <div className="oc-next-surface">
    <header className="oc-next-mobile-bar"><button type="button" onClick={onOpenContext} aria-label="打开上下文导航">☰</button><strong>{title}</strong><span>{isM9Workbench ? "M9" : isM8Operations ? "M8" : isM7Assistant ? "M7" : isM6 ? "M6" : isM5Space ? "M5" : "NEXT"}</span></header>
    {isM9Workbench ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>PROVIDER CHUNK</span><h1>正在载入执行边界</h1><p>运行资源和 Provider 容器只在 Workbench 进入浏览器。</p></section>}><M9WorkbenchSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM8Operations ? <Suspense fallback={<section className="oc-next-recovery" aria-busy="true"><span>ROUTE CHUNK</span><h1>正在载入复杂工作面</h1><p>Graph 与大表只在需要时进入浏览器。</p></section>}><M8OperationsSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /></Suspense> : isM7Assistant ? <M7AssistantSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isToday ? <M6TodaySurface route={route} onNavigate={(href) => navigate(href, false)} /> : isKnowledge ? <M6KnowledgeSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isM6System ? <M6SystemSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : isM5Space ? <M5SpaceSurface surfaceId={surface.surfaceId} route={route} onNavigate={(href) => navigate(href, false)} /> : <UnsupportedSurfaceHandoff
      title={title}
      reason="这个产品面仍在 Next 的实施队列中。迁移期可携带当前位置继续使用现有 Cockpit。"
      legacyHref={legacyHref(window.location.href, legacyOrigin)}
    />}
    <footer className="oc-next-surface__receipt"><span>{isM9Workbench ? "M9 PRODUCT" : isM8Operations ? "M8 PRODUCT" : isM7Assistant ? "M7 PRODUCT" : isM6 ? "M6 PRODUCT" : isM5Space ? "M5 PRODUCT" : "NEXT QUEUE"}</span><strong>{surface.surfaceId}</strong><small>support · {surface.support}</small></footer>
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

function MobileNavigation({ active, moreOpen, onOpenMore, moreButtonRef }: { readonly active: string; readonly moreOpen: boolean; readonly onOpenMore: () => void; readonly moreButtonRef: RefObject<HTMLButtonElement | null> }) {
  const primary = destinations.filter((item) => ["today", "assistant", "workbench", "space"].includes(item.id));
  return <nav className="oc-next-mobile-nav" aria-label="手机主要导航">
    {primary.map((item) => <AppLink key={item.id} href={item.href} current={item.id === active}><span>{item.short}</span><small>{item.label}</small></AppLink>)}
    <button ref={moreButtonRef} type="button" aria-current={active === "knowledge" || active === "system" ? "page" : undefined} aria-haspopup="dialog" aria-expanded={moreOpen} onClick={onOpenMore}><span>•••</span><small>更多</small></button>
  </nav>;
}

function ApplicationShell({ principal, onLogout }: { readonly principal: PrincipalProbe; readonly onLogout: () => void }) {
  const surface = useCurrentSurface();
  const active = activeDestination(surface.route);
  const [contextOpen, setContextOpen] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [online, setOnline] = useState(navigator.onLine);
  const moreButtonRef = useRef<HTMLButtonElement>(null);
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
  return <>
    <a className="oc-skip-link" href="#oc-next-workspace">跳到主要工作面</a>
    <F0ContextShell
      label="Cockpit Next M4 应用壳"
      globalNav={<GlobalNavigation active={active} />}
      contextNav={<ContextNavigation active={active} route={surface.route} />}
      trace={<ContextTrace segments={routeTrace(surface.route, active)} />}
      workspace={<div id="oc-next-workspace"><SurfaceWorkspace route={surface.route} active={active} onOpenContext={() => setContextOpen(true)} /></div>}
      transientLayer={contextOpen ? <MobileSheet label="上下文导航" onClose={() => setContextOpen(false)}><div className="oc-next-context-sheet">
        <button type="button" onClick={() => setContextOpen(false)} aria-label="关闭上下文导航">×</button><ContextNavigation active={active} route={surface.route} onNavigate={() => setContextOpen(false)} />
      </div></MobileSheet> : moreOpen ? <MobileSheet label="更多产品入口" onClose={() => setMoreOpen(false)}><div className="oc-next-more-sheet"><header><span>MORE / PRODUCT AREAS</span><strong>知识与系统</strong><button type="button" onClick={() => setMoreOpen(false)} aria-label="关闭更多产品入口">×</button></header>{destinations.filter((item) => item.id === "knowledge" || item.id === "system").map((item) => <AppLink key={item.id} href={item.href} current={item.id === active} onNavigate={() => setMoreOpen(false)}><span>{item.short}</span><strong>{item.label}</strong><small>{item.description}</small></AppLink>)}</div></MobileSheet> : undefined}
    />
    <p className="oc-next-mobile-network" hidden={online} role="status">当前离线；读取与写入不会被显示为成功。</p>
    <div className="oc-next-principal"><span>{principal.bypass ? "BYPASS" : principal.principal?.kind ?? "ACCOUNT"}</span><strong>{principal.user ?? principal.principal?.id ?? "unknown"}</strong><button type="button" onClick={onLogout}>退出</button></div>
    <MobileNavigation active={active} moreOpen={moreOpen} moreButtonRef={moreButtonRef} onOpenMore={() => setMoreOpen(true)} />
  </>;
}

function admissionError(error: unknown, activating: boolean): string {
  const message = error instanceof Error ? error.message : "无法完成准入，请稍后重试。";
  if (activating && message.includes("400")) return "邀请码无效、已过期或已使用，请申请新的邀请码。";
  if (message.includes("401")) return "用户名或密码不正确。";
  if (message.includes("429")) return "尝试过于频繁，请稍后再试。";
  return message;
}

function AdmissionGate({ onDone }: { readonly onDone: () => void }) {
  const [invite] = useState(() => window.location.hash.startsWith("#invite=") ? new URLSearchParams(window.location.hash.slice(1)).get("invite") ?? "" : "");
  const [mode, setMode] = useState<"login" | "activate">(invite ? "activate" : "login");
  const [user, setUser] = useState("");
  const [code, setCode] = useState(invite);
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const activating = mode === "activate";
  useEffect(() => { if (invite) window.history.replaceState(null, "", `${window.location.pathname}${window.location.search}`); }, [invite]);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (activating && password !== confirm) return setError("两次输入的密码不一致。");
    if (activating && password.length < 8) return setError("密码至少需要 8 位。");
    setBusy(true); setError("");
    try {
      if (activating) await admissionApi.activate(code.trim(), password);
      else await admissionApi.login(user.trim(), password);
      onDone();
    } catch (caught) {
      setError(admissionError(caught, activating)); setPassword(""); setConfirm("");
    } finally { setBusy(false); }
  };
  return <main className="oc-admission-gate"><form onSubmit={(event) => void submit(event)}>
    <header><span>OC / ADMISSION</span><strong>Cockpit Next</strong><p>{activating ? "使用一次性邀请码建立你的账号密码。" : "先确认身份，再恢复你离开的工作面。"}</p></header>
    {activating ? <label>邀请码<input value={code} onChange={(event) => setCode(event.target.value)} autoComplete="one-time-code" autoFocus /></label> : <label>用户名<input value={user} onChange={(event) => setUser(event.target.value)} autoComplete="username" autoFocus /></label>}
    <label>{activating ? "设置密码" : "密码"}<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} autoComplete={activating ? "new-password" : "current-password"} /></label>
    {activating ? <label>再次输入<input type="password" value={confirm} onChange={(event) => setConfirm(event.target.value)} autoComplete="new-password" /></label> : null}
    {error ? <p className="oc-admission-gate__error" role="alert">{error}</p> : null}
    <button type="submit" disabled={busy || (activating ? !code || !password || !confirm : !user || !password)}>{busy ? "正在验证…" : activating ? "激活并进入" : "进入 Cockpit"}</button>
    <button type="button" className="oc-admission-gate__mode" onClick={() => { setMode(activating ? "login" : "activate"); setError(""); }}>{activating ? "我已经有账号" : "我有一个邀请码"}</button>
  </form></main>;
}

export function CockpitNextApplication() {
  const principal = useQuery(probeQueries.principal());
  const refetchPrincipal = principal.refetch;
  useEffect(() => {
    const refresh = () => void refetchPrincipal();
    const resume = () => { if (document.visibilityState === "visible") refresh(); };
    window.addEventListener("cockpit-authentication-required", refresh);
    window.addEventListener("cockpit-platform-resume", refresh);
    document.addEventListener("visibilitychange", resume);
    return () => { window.removeEventListener("cockpit-authentication-required", refresh); window.removeEventListener("cockpit-platform-resume", refresh); document.removeEventListener("visibilitychange", resume); };
  }, [refetchPrincipal]);
  if (principal.isPending) return <main className="oc-next-recovery" aria-busy="true"><span>IDENTITY</span><h1>正在恢复工作面</h1><p>验证服务端会话后继续，不会先显示错误身份。</p></main>;
  if (principal.isError) return <main className="oc-next-recovery"><span>CONNECTION</span><h1>无法确认当前会话</h1><p>这是连接故障，不是“未登录”。当前位置仍然保留。</p><button type="button" onClick={() => void principal.refetch()}>重新连接</button><a href={legacyHref(window.location.href, legacyOrigin)}>打开现有 Cockpit</a></main>;
  if (principal.data.login_required && !principal.data.authed) return <AdmissionGate onDone={() => void principal.refetch()} />;
  return <ApplicationShell principal={principal.data} onLogout={() => { void admissionApi.logout().finally(() => void principal.refetch()); }} />;
}
