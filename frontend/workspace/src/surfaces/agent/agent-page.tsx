import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { AgentSession } from "@oc/contract/agent-records";
import type { DispatchAgent } from "@oc/contract/work-dispatch";
import { agentKnowledgeApi, agentQueries, durationLabel, instantLabel, queryKeys, reachabilityLabel, whenLabel } from "@/query";
import type { ActionTarget } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { ViewNavigation } from "@/ui";
import { navigateHandler, registerDirectActions, ResourceEmpty, ResourcePage } from "../resource";
import "./agent-surface.css";
import "./agent-page.css";

/**
 * Agent on the resource template (design 5.3). The collection has two tabs:
 * 已连接 (one card per Agent) and 接入新 Agent (the connect steps, text
 * unchanged). One Agent opens as 概况 + 会话 + 自述. Its 归档方案 wait in the
 * Review rail; its receipts come from `agent.change` notices.
 */

const CONNECTED_HREF = "/cockpit?v=agent";
const CONNECT_HREF = "/cockpit?v=agent&agent_view=connect";

function agentHref(key: string): string {
  return `/cockpit?${new URLSearchParams({ v: "agent", agent: key }).toString()}`;
}

/** An Agent the person allowed that has not declared itself yet; older servers never send one. */
const unregistered = (agent: DispatchAgent): boolean => agent.registered === false;

function idleLabel(agent: DispatchAgent): string {
  if (!agent.last_seen_at) return "还没有调用过 OC";
  return agent.idle_seconds == null ? instantLabel(agent.last_seen_at) : `${durationLabel(agent.idle_seconds)}前`;
}

function takesWork(agent: DispatchAgent): string {
  if (agent.wake_level !== "resident") return "由你提醒";
  return agent.state === "on_call" ? "托管中，自己领" : "托管暂停，由你提醒";
}

function kindLabel(agent: DispatchAgent): string {
  return unregistered(agent) ? "尚未登记" : agent.agent;
}

function belongs(session: AgentSession, agent: DispatchAgent): boolean {
  return Boolean(session.agent && (session.agent.agent_key === agent.agent_key
    || (agent.client_id && session.agent.client_id === agent.client_id)));
}

function sessionCount(sessions: readonly AgentSession[]): string {
  if (!sessions.length) return "还没归档过";
  const pending = sessions.filter((session) => session.status === "pending").length;
  return `${sessions.length} 段 · ${pending ? `${pending} 段待你批准` : "全部已处理"}`;
}

// ---- 接入新 Agent (the connect steps; wording kept from the connect drawer) ----------

function CopyText({ value, label }: { readonly value: string | null; readonly label: string }) {
  const [status, setStatus] = useState("");
  if (!value) return <p role="status">当前部署尚未提供这项接入信息。</p>;
  return <div className="oc-agent-copy"><code>{value}</code><button type="button" onClick={() => {
    void getPlatformBridge().copyText(value).then(() => setStatus("已复制"), () => setStatus("复制失败，请手动复制"));
  }}>{label}</button><span role="status">{status}</span></div>;
}

function ConnectSteps({ onDone }: { readonly onDone: () => void }) {
  const setup = useQuery(agentQueries.setupInstruction());
  return <section className="oc-agent-connect" aria-label="接入 Agent"><h2>让 Agent 接入 OC</h2>
    <p>接入只有两样东西：一个 MCP 地址，和你在浏览器里同意一次。不需要在 Agent 那台机器上安装 OC，OC 也不发现、不安装、不启动 Agent。</p>
    {setup.isPending ? <p role="status">正在读取所选 OC 的地址…</p> : null}
    {setup.data ? <>
      {setup.data.commands.map((command) => <section key={command.id} className="oc-agent-setup-command" data-agent={command.id}>
        <h3>{command.label}</h3>
        <CopyText value={command.lines.join("\n")} label="复制命令" />
        <p>{command.then}</p>
      </section>)}
      <section className="oc-agent-setup-command" data-agent="other">
        <h3>其他支持 MCP 的 Agent</h3>
        <p>把这句话发给它，它会自己完成连接：</p>
        <CopyText value={setup.data.instruction} label="复制给 Agent" />
      </section>
      <a href={setup.data.setupUrl}>查看完整接入说明</a>
    </> : setup.isPending ? null : <CopyText value={null} label="复制命令" />}
    <p>你同意之后，这个 Agent 立刻出现在这里。有任务要它做时，在这个 Agent 里说“去 OC 领任务”即可。</p>
    <button type="button" onClick={onDone}>完成</button>
  </section>;
}

// ---- collection -------------------------------------------------------------------

function AgentCard({ agent, sessions, onOpen }: {
  readonly agent: DispatchAgent; readonly sessions: readonly AgentSession[]; readonly onOpen: () => void;
}) {
  const pending = unregistered(agent);
  return <article className="oc-agent-card" data-agent-row={agent.agent_key} data-state={agent.state} data-registered={pending ? "false" : undefined}>
    <header>
      <button type="button" className="oc-agent-card__title" onClick={onOpen}>
        <i aria-hidden>{(agent.label || agent.agent).slice(0, 1).toUpperCase()}</i>
        <span><strong>{agent.label || agent.agent}</strong><small>{kindLabel(agent)}</small></span>
      </button>
      <span className="oc-agent-chip" data-state={agent.state}>{pending ? "已连接" : reachabilityLabel(agent.state)}</span>
    </header>
    {pending ? <p className="oc-agent-card__note">你已经允许它连接。它还没有告诉 OC 自己是哪一种 Agent。</p> : null}
    <dl>
      <div><dt>所在电脑</dt><dd>{agent.machine_label ?? agent.machine ?? "—"}</dd></div>
      <div><dt>最近调用</dt><dd>{idleLabel(agent)}</dd></div>
      <div><dt>领任务</dt><dd>{pending ? "尚未登记" : takesWork(agent)}</dd></div>
      <div><dt>会话</dt><dd>{sessionCount(sessions)}</dd></div>
    </dl>
  </article>;
}

// ---- object -------------------------------------------------------------------------

const STATUS_TONE: Readonly<Record<AgentSession["status"], string>> = { pending: "waiting", archived: "done", not_archived: "muted" };

function SessionRows({ sessions, pending }: { readonly sessions: readonly AgentSession[]; readonly pending: boolean }) {
  if (pending) return <p className="oc-resource-muted">正在读取会话…</p>;
  if (!sessions.length) return <ResourceEmpty title="还没有归档过会话" />;
  return <ol className="oc-agent-sessions">{sessions.map((session) => {
    const pages = session.outputs.filter((output) => output.kind === "page").length;
    const drafts = session.outputs.filter((output) => output.kind === "team_draft").length;
    const made = [pages ? `${pages} 页` : "", drafts ? `${drafts} 份团队草案` : ""].filter(Boolean).join("、");
    return <li key={session.session_ref} data-session={session.session_ref}>
      <div><strong>{session.title}</strong>
        <small>{session.summary}{made ? ` · ${session.status === "archived" ? "产出" : "将产出"} ${made}` : ""}</small></div>
      <span>{whenLabel(session.session_at || session.created_at)}</span>
      <span>{session.project ?? "—"}</span>
      <span className="oc-agent-status" data-tone={STATUS_TONE[session.status]}>{session.status_label}</span>
    </li>;
  })}</ol>;
}

function SelfDescription({ clientId }: { readonly clientId: string }) {
  const self = useQuery({
    queryKey: queryKeys.agent.selfDescription(clientId), enabled: Boolean(clientId), staleTime: 10_000, retry: false,
    queryFn: ({ signal }) => agentKnowledgeApi.selfDescription(clientId, signal),
  });
  if (!clientId) return <p className="oc-resource-muted">这个 Agent 还没有登记连接，读不到它的自述。</p>;
  if (self.isPending) return <p className="oc-resource-muted">正在读取自述…</p>;
  if (self.isError && !self.data) return <p role="alert">自述暂时读不到。</p>;
  if (!self.data.exists) return <ResourceEmpty title="它还没有写过自述" />;
  return <dl className="oc-agent-self">
    <div><dt>会什么</dt><dd>{self.data.skills || "没有写"}</dd></div>
    <div><dt>连着什么</dt><dd>{self.data.connections || "没有写"}</dd></div>
  </dl>;
}

function AgentObject({ agent, sessions, pending }: {
  readonly agent: DispatchAgent; readonly sessions: readonly AgentSession[]; readonly pending: boolean;
}) {
  const clientId = agent.client_id ?? sessions.find((session) => session.agent?.client_id)?.agent?.client_id ?? "";
  const self = useQuery({
    queryKey: queryKeys.agent.selfDescription(clientId), enabled: Boolean(clientId), staleTime: 10_000, retry: false,
    queryFn: ({ signal }) => agentKnowledgeApi.selfDescription(clientId, signal),
  });
  const waiting = unregistered(agent);
  return <article className="oc-agent-object" aria-labelledby="agent-object-title">
    <header className="oc-agent-object__head">
      <div className="oc-agent-object__title">
        <i aria-hidden>{(agent.label || agent.agent).slice(0, 1).toUpperCase()}</i>
        <h1 id="agent-object-title" tabIndex={-1} data-restoration-key="surface-title">{agent.label || agent.agent}</h1>
        <span className="oc-agent-chip" data-state={agent.state}>{waiting ? "已连接" : reachabilityLabel(agent.state)}</span>
      </div>
      <dl className="oc-agent-facts">
        <div><dt>种类</dt><dd>{kindLabel(agent)}</dd></div>
        <div><dt>所在电脑</dt><dd>{agent.machine_label ?? agent.machine ?? "—"}</dd></div>
        <div><dt>最近调用</dt><dd>{idleLabel(agent)}</dd></div>
        <div><dt>领任务</dt><dd>{waiting ? "尚未登记" : takesWork(agent)}</dd></div>
        {waiting ? <div><dt>允许连接</dt><dd>{instantLabel(agent.connected_at)}</dd></div>
          : <div><dt>服务的项目</dt><dd>{agent.projects.length ? agent.projects.join("、") : "全部可见项目"}</dd></div>}
      </dl>
      {waiting ? <p className="oc-resource-muted">它还没有登记自己，所以 OC 不知道它是哪一种 Agent。在这个 Agent 里说“请调用 work/claim/register-agent 登记你自己”，这里就会补全。要收回这次允许，请到「成员与凭证」撤销它的连接。</p>
        : <p className="oc-resource-muted">{agent.wake_level === "resident"
          ? (agent.state === "on_call" ? "它所在的电脑正在托管，有任务时会自己领取并推进。" : "它所在的电脑当前没有在托管；恢复之前，任务需要你来推进。")
          : "有任务要它做时，在这个 Agent 里说“去 OC 领任务”。OC 不会叫醒它，它也不需要为 OC 设置定时任务。"}</p>}
    </header>
    <section className="oc-agent-section" aria-labelledby="agent-sessions-title">
      <h2 id="agent-sessions-title">会话 <small>OC 只保存概括和提炼出的资料，不保存对话全文</small></h2>
      <SessionRows sessions={sessions} pending={pending} />
    </section>
    <section className="oc-agent-section" aria-labelledby="agent-self-title">
      <h2 id="agent-self-title">自述 <small>{self.data?.modified_at ? `它上次盘点时自己报告的 · ${whenLabel(self.data.modified_at)}` : "它盘点时自己报告的"}</small></h2>
      <SelfDescription clientId={clientId} />
    </section>
  </article>;
}

// ---- page ---------------------------------------------------------------------------

export function AgentPage({ surfaceId, route, onNavigate }: {
  readonly surfaceId: string; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void;
}) {
  const connect = surfaceId === "agent.connect";
  const dispatch = useQuery(agentQueries.dispatch());
  const sessions = useQuery({
    queryKey: queryKeys.agent.sessions(""), staleTime: 10_000, retry: false,
    queryFn: ({ signal }) => agentKnowledgeApi.sessions("", signal, 200),
  });
  const agents = dispatch.data?.agents ?? [];
  const selected = connect ? undefined : agents.find((row) => row.agent_key === route.params.agent);
  const key = connect ? "" : route.params.agent ?? "";
  const target: ActionTarget | undefined = key ? { kind: "agent", id: key, title: selected ? selected.label || selected.agent : key } : undefined;
  const all = sessions.data?.sessions ?? [];

  useEffect(() => registerDirectActions("agent", { "agent.connect": navigateHandler(() => CONNECT_HREF) }), []);

  const tabs = <ViewNavigation label="Agent 视图" current={connect ? "connect" : "connected"} onNavigate={onNavigate} items={[
    { id: "connected", label: dispatch.data ? `已连接 ${agents.length}` : "已连接", href: CONNECTED_HREF },
    { id: "connect", label: "接入新 Agent", href: CONNECT_HREF },
  ]} />;

  const cards = dispatch.isPending ? <p className="oc-resource-muted" aria-busy="true">正在读取已接入的 Agent…</p>
    : dispatch.isError && !dispatch.data ? <div role="alert" className="oc-agent-state"><p>Agent 连接暂时读不到。已有接入不会因此被删除，也不会被显示成“没有”。</p>
      <button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></div>
    : !agents.length ? <ResourceEmpty title="尚未接入 Agent"><p>接入只需要一个 MCP 地址和你在浏览器里同意一次。</p>
      <button type="button" onClick={() => onNavigate(CONNECT_HREF)}>查看接入方式</button></ResourceEmpty>
    : <section className="oc-agent-cards" aria-label="已接入的 Agent">{agents.map((agent) =>
      <AgentCard key={agent.agent_key} agent={agent} sessions={all.filter((session) => belongs(session, agent))} onOpen={() => onNavigate(agentHref(agent.agent_key))} />)}</section>;

  const collection = key
    ? <nav className="oc-agent-list" aria-label="全部 Agent">
      <button type="button" className="quiet" onClick={() => onNavigate(CONNECTED_HREF)}>← 全部 Agent</button>
      {agents.map((agent) => <button type="button" key={agent.agent_key} data-agent-row={agent.agent_key}
        aria-current={agent.agent_key === key || undefined} onClick={() => onNavigate(agentHref(agent.agent_key))}>
        <i aria-hidden>{(agent.label || agent.agent).slice(0, 1).toUpperCase()}</i>{agent.label || agent.agent}</button>)}
    </nav>
    : <>
      <header className="oc-agent-head"><h1 tabIndex={-1} data-restoration-key="surface-title">Agent</h1>
        <span>{dispatch.data ? `${agents.length} 个 Agent 连着你的 OC${agents.some(unregistered) ? ` · 其中 ${agents.filter(unregistered).length} 个尚未登记` : ""}` : ""}</span></header>
      {tabs}
      {connect ? <ConnectSteps onDone={() => onNavigate(CONNECTED_HREF)} /> : cards}
    </>;

  const object = !key ? null
    : selected ? <AgentObject agent={selected} sessions={all.filter((session) => belongs(session, selected))} pending={sessions.isPending} />
    : dispatch.isPending ? <p className="oc-agent-state oc-resource-muted" aria-busy="true">正在读取 Agent…</p>
    : <div className="oc-agent-state" role="alert"><p>找不到这个 Agent，它的连接可能已被撤销。</p>
      <button type="button" onClick={() => onNavigate(CONNECTED_HREF)}>回到全部 Agent</button></div>;

  return <ResourcePage module="agent" target={target} label="Agent" onNavigate={onNavigate}
    scope={target?.title ?? "全部 Agent"} collection={collection} object={object} />;
}
