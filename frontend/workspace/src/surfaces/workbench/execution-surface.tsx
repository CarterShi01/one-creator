import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import { F9EmbeddedWorkbench } from "@/floorplans";
import { IdentityBand } from "@/ui";
import { probeQueries, runtimeQueries, systemQueries } from "@/query";
import { beginProviderSso, normalizeProviderOrigin, providerSessionId, providerSessionUrl, providerSsoEnabled, providerSsoReady, resetProviderSso } from "@/platform/provider-boundary";
import { getPlatformBridge } from "@/platform/runtime";
import { WORKSPACE_HOME_PATH } from "@/platform/product-entry";

type FrameState = "loading" | "entered" | "slow" | "offline";
type ExecutionEntry = "agent.runtime" | "agent.automation" | "project.task" | "agent.connections" | "today";

export function WorkbenchExecutionSurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const principal = useQuery(probeQueries.principal());
  const setup = useQuery(systemQueries.connectionSetup());
  const center = useQuery({ ...runtimeQueries.center(), enabled: Boolean(providerSessionId(route.params.session)) });
  const principalId = principal.data?.authed ? principal.data.principal?.id ?? "" : "";
  const providerOrigin = normalizeProviderOrigin(setup.data?.provider_url ?? import.meta.env.VITE_OMNIGENT_WORKBENCH_URL);
  const sessionId = providerSessionId(route.params.session);
  const providerUrl = providerOrigin ? providerSessionUrl(providerOrigin, sessionId) : null;
  const session = center.data?.sessions.find((row) => row.ref === sessionId);
  const canUseWorkbench = principal.data?.principal?.permissions?.includes("runtime.workbench") === true;
  const ssoEnabled = setup.data?.sso_enabled ?? providerSsoEnabled();
  const ssoNeeded = ssoEnabled && !providerSsoReady(principalId, providerOrigin ?? "", Date.now(), ssoEnabled);
  const [handoffError, setHandoffError] = useState(false);
  const platform = getPlatformBridge(); const externalOnly = !platform.capabilities.embeddedWorkbench;
  const [frameKey, setFrameKey] = useState(0); const [frameState, setFrameState] = useState<FrameState>(navigator.onLine ? "loading" : "offline");
  useEffect(() => {
    // A host that cannot embed the Workbench opens it in the system browser,
    // which performs its own sign-in; no in-page SSO hop happens here.
    if (!externalOnly && providerOrigin && principalId && canUseWorkbench && ssoNeeded) {
      if (!beginProviderSso(principalId, providerOrigin)) setHandoffError(true);
    }
  }, [externalOnly, providerOrigin, principalId, canUseWorkbench, ssoNeeded]);
  useEffect(() => {
    if (ssoNeeded || !providerUrl) return;
    setFrameState(navigator.onLine ? "loading" : "offline");
    const slow = window.setTimeout(() => setFrameState((value) => value === "loading" ? "slow" : value), 12_000);
    const offline = () => setFrameState("offline"); const online = () => { setFrameState("loading"); setFrameKey((value) => value + 1); };
    window.addEventListener("offline", offline); window.addEventListener("online", online);
    return () => { clearTimeout(slow); window.removeEventListener("offline", offline); window.removeEventListener("online", online); };
  }, [providerUrl, frameKey, ssoNeeded]);
  const entry: ExecutionEntry | undefined = route.params.entry === "agent.runtime" || route.params.entry === "agent.automation" || route.params.entry === "project.task" || route.params.entry === "agent.connections" || route.params.entry === "today"
    ? route.params.entry
    : undefined;
  const project = session?.context.project ?? route.params.project;
  const task = session?.context.task_id ?? route.params.task;
  const taskHref = project && task ? `/cockpit?v=map&kind=projects&obj=${encodeURIComponent(`project:${project}`)}&ptab=work&task=${encodeURIComponent(task)}` : null;
  const parent = { href: "/cockpit?v=agent", label: "返回运行中心", restorationKey: "runtime-center-title" } as const;
  const returnTo = entry === "agent.connections"
    ? { href: "/cockpit?v=agent&agent_view=connections", label: "返回 Agent 与连接", restorationKey: "agent-connections-title" }
    : entry === "today"
    ? { href: WORKSPACE_HOME_PATH, label: "返回待我处理", restorationKey: "today-title" }
    : entry === "project.task" && taskHref
    ? { href: taskHref, label: `返回 Task #${task}`, restorationKey: `task:${task}` }
    : entry === "agent.automation"
      ? { href: "/cockpit?v=agent&agent_view=automation", label: "返回自动化", restorationKey: sessionId ? `session:${sessionId}` : "runtime-center-title" }
    : entry === "agent.runtime"
      ? { href: parent.href, label: "返回全部现场", restorationKey: sessionId ? `session:${sessionId}` : parent.restorationKey }
      : undefined;
  const exit = returnTo ?? parent;
  const reload = () => { setFrameState("loading"); setFrameKey((value) => value + 1); };
  if (!providerOrigin || !providerUrl) return <section className="oc-m9-state" role="alert"><span>AGENT WORKSPACE</span><h1>Agent 工作区尚未配置</h1><p>管理员需要配置浏览器可访问的安全运行地址。当前位置已经保留。</p><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (principal.isPending) return <section className="oc-m9-state" role="status"><h1>正在确认 OC 身份</h1></section>;
  if (principal.isError || !principalId || !canUseWorkbench) return <section className="oc-m9-state" role="alert"><h1>无法确认执行现场权限</h1><p>需要有效的 OC 登录及 runtime.workbench 权限；不会借用后台服务账号。</p><button type="button" onClick={() => void principal.refetch()}>重新检查身份</button><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (handoffError) return <section className="oc-m9-state" role="alert"><h1>无法保存登录返回位置</h1><p>请允许此站点的会话存储后重新进入。没有发起循环跳转，也没有把后台凭据交给浏览器。</p><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  if (ssoNeeded) return <section className="oc-m9-state" role="status" aria-live="polite"><span>SECURE CONNECTION</span><h1>正在连接 Agent 工作区</h1><p>OC 会保留当前现场和返回位置，登录密码不会交给工作区。</p></section>;
  if (externalOnly) return <section className="oc-m9-state oc-m10-provider-handoff"><span>AGENT WORKSPACE</span><h1>在安全浏览器中继续</h1><p>OC 会保留当前 Task 和现场；终端与文件将在系统浏览器中打开。</p><button type="button" onClick={() => void platform.openExternal(providerUrl)}>打开 Agent 工作区</button><button type="button" onClick={() => onNavigate(exit.href)}>{exit.label}</button></section>;
  const reconnect = () => { resetProviderSso(); if (!beginProviderSso(principalId, providerOrigin)) setHandoffError(true); };
  const machine = session?.machine_name ?? session?.machine_ref?.replace(/^machine:\/\//, "") ?? "机器待确认";
  const rawAgent = session?.agent_name ?? session?.agent_ref?.replace(/^agent:\/\//, "") ?? "Agent 待确认";
  const agent = rawAgent.toLowerCase().includes("claude") ? "Claude" : rawAgent.toLowerCase().includes("codex") ? "Codex" : rawAgent.toLowerCase().includes("pi") ? "Pi" : rawAgent;
  const context = project && task ? `${project} · Task #${task}` : project ? project : "临时现场";
  return <F9EmbeddedWorkbench label="OC Agent 执行现场" state="normal" route={{ canonicalHref: "/cockpit?v=agent&agent_view=execution", detailParam: "session", restorationKey: "provider-boundary-title", parent, ...(returnTo ? { returnTo } : {}) }} onNavigate={onNavigate}
    identity={<IdentityBand eyebrow="Agent · Execution" title="执行现场" meta={<span>{sessionId ? `现场 ${sessionId.slice(-8)}` : "新建或选择现场"} · {machine} · {agent}</span>} />}
primary={<section className="oc-m9-provider" id="provider-boundary-title" tabIndex={-1}><header><div className="oc-m9-provider-context"><span>当前现场</span><strong>{context}</strong><small>{machine} · {agent}{sessionId ? ` · Session ${sessionId.slice(-8)}` : ""}</small>{taskHref && entry !== "project.task" ? <a href={taskHref} onClick={(event) => { event.preventDefault(); onNavigate(taskHref); }}>查看关联 Task #{task} →</a> : null}</div><nav aria-label="执行现场操作"><button type="button" onClick={reload}>重新载入</button>{ssoEnabled ? <button type="button" onClick={reconnect}>重新连接</button> : null}<a href={providerUrl} target="_blank" rel="noopener noreferrer">在新窗口打开 ↗</a></nav></header>
      {frameState === "slow" ? <aside className="oc-m9-provider-warning" role="status"><strong>连接超过 12 秒</strong><p>可以重新载入或在新窗口打开，当前 OC 位置不会丢失。</p></aside> : null}
      {frameState === "offline" ? <aside className="oc-m9-provider-warning" role="alert"><strong>网络已断开</strong><p>恢复网络后会重新连接 Agent 工作区。</p></aside> : null}
      <div className="oc-m9-provider-frame"><iframe key={`${providerUrl}:${frameKey}`} src={providerUrl} title="OC Agent 执行现场" onLoad={() => setFrameState("entered")} allow="clipboard-read; clipboard-write; fullscreen" sandbox="allow-downloads allow-forms allow-modals allow-popups allow-popups-to-escape-sandbox allow-same-origin allow-scripts" referrerPolicy="strict-origin" /></div>
    </section>}
  />;
}
