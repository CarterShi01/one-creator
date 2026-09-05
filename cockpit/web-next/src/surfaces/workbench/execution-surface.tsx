import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import { F9EmbeddedWorkbench } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { probeQueries } from "@/query";
import { beginProviderSso, normalizeProviderOrigin, providerSessionId, providerSessionUrl, providerSsoEnabled, providerSsoReady, resetProviderSso } from "@/platform/provider-boundary";
import { getPlatformBridge } from "@/platform/runtime";

type FrameState = "loading" | "entered" | "slow" | "offline";
type ExecutionEntry = "runtime.live" | "project.task" | "system.connections";

export function WorkbenchExecutionSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const principal = useQuery(probeQueries.principal());
  const principalId = principal.data?.authed ? principal.data.principal?.id ?? "" : "";
  const providerOrigin = normalizeProviderOrigin(import.meta.env.VITE_OMNIGENT_WORKBENCH_URL);
  const sessionId = providerSessionId(route.params.session);
  const providerUrl = providerOrigin ? providerSessionUrl(providerOrigin, sessionId) : null;
  const canUseWorkbench = principal.data?.principal?.permissions?.includes("runtime.workbench") === true;
  const ssoNeeded = providerSsoEnabled() && !providerSsoReady(principalId, providerOrigin ?? "");
  const [handoffError, setHandoffError] = useState(false);
  const platform = getPlatformBridge(); const externalOnly = !platform.capabilities.embeddedWorkbench;
  const [frameKey, setFrameKey] = useState(0); const [frameState, setFrameState] = useState<FrameState>(navigator.onLine ? "loading" : "offline"); const frameRef = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    if (providerOrigin && principalId && canUseWorkbench && ssoNeeded) {
      if (!beginProviderSso(principalId, providerOrigin)) setHandoffError(true);
    }
  }, [providerOrigin, principalId, canUseWorkbench, ssoNeeded]);
  useEffect(() => {
    if (ssoNeeded || !providerUrl) return;
    setFrameState(navigator.onLine ? "loading" : "offline");
    const slow = window.setTimeout(() => setFrameState((value) => value === "loading" ? "slow" : value), 12_000);
    const offline = () => setFrameState("offline"); const online = () => { setFrameState("loading"); setFrameKey((value) => value + 1); };
    window.addEventListener("offline", offline); window.addEventListener("online", online);
    return () => { clearTimeout(slow); window.removeEventListener("offline", offline); window.removeEventListener("online", online); };
  }, [providerUrl, frameKey, ssoNeeded]);
  const entry: ExecutionEntry | undefined = route.params.entry === "runtime.live" || route.params.entry === "project.task" || route.params.entry === "system.connections"
    ? route.params.entry
    : undefined;
  const taskHref = route.params.project && route.params.task ? `/?v=map&kind=projects&obj=${encodeURIComponent(`project:${route.params.project}`)}&ptab=work&task=${encodeURIComponent(route.params.task)}` : null;
  const parent = { href: "/?v=workbench", label: "返回运行中心", restorationKey: "runtime-center-title" } as const;
  const returnTo = entry === "system.connections"
    ? { href: "/?v=onboarding&connection_view=machines", label: "返回开发机接入", restorationKey: "machine-connection-title" }
    : entry === "project.task" && taskHref
    ? { href: taskHref, label: `返回 Task #${route.params.task}`, restorationKey: `task:${route.params.task}` }
    : entry === "runtime.live"
      ? { href: parent.href, label: "返回活跃现场", restorationKey: sessionId ? `session:${sessionId}` : parent.restorationKey }
      : undefined;
  const exit = returnTo ?? parent;
  const reload = () => { setFrameState("loading"); setFrameKey((value) => value + 1); };
  if (!providerOrigin || !providerUrl) return <section className="oc-m9-state" role="alert"><span>PROVIDER CONFIGURATION</span><h1>执行 Provider 尚未配置</h1><p>需要一个浏览器可直接访问、无凭据、无 query 的独立 HTTPS origin。不会用空 iframe 表示成功。</p><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (principal.isPending) return <section className="oc-m9-state" role="status"><h1>正在确认 OC 身份</h1></section>;
  if (principal.isError || !principalId || !canUseWorkbench) return <section className="oc-m9-state" role="alert"><h1>无法确认执行台权限</h1><p>需要有效的 OC 登录及 runtime.workbench 权限；不会借用后台服务账号。</p><button type="button" onClick={() => void principal.refetch()}>重新检查身份</button><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (handoffError) return <section className="oc-m9-state" role="alert"><h1>无法保存登录返回位置</h1><p>请允许此站点的会话存储后重新进入。没有发起循环跳转，也没有把后台凭据交给浏览器。</p><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (ssoNeeded) return <section className="oc-m9-state" role="status" aria-live="polite"><span>SECURE HANDOFF</span><h1>正在建立 Provider 登录态</h1><p>Task、Session 和返回位置保存在当前浏览器 Session；密码不会进入 Cockpit。</p></section>;
  if (externalOnly) return <section className="oc-m9-state oc-m10-provider-handoff"><span>IOS PROVIDER HANDOFF</span><h1>在安全浏览器中继续执行</h1><p>iOS 容器保留 Cockpit 的 Task 与 Session 上下文；Omnigent 的登录、终端和文件在系统浏览器中完成，避免嵌套 WebView 的 Cookie、键盘和下载风险。</p><button type="button" onClick={() => void platform.openExternal(providerUrl)}>打开 Omnigent</button><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  const host = new URL(providerOrigin).host;
  const reconnect = () => { resetProviderSso(); if (!beginProviderSso(principalId, providerOrigin)) setHandoffError(true); };
  return <F9EmbeddedWorkbench label="Omnigent provider workbench" state="normal" route={{ canonicalHref: "/?v=workbench&workbench=execution", detailParam: "session", restorationKey: "provider-boundary-title", parent, ...(returnTo ? { returnTo } : {}) }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Workbench · Execution" title="执行现场边界" meta={<span>{sessionId ? `Session ${sessionId}` : "Provider home"} · {host}</span>} />}
primary={<section className="oc-m9-provider" id="provider-boundary-title" tabIndex={-1}><header><div className="oc-m9-provider-context"><span>COCKPIT CONTEXT</span><strong>{route.params.project ? `${route.params.project} / Task #${route.params.task ?? "unknown"}` : "未绑定 Task 的现场"}</strong><small>{route.params.origin ?? "manual"}{route.params.lane ? ` · ${route.params.lane}` : ""}</small>{taskHref && entry !== "project.task" ? <a href={taskHref} onClick={(event) => { event.preventDefault(); onNavigate(taskHref); }}>查看关联 Task #{route.params.task} →</a> : null}</div><nav aria-label="执行现场边界操作"><button type="button" onClick={reload}>重载入口</button>{providerSsoEnabled() ? <button type="button" onClick={reconnect}>重新接入</button> : null}<a href={providerUrl} target="_blank" rel="noopener noreferrer">独立打开 ↗</a></nav></header>
      {frameState === "slow" ? <aside className="oc-m9-provider-warning" role="status"><strong>连接超过 12 秒</strong><p>这不是成功态。可重载入口或独立打开，当前 Cockpit URL 不会丢失。</p></aside> : null}
      {frameState === "offline" ? <aside className="oc-m9-provider-warning" role="alert"><strong>网络已断开</strong><p>恢复网络后会重新创建 Provider 边界。</p></aside> : null}
      <div className="oc-m9-provider-frame"><div className="oc-m9-provider-label"><span>OMNIGENT-OWNED WORKBENCH</span><small>direct browser connection · no Cockpit API relay</small></div><iframe ref={frameRef} key={`${providerUrl}:${frameKey}`} src={providerUrl} title="Omnigent 执行台" onLoad={() => setFrameState("entered")} allow="clipboard-read; clipboard-write; fullscreen" sandbox="allow-downloads allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts" referrerPolicy="strict-origin" /></div>
      <footer><button type="button" onClick={() => frameRef.current?.focus()}>进入 Provider 键盘焦点</button><button type="button" onClick={(event) => event.currentTarget.closest(".oc-floorplan")?.querySelector<HTMLElement>(".oc-floorplan__back")?.focus()}>退出到 Cockpit 工具栏</button><span>上传、下载、剪贴板与内部链接由 iframe sandbox/permission policy 约束。</span></footer>
    </section>}
    evidence={<EvidenceFooter items={[{ label: "Owner", value: "Omnigent / 用户登录" }, { label: "Transport", value: "browser direct" }, { label: "Cockpit", value: "不借用后台凭据" }]} />} />;
}
