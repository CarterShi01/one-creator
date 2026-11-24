import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { AgentSession } from "@oc/contract/agent-records";
import type { DispatchAgent } from "@oc/contract/work-dispatch";
import { agentApi, agentKnowledgeApi, agentQueries, allowedAccess, durationLabel, instantLabel, queryKeys, reachabilityLabel, whenLabel } from "@/query";
import type { ActionTarget, AllowedAccess } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { ViewNavigation } from "@/ui";
import { navigateHandler, registerDirectActions, ResourceEmpty, ResourcePage } from "../resource";
import type { DirectActionContext, DirectActionHandler } from "../resource";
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
  if (agent.wake_level !== "resident") return "有活时你提醒它";
  return agent.state === "on_call" ? "它自己来领" : "托管暂停，有活时你提醒它";
}

/** The sentence an unregistered Agent needs to tell OC what it is. */
const REGISTER_SENTENCE = "请调用 OC 的 work/claim/register-agent 登记你自己。";

function kindLabel(agent: DispatchAgent): string {
  // An unregistered Agent's kind comes from its OAuth client name, else 种类未知 (05-F9).
  if (!unregistered(agent)) return agent.agent;
  return agent.agent && agent.agent !== "unknown" ? `尚未登记 · ${agent.agent}` : "尚未登记 · 种类未知";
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
      <section className="oc-agent-setup-command" data-agent="after-connect">
        <h3>连接成功后</h3>
        <p>再把这句话发给 Agent，让它完成登记；以后 OC 会按你的账号权限实时决定它能访问哪些项目。</p>
        <CopyText value={setup.data.afterConnect} label="复制登记指引" />
      </section>
      <a href={setup.data.setupUrl}>查看完整接入说明</a>
    </> : setup.isPending ? null : <CopyText value={null} label="复制命令" />}
    <p>你同意之后，这个 Agent 会先出现在「已连接」里；完成登记后，它才会按你的账号权限访问项目。</p>
    <button type="button" onClick={onDone}>完成</button>
  </section>;
}

const ACCESS_KIND: Readonly<Record<AllowedAccess["kind"], string>> = { agent: "Agent", device: "这台电脑上的 OC 应用", key: "旧的程序访问" };

/**
 * 已允许 (08-C6, CN-N1, 06-F5): what may act as you. An OAuth Agent is one line
 * per client and is disconnected; a desktop session or an older program key is
 * revoked on its own. Either takes effect at once.
 */
function AllowedList({ agents }: { readonly agents: readonly DispatchAgent[] }) {
  const queryClient = useQueryClient();
  const access = useQuery(agentQueries.access());
  const [confirm, setConfirm] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const names = new Map(agents.filter((agent) => agent.client_id).map((agent) => [agent.client_id as string, agent.label || agent.agent]));
  const lines = access.data ? allowedAccess(access.data, names) : [];
  const end = async (line: AllowedAccess) => {
    try {
      if (line.kind === "agent") await agentApi.disconnect(line.ref);
      else await agentApi.revokeCredential(line.kind === "device" ? "app_session" : "hand", line.ref);
      setNote(`已撤销「${line.name}」，立即生效。`);
    } catch (error) {
      setNote(error instanceof Error && error.message ? error.message : "没有撤销，请稍后重试。");
    }
    setConfirm(null);
    await Promise.all([queryClient.invalidateQueries({ queryKey: queryKeys.agent.access() }),
      queryClient.invalidateQueries({ queryKey: queryKeys.agent.dispatch() })]);
  };
  return <section className="oc-agent-allowed" aria-labelledby="agent-allowed-title">
    <h2 id="agent-allowed-title">已允许</h2>
    <p className="oc-resource-muted">这些 Agent 和设备现在可以代表你使用 OC。撤销立即生效，其他的不受影响。</p>
    {access.isPending ? <p className="oc-resource-muted" aria-busy="true">正在读取…</p>
      : access.isError && !access.data ? <p role="alert">已允许的列表暂时读不到。</p>
      : !lines.length ? <p className="oc-resource-muted">还没有允许任何 Agent 或设备。</p>
      : <ul>{lines.map((line) => <li key={line.id} data-access={line.kind}>
        <span><strong>{line.name}</strong><small>{ACCESS_KIND[line.kind]} · 允许于 {instantLabel(line.since)} · 最近使用 {line.lastUsed ? instantLabel(line.lastUsed) : "还没有"}</small></span>
        {confirm === line.id
          ? <span><button type="button" className="danger" onClick={() => { void end(line); }}>{line.kind === "agent" ? "确认断开" : "确认撤销"}</button>
            <button type="button" className="quiet" onClick={() => setConfirm(null)}>取消</button></span>
          : <button type="button" onClick={() => setConfirm(line.id)}>{line.kind === "agent" ? "断开" : "撤销"}</button>}
      </li>)}</ul>}
    <p role="status">{note}</p>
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
    const tasks = session.outputs.filter((output) => output.kind === "task").length;
    const made = [pages ? `${pages} 页` : "", drafts ? `${drafts} 份团队草案` : "", tasks ? `${tasks} 个任务` : ""].filter(Boolean).join("、");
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

function AgentObject({ agent, sessions, pending, onDisconnect, note }: {
  readonly agent: DispatchAgent; readonly sessions: readonly AgentSession[]; readonly pending: boolean;
  readonly onDisconnect: () => void; readonly note: string;
}) {
  const clientId = agent.client_id ?? sessions.find((session) => session.agent?.client_id)?.agent?.client_id ?? "";
  const self = useQuery({
    queryKey: queryKeys.agent.selfDescription(clientId), enabled: Boolean(clientId), staleTime: 10_000, retry: false,
    queryFn: ({ signal }) => agentKnowledgeApi.selfDescription(clientId, signal),
  });
  const waiting = unregistered(agent);
  const [confirming, setConfirming] = useState(false);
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
      {waiting ? <div className="oc-resource-muted">
        <p>它还没有登记自己，所以 OC 不知道它是哪一种 Agent。把这句话发给它，这里就会补全：</p>
        <CopyText value={REGISTER_SENTENCE} label="复制给 Agent" />
        {confirming
          ? <p>断开后它的访问立即失效，你的其他 Agent 和设备不受影响。
            <button type="button" className="danger" onClick={onDisconnect}>确认断开</button>
            <button type="button" className="quiet" onClick={() => setConfirming(false)}>取消</button></p>
          : <p>不想让它再连接 OC？<button type="button" onClick={() => setConfirming(true)}>断开</button></p>}
        {note ? <p role="alert">{note}</p> : null}
      </div>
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

function RenameForm({ agent, onDone }: { readonly agent: DispatchAgent; readonly onDone: (text: string | null) => void }) {
  const [name, setName] = useState(agent.label || "");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setBusy(true);
    try {
      const result = await agentApi.rename(agent.client_id ?? "", name);
      onDone(result.ok ? `已改名为「${result.label}」` : null);
    } catch (failure) {
      setError(failure instanceof Error && failure.message ? failure.message : "没有改成，请稍后重试。");
      setBusy(false);
    }
  };
  return <form onSubmit={(event) => { void submit(event); }}>
    <label>名字<input value={name} maxLength={80} onChange={(event) => setName(event.target.value)} autoFocus /></label>
    <p className="oc-resource-muted">只改你在 OC 里看到的名字；留空就用它自己登记的名字。</p>
    {error ? <p role="alert">{error}</p> : null}
    <button type="submit" disabled={busy}>保存</button>
  </form>;
}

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

  const queryClient = useQueryClient();
  const live = useRef({ selected });
  live.current = { selected };
  useEffect(() => {
    const current = (context: DirectActionContext): DispatchAgent | null => {
      const agent = live.current.selected;
      if (!agent) { context.notify("先选中一个 Agent。", true); return null; }
      if (!agent.client_id) {
        context.notify("它不是通过 MCP 登录接入的：到「接入新 Agent」的已允许列表里撤销它的访问。", true);
        return null;
      }
      return agent;
    };
    const refresh = () => queryClient.invalidateQueries({ queryKey: queryKeys.agent.dispatch() });
    const handlers: Record<string, DirectActionHandler> = {
      "agent.connect": navigateHandler(() => CONNECT_HREF),
      "agent.rename": (context) => {
        const agent = current(context);
        if (!agent) return;
        context.open(`给「${agent.label || agent.agent}」改名`, (close) => <RenameForm agent={agent}
          onDone={(text) => { close(); void refresh(); if (text) context.notify(text); }} />);
      },
      "agent.disconnect": async (context) => {
        const agent = current(context);
        if (!agent) return;
        if (!await context.confirm({
          title: `断开「${agent.label || agent.agent}」？`,
          body: "它的访问立即失效，之后不能再读写 OC；你的其他 Agent 和设备不受影响。要再用它，重新接入并在浏览器里同意一次。",
          confirmLabel: "断开", danger: true,
        })) return;
        try {
          await agentApi.disconnect(agent.client_id ?? "");
          await refresh();
          context.notify("已断开，立即生效。");
          context.navigate(CONNECTED_HREF);
        } catch (error) {
          context.notify(error instanceof Error && error.message ? error.message : "没有断开，请稍后重试。", true);
        }
      },
    };
    return registerDirectActions("agent", handlers);
  }, [queryClient]);

  const [disconnectNote, setDisconnectNote] = useState("");
  const disconnectSelected = async () => {
    if (!selected?.client_id) return;
    try {
      await agentApi.disconnect(selected.client_id);
      await queryClient.invalidateQueries({ queryKey: queryKeys.agent.dispatch() });
      onNavigate(CONNECTED_HREF);
    } catch {
      setDisconnectNote("没有断开，请稍后重试。");
    }
  };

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
      {connect ? <><ConnectSteps onDone={() => onNavigate(CONNECTED_HREF)} /><AllowedList agents={agents} /></> : cards}
    </>;

  const object = !key ? null
    : selected ? <AgentObject agent={selected} sessions={all.filter((session) => belongs(session, selected))} pending={sessions.isPending}
      onDisconnect={() => { void disconnectSelected(); }} note={disconnectNote} />
    : dispatch.isPending ? <p className="oc-agent-state oc-resource-muted" aria-busy="true">正在读取 Agent…</p>
    : <div className="oc-agent-state" role="alert"><p>找不到这个 Agent，它的连接可能已被撤销。</p>
      <button type="button" onClick={() => onNavigate(CONNECTED_HREF)}>回到全部 Agent</button></div>;

  return <ResourcePage module="agent" target={target} label="Agent" onNavigate={onNavigate}
    scope={target?.title ?? "全部 Agent"} collection={collection} object={object} />;
}
