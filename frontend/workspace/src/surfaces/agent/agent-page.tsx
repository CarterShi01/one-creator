import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type { FormEvent } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { AgentSession } from "@oc/contract/agent-records";
import type { DispatchAgent } from "@oc/contract/work-dispatch";
import {
  agentApi, agentDisplayNames, agentFacts, agentKindLabel, agentKindNames, agentKnowledgeApi, agentKnowledgeQueries, agentOnline, agentQueries, allowedAccess, durationLabel, instantLabel, queryKeys, rankAgents,
  recommendedConnect, sessionCounts, sessionFacts, sessionStatusTone, useAfterPrimary, whenLabel,
} from "@/query";
import type { ActionTarget, AgentConnectCommand, AgentSetupState, AllowedAccess } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { Skeleton } from "@/ui";
import { Dialog } from "@/ui/primitives";
import { ActionIcon } from "@/ui/enterprise";
import { CollectionGrid, navigateHandler, registerDirectActions, ResourceCard, ResourceEmpty, ResourcePage, useReportView } from "../resource";
import type { DirectActionContext, DirectActionHandler, ExplorerSpec } from "../resource";
import { AgentResourceTree, sessionBelongsTo } from "./agent-tree";
import { MachineObject, SessionObject } from "./agent-objects";
import "./agent-surface.css";
import "./agent-page.css";

/**
 * Agent on the resource template (resource-experience spec 7.3, 8). The first
 * screen is a card wall: Agents with sessions waiting to be filed first, then
 * those that called OC lately. 接入 Agent is a collection action that opens
 * the connect view: one recommended way to copy, one browser consent, and the
 * address of the OC it connects to. One Agent opens beside the explorer as
 * 概况 + 会话 + 自述. Its 归档方案 wait in the Review rail; its receipts come
 * from `agent.change` notices.
 */

const CONNECTED_HREF = "/cockpit?v=agent";
const CONNECT_HREF = "/cockpit?v=agent&agent_view=connect";

function agentHref(key: string): string {
  return `/cockpit?${new URLSearchParams({ v: "agent", agent: key }).toString()}`;
}

function machineHref(machine: string): string {
  return `/cockpit?${new URLSearchParams({ v: "agent", machine }).toString()}`;
}

function sessionHref(agent: string, session: string): string {
  return `/cockpit?${new URLSearchParams({ v: "agent", agent, session }).toString()}`;
}

/** An Agent the person allowed that has not declared itself yet; older servers never send one. */
const unregistered = (agent: DispatchAgent): boolean => agent.registered === false;

function idleLabel(agent: DispatchAgent): string {
  if (!agent.last_seen_at) return "还没有调用过 OC";
  return agent.idle_seconds == null ? instantLabel(agent.last_seen_at) : `${durationLabel(agent.idle_seconds)}前`;
}

function takesWork(agent: DispatchAgent): string {
  if (agent.wake_level !== "hosted") return "有活时你提醒它";
  return agent.state === "on_call" ? "它自己来领" : "托管暂停，有活时你提醒它";
}

/** Directory id → the name every page shows (agent-setup/4). */
function useKindNames(): ReadonlyMap<string, string> {
  const setup = useQuery(agentQueries.setupInstruction());
  return agentKindNames(setup.data?.directory ?? []);
}

// ---- 接入 Agent (spec 8) -------------------------------------------------------------

const LAST_CONNECT = "oc.agent.connect-way";

function lastConnectWay(): string | null {
  try { return window.localStorage.getItem(LAST_CONNECT); } catch { return null; }
}

function CopyLine({ value, label, primary, onCopied }: {
  readonly value: string; readonly label: string; readonly primary?: boolean; readonly onCopied?: () => void;
}) {
  const [status, setStatus] = useState("");
  return <span className="oc-connect-copy">
    <button type="button" className={primary ? "primary" : undefined} onClick={() => {
      void getPlatformBridge().copyText(value).then(() => { setStatus("已复制"); onCopied?.(); }, () => setStatus("复制失败，请手动选中复制"));
    }}><ActionIcon name="copy" size={14} />{label}</button>
    <span role="status">{status}</span>
  </span>;
}

/** One way to connect: a command for a known Agent, or the sentence any MCP Agent understands. */
function ConnectWay({ way, instruction, primary }: {
  readonly way: AgentConnectCommand | "sentence"; readonly instruction: string; readonly primary: boolean;
}) {
  const remember = () => { try { window.localStorage.setItem(LAST_CONNECT, way === "sentence" ? "sentence" : way.id); } catch { /* the choice is only a convenience */ } };
  if (way === "sentence") {
    return <div className="oc-connect-way" data-agent="other">
      <div><small>其他支持 MCP 的 Agent · 把这句话发给它</small><p>{instruction}</p></div>
      <CopyLine value={instruction} label="复制" primary={primary} onCopied={remember} />
    </div>;
  }
  return <div className="oc-connect-way" data-agent={way.id}>
    <div><small>{way.label}{way.lines.length ? " · 在它所在的终端里运行" : ""}</small>
      {way.lines.length ? <code>{way.lines.join("\n")}</code> : null}
      {way.then ? <p>{way.then}</p> : null}</div>
    {way.lines.length ? <CopyLine value={way.lines.join("\n")} label="复制" primary={primary} onCopied={remember} /> : null}
  </div>;
}

function SetupProblem({ state, onRetry, onDetails }: {
  readonly state: Exclude<AgentSetupState, { state: "ready" }>; readonly onRetry: () => void; readonly onDetails: () => void;
}) {
  const text = state.state === "insecure"
    ? <>这台 OC 报告的地址是 <code>{state.origin}</code>，Agent 只能通过 HTTPS 接入。请检查这台 OC 的对外地址设置。</>
    : state.state === "mismatch"
    ? <>这台 OC 报告了两个不同的地址（<code>{state.origin}</code> 和 <code>{state.reported}</code>），暂时不能生成接入内容。</>
    : <>没有读到这台 OC 的接入地址。{state.detail}</>;
  return <div className="oc-connect-problem" role="alert">
    <strong>{state.state === "unreadable" ? "接入地址没有读到" : "接入地址有问题"}</strong>
    <p>{text}</p>
    <div><button type="button" onClick={onDetails}>查看连接详情</button><button type="button" onClick={onRetry}>重新读取</button></div>
  </div>;
}

/** The connect view: where it connects to, then two steps; the rest is folded away. */
function ConnectPanel({ agents, onNavigate }: { readonly agents: readonly DispatchAgent[]; readonly onNavigate: (href: string) => void }) {
  const setup = useQuery(agentQueries.setupState());
  const [others, setOthers] = useState(false);
  const state = setup.data;
  const ready = state?.state === "ready" ? state : null;
  const choice = ready ? recommendedConnect(ready.setup, lastConnectWay()) : null;
  const local = ready ? /^http:\/\/(127\.0\.0\.1|localhost|\[::1\])(:|$)/.test(ready.origin) : false;
  // Connection details: the desktop app's own connection settings; a browser has none, so 主机 › 概览.
  const details = () => {
    const bridge = getPlatformBridge();
    if (bridge.capabilities.connectionSettings) void bridge.openConnection();
    else onNavigate("/cockpit?v=system");
  };
  return <article className="oc-connect" aria-labelledby="agent-connect-title">
    <h1 id="agent-connect-title" tabIndex={-1} data-restoration-key="surface-title">接入 Agent</h1>
    {setup.isPending ? <p className="oc-resource-muted" role="status">正在读取这台 OC 的地址…</p>
      : ready ? <p className="oc-connect__at">当前接入到 <code>{ready.origin}</code>
        <span className="oc-connect__where"><ActionIcon name={local ? "monitor" : "shield-check"} size={12} />{local ? "这台电脑上的 OC" : "你的私有云"}</span></p>
      : null}
    {state && state.state !== "ready" ? <SetupProblem state={state} onRetry={() => void setup.refetch()} onDetails={details} />
      : setup.isError ? <SetupProblem state={{ state: "unreadable", detail: "请求没有完成。" }} onRetry={() => void setup.refetch()} onDetails={details} />
      : null}
    {ready && choice ? <>
      <section className="oc-connect__step" aria-labelledby="connect-step-1">
        <i aria-hidden>1</i>
        <div>
          <h2 id="connect-step-1">复制到 Agent</h2>
          <ConnectWay way={choice.primary} instruction={ready.setup.instruction} primary />
          {choice.others.length ? <details className="oc-connect__others" open={others} onToggle={(event) => setOthers(event.currentTarget.open)}>
            <summary>其他接入方式（{choice.others.map((way) => way === "sentence" ? "通用一句话" : way.label).join("、")}）</summary>
            {choice.others.map((way) => <ConnectWay key={way === "sentence" ? "sentence" : way.id} way={way} instruction={ready.setup.instruction} primary={false} />)}
            <a href={ready.setup.setupUrl}>查看完整接入说明</a>
          </details> : null}
        </div>
      </section>
      <section className="oc-connect__step" aria-labelledby="connect-step-2">
        <i aria-hidden>2</i>
        <div>
          <h2 id="connect-step-2">在浏览器确认</h2>
          <p>Agent 会打开一个授权页。确认它是谁、允许它做什么，接入就完成了，它会出现在左侧的 Agent 列表里。不需要在 Agent 那台机器上安装 OC。</p>
        </div>
      </section>
    </> : null}
    <details className="oc-connect__allowed">
      <summary>已允许的访问<span className="oc-connect__count">{agents.length}</span></summary>
      <AllowedList agents={agents} />
    </details>
  </article>;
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

/** The first screen: every connected Agent, with attention and recent use deciding the order. */
function AgentWall({ agents, sessions, displayNames, settled, onOpen }: {
  readonly agents: readonly DispatchAgent[]; readonly sessions: readonly AgentSession[];
  readonly displayNames: ReadonlyMap<string, string>; readonly settled: boolean;
  readonly onOpen: (key: string) => void;
}) {
  const kinds = useKindNames();
  const ranked = useMemo(() => rankAgents(agents.map((agent) => ({
    key: agent.agent_key,
    pendingSessions: sessions.filter((session) => sessionBelongsTo(session, agent)
      && ["discovered", "pending"].includes(session.status)).length,
    lastSeen: agent.last_seen_at, idleSeconds: agent.idle_seconds,
  }))), [agents, sessions]);
  const byKey = useMemo(() => new Map(agents.map((agent) => [agent.agent_key, agent] as const)), [agents]);
  return <CollectionGrid memoryKey="agent:" order={ranked.order} settled={settled} label="全部 Agent"
    heading={<>全部 Agent<small>待处理的在前，其余按最近调用</small></>}
    renderCard={(key) => {
      const agent = byKey.get(key)!;
      const name = displayNames.get(key) ?? (agent.label || agent.agent);
      const machine = agent.machine_label ?? agent.machine ?? "还没有登记所在电脑";
      return <ResourceCard initial={name} title={name} href={agentHref(key)} onOpen={() => onOpen(key)}
        state={agentState(agent)} summary={`${agentKindLabel(agent, kinds)} · ${machine}`}
        rank={ranked.ranks.get(key)} data={{ "data-agent-row": key }} />;
    }} />;
}

// ---- object -------------------------------------------------------------------------

/** One word and tone for an Agent's state, the same on its card and on its page. */
function agentState(agent: DispatchAgent): { readonly label: string; readonly tone?: "muted" } {
  const online = agentOnline({ idleSeconds: agent.idle_seconds });
  const label = unregistered(agent) ? "已连接" : online ? "在线" : agent.state === "on_call" ? "托管中" : "由你提醒";
  return online ? { label } : { label, tone: "muted" };
}
const projectLink = (slug: string) => `/cockpit?${new URLSearchParams({ v: "projects", obj: `project:${slug}` }).toString()}`;

function SessionRows({ agentKey, sessions, pending, selected, onToggle, onNavigate }: {
  readonly agentKey: string; readonly sessions: readonly AgentSession[]; readonly pending: boolean;
  readonly selected: ReadonlySet<string>; readonly onToggle: (ref: string, checked: boolean) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const lastSelected = useRef<string | null>(null);
  useEffect(() => { lastSelected.current = null; }, [agentKey]);
  const candidates = sessions.filter((session) => session.status === "discovered").map((session) => session.session_ref);
  const toggle = (ref: string, checked: boolean, shift: boolean) => {
    const previous = lastSelected.current;
    if (shift && previous) {
      const from = candidates.indexOf(previous), to = candidates.indexOf(ref);
      if (from >= 0 && to >= 0) {
        for (const selectedRef of candidates.slice(Math.min(from, to), Math.max(from, to) + 1)) onToggle(selectedRef, checked);
      } else onToggle(ref, checked);
    } else onToggle(ref, checked);
    lastSelected.current = ref;
  };
  if (pending) return <p className="oc-resource-muted">正在读取会话…</p>;
  if (!sessions.length) return <ResourceEmpty title="还没有扫描或归档过 Session"><p>从上方 Action Ribbon 选择“扫描 Session”。</p></ResourceEmpty>;
  const selectionFull = selected.size >= 20;
  return <ol className="oc-object-list oc-agent-sessions">{sessions.map((session) => {
    const pages = session.outputs.filter((output) => output.kind === "page").length;
    const drafts = session.outputs.filter((output) => output.kind === "team_draft").length;
    const tasks = session.outputs.filter((output) => output.kind === "task").length;
    const made = [pages ? `${pages} 页` : "", drafts ? `${drafts} 份团队草案` : "", tasks ? `${tasks} 个任务` : ""].filter(Boolean).join("、");
    return <li key={session.session_ref} className="oc-object-row" data-session={session.session_ref} onClick={(event) => {
      if (session.status !== "discovered" || (event.target as HTMLElement).closest("a, input, button")) return;
      toggle(session.session_ref, !selected.has(session.session_ref), event.shiftKey);
    }}>
      <span className="oc-agent-session-select">{session.status === "discovered" ? <input type="checkbox" checked={selected.has(session.session_ref)}
        disabled={selectionFull && !selected.has(session.session_ref)}
        aria-label={`选择 Session：${session.title}`} onChange={(event) => toggle(session.session_ref, event.target.checked,
          "shiftKey" in event.nativeEvent && Boolean(event.nativeEvent.shiftKey))} /> : null}</span>
      <div className="oc-object-row__main"><a href={sessionHref(agentKey, session.session_ref)} onClick={(event) => { event.preventDefault(); onNavigate(sessionHref(agentKey, session.session_ref)); }}><strong>{session.title}</strong></a>
        <small>{session.summary}{made ? ` · ${session.status === "archived" ? "产出" : "将产出"} ${made}` : ""}</small></div>
      <small>{whenLabel(session.session_at || session.created_at)}</small>
      <small>{session.project ? <a href={projectLink(session.project)} onClick={(event) => { event.preventDefault(); onNavigate(projectLink(session.project!)); }}>{session.project}</a> : "—"}</small>
      <span className="oc-status oc-agent-status" data-tone={sessionStatusTone[session.status]}>{session.status_label}</span>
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

function AgentObject({ agent, displayName, sessions, lastScanAt, pending, selectedSessions, onToggleSession, onSelectAll, onNavigate }: {
  readonly agent: DispatchAgent; readonly sessions: readonly AgentSession[]; readonly pending: boolean;
  readonly displayName: string;
  readonly lastScanAt: string | null; readonly selectedSessions: ReadonlySet<string>;
  readonly onToggleSession: (ref: string, checked: boolean) => void; readonly onSelectAll: (checked: boolean) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const clientId = agent.client_id ?? sessions.find((session) => session.agent?.client_id)?.agent?.client_id ?? "";
  const self = useQuery({
    queryKey: queryKeys.agent.selfDescription(clientId), enabled: Boolean(clientId), staleTime: 10_000, retry: false,
    queryFn: ({ signal }) => agentKnowledgeApi.selfDescription(clientId, signal),
  });
  const waiting = unregistered(agent);
  const names = useKindNames();
  const counts = sessionCounts(sessions);
  const candidates = sessions.filter((session) => session.status === "discovered");
  return <article className="oc-object oc-agent-object" aria-labelledby="agent-object-title">
    <header className="oc-object__head">
      <div className="oc-object__title">
        <h1 id="agent-object-title" tabIndex={-1} data-restoration-key="surface-title">{displayName}</h1>
        <span className="oc-status" data-tone={agentState(agent).tone ? "idle" : "ok"}>{agentState(agent).label}</span>
      </div>
      <dl className="oc-object__facts oc-agent-facts">
        <div><dt>种类</dt><dd>{agentKindLabel(agent, names)}</dd></div>
        <div><dt>所在电脑</dt><dd>{agent.machine_label ?? agent.machine ?? "—"}</dd></div>
        <div><dt>最近调用</dt><dd>{idleLabel(agent)}</dd></div>
        <div><dt>领任务</dt><dd>{takesWork(agent)}</dd></div>
        <div><dt>最近扫描</dt><dd>{lastScanAt ? whenLabel(lastScanAt) : "尚未扫描"}</dd></div>
        {waiting ? <div><dt>允许连接</dt><dd>{instantLabel(agent.connected_at)}</dd></div>
          : <div><dt>服务的项目</dt><dd>{agent.projects.length ? agent.projects.map((slug, index) => <Fragment key={slug}>{index ? "、" : ""}
            <a href={projectLink(slug)} onClick={(event) => { event.preventDefault(); onNavigate(projectLink(slug)); }}>{slug}</a></Fragment>) : "全部可见项目"}</dd></div>}
      </dl>
      {waiting ? <p className="oc-resource-muted">这个 Agent 已获准连接，但还没有完成首次登记。改名和断开等对象操作统一在上方 Action Ribbon。</p>
        : <p className="oc-resource-muted">{agent.wake_level === "hosted"
          ? (agent.state === "on_call" ? "它所在的电脑正在托管，有任务时会自己领取并推进。" : "它所在的电脑当前没有在托管；恢复之前，任务需要你来推进。")
          : "有任务要它做时，在这个 Agent 里说“去 OC 领任务”。OC 不会叫醒它，它也不需要为 OC 设置定时任务。"}</p>}
    </header>
    <section className="oc-object__section oc-agent-section" aria-labelledby="agent-sessions-title">
      <header><h2 id="agent-sessions-title">Session 归档 <small>扫描只列候选；选择后才生成归档方案</small></h2>
        {candidates.length ? <label className="oc-agent-select-all"><input type="checkbox" checked={candidates.slice(0, 20).every((session) => selectedSessions.has(session.session_ref))}
          onChange={(event) => onSelectAll(event.target.checked)} />{candidates.length > 20 ? "选择前 20 个待归档" : "选择全部待归档"}</label> : null}</header>
      <p className="oc-agent-session-counts">{counts.discovered} 个待归档 · {counts.pending} 个等你批准 · {counts.archived} 个已归档{counts.not_archived ? ` · ${counts.not_archived} 个不归档` : ""}</p>
      <SessionRows agentKey={agent.agent_key} sessions={sessions} pending={pending} selected={selectedSessions}
        onToggle={onToggleSession} onNavigate={onNavigate} />
    </section>
    <section className="oc-object__section oc-agent-section" aria-labelledby="agent-self-title">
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
  // The archived sessions only add a count to each card: read them once the cards are there.
  const sessionsReady = useAfterPrimary(!dispatch.isPending);
  const sessions = useQuery({
    queryKey: queryKeys.agent.sessions(""), staleTime: 10_000, retry: false, enabled: sessionsReady,
    queryFn: ({ signal }) => agentKnowledgeApi.sessions("", signal, 200),
  });
  const agents = useMemo(() => dispatch.data?.agents ?? [], [dispatch.data?.agents]);
  const displayNames = useMemo(() => agentDisplayNames(agents), [agents]);
  const machines = dispatch.data?.machines ?? [];
  const all = useMemo(() => sessions.data?.sessions ?? [], [sessions.data?.sessions]);
  // 接入 Agent is a dialog over the page: what was open stays open underneath and comes back on close.
  const under = useRef({ agent: "", machine: "", session: "" });
  if (!connect) under.current = { agent: route.params.agent ?? "", machine: route.params.machine ?? "", session: route.params.session ?? "" };
  const machineKey = under.current.machine;
  const agentKey = under.current.agent;
  const sessionKey = under.current.session;
  const underHref = under.current.session && under.current.agent ? sessionHref(under.current.agent, under.current.session)
    : under.current.agent ? agentHref(under.current.agent) : under.current.machine ? machineHref(under.current.machine) : CONNECTED_HREF;
  const selectedAgent = agents.find((row) => row.agent_key === agentKey);
  const selectedMachine = machines.find((row) => row.machine === machineKey);
  useReportView(selectedAgent ? `agent://${selectedAgent.agent_key}` : null);
  const agentSessions = useQuery({
    queryKey: queryKeys.agent.sessions(selectedAgent?.client_id ?? ""), staleTime: 10_000, retry: false,
    enabled: Boolean(selectedAgent?.client_id),
    queryFn: ({ signal }) => agentKnowledgeApi.sessions(selectedAgent?.client_id ?? "", signal, 200),
  });
  const selectedAgentSessions = useMemo(() => selectedAgent?.client_id
    ? agentSessions.data?.sessions ?? all.filter((session) => sessionBelongsTo(session, selectedAgent))
    : selectedAgent ? all.filter((session) => sessionBelongsTo(session, selectedAgent)) : [],
  [selectedAgent, agentSessions.data?.sessions, all]);
  const treeSessions = useMemo(() => {
    const rows = new Map(all.map((session) => [session.session_ref, session] as const));
    for (const session of selectedAgentSessions) rows.set(session.session_ref, session);
    return [...rows.values()];
  }, [all, selectedAgentSessions]);
  const selectedSession = selectedAgentSessions.find((session) => session.session_ref === sessionKey)
    ?? all.find((session) => session.session_ref === sessionKey && (!selectedAgent || sessionBelongsTo(session, selectedAgent)));
  const target: ActionTarget | undefined = selectedSession
    ? { kind: "session", id: selectedSession.session_ref, title: selectedSession.title }
    : selectedMachine ? { kind: "machine", id: selectedMachine.machine, title: selectedMachine.label }
    : agentKey ? { kind: "agent", id: agentKey, title: selectedAgent ? selectedAgent.label || selectedAgent.agent : agentKey }
    : undefined;

  const [selectedSessionRefs, setSelectedSessionRefs] = useState<ReadonlySet<string>>(new Set());
  useEffect(() => setSelectedSessionRefs(new Set()), [agentKey, machineKey, sessionKey]);
  useEffect(() => {
    const available = new Set(selectedAgentSessions.filter((session) => session.status === "discovered").map((session) => session.session_ref));
    setSelectedSessionRefs((current) => new Set([...current].filter((ref) => available.has(ref))));
  }, [selectedAgentSessions]);
  const batchSessions = selectedAgentSessions.filter((session) => selectedSessionRefs.has(session.session_ref));
  useEffect(() => {
    if (!batchSessions.length) return;
    const clear = (event: KeyboardEvent) => { if (event.key === "Escape") setSelectedSessionRefs(new Set()); };
    window.addEventListener("keydown", clear);
    return () => window.removeEventListener("keydown", clear);
  }, [batchSessions.length]);

  const knowledge = useQuery({ ...agentKnowledgeQueries.overview(), enabled: Boolean(selectedAgent) });
  const projectOptions = useMemo(() => (knowledge.data?.projects ?? []).flatMap((project) => {
    const slug = typeof project.slug === "string" ? project.slug : "";
    if (!slug || (selectedAgent?.projects.length && !selectedAgent.projects.includes(slug))) return [];
    return [{ value: slug, label: typeof project.title === "string" && project.title ? `${project.title}（${slug}）` : slug }];
  }), [knowledge.data?.projects, selectedAgent?.projects]);
  const actionInputs = useMemo(() => selectedAgent ? {
    "agent/organize-sessions": {
      title: "扫描 Session", description: "限定项目和时间范围。复制出的完整指令只让 Agent 列候选，不会上传内容或归档。",
      submitLabel: "复制扫描指令",
      fields: [
        { name: "project", label: "项目", ...(projectOptions.length === 1 ? { initialValue: projectOptions[0]!.value } : {}),
          ...(projectOptions.length ? { options: projectOptions } : { placeholder: "项目 slug" }) },
        { name: "period", label: "时间范围", initialValue: "最近 30 天", placeholder: "例如：最近 7 天" },
      ],
    },
  } as const : undefined, [selectedAgent, projectOptions]);

  const queryClient = useQueryClient();
  const live = useRef({ selected: selectedAgent });
  live.current = { selected: selectedAgent };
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

  const [search, setSearch] = useState("");
  const collection = dispatch.isPending ? <div className="oc-collection"><Skeleton variant="cards" rows={3} label="正在读取已接入的 Agent" /></div>
    : dispatch.isError && !dispatch.data ? <div role="alert" className="oc-agent-state"><p>Agent 连接暂时读不到。已有接入不会因此被删除，也不会被显示成“没有”。</p>
      <button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></div>
    : !agents.length ? <div className="oc-collection"><ResourceEmpty title="尚未接入 Agent"><p>接入只需要一个 MCP 地址和你在浏览器里同意一次。</p>
      <button type="button" onClick={() => onNavigate(CONNECT_HREF)}>接入 Agent</button></ResourceEmpty></div>
    : <AgentWall agents={agents} sessions={all} displayNames={displayNames} settled={!sessions.isPending}
      onOpen={(key) => onNavigate(agentHref(key))} />;
  const summary = dispatch.data ? `${agents.length} 个 Agent 连着你的 OC` : "";

  const detail = Boolean(machineKey || agentKey);
  const explorer: ExplorerSpec | undefined = detail ? {
    action: { label: "接入 Agent", href: CONNECT_HREF }, label: "Agent 资源",
    search: { value: search, onChange: setSearch, placeholder: "查找机器、Agent、Session…", label: "查找 Agent 资源" },
    tree: dispatch.isPending ? <Skeleton rows={4} label="正在读取 Agent" /> : <AgentResourceTree agents={agents} machines={machines} sessions={treeSessions}
      selectedMachine={machineKey} selectedAgent={agentKey} selectedSession={sessionKey} query={search}
      onOpenMachine={(next) => onNavigate(machineHref(next))} onOpenAgent={(next) => onNavigate(agentHref(next))}
      onOpenSession={(agent, session) => onNavigate(sessionHref(agent, session))} />,
  } : undefined;

  const object = sessionKey && selectedAgent && agentSessions.isPending ? <Skeleton variant="page" label="正在读取 Session" />
    : selectedSession ? <SessionObject session={selectedSession} agent={selectedAgent} onNavigate={onNavigate} />
    : selectedMachine ? <MachineObject machine={selectedMachine} agents={agents} onNavigate={onNavigate} />
    : !agentKey && !machineKey ? null
    : selectedAgent ? <AgentObject agent={selectedAgent} displayName={displayNames.get(selectedAgent.agent_key) ?? (selectedAgent.label || selectedAgent.agent)} sessions={selectedAgentSessions}
      lastScanAt={agentSessions.data?.last_scan_at ?? null} pending={agentSessions.isPending || sessions.isPending}
      selectedSessions={selectedSessionRefs}
      onToggleSession={(ref, checked) => setSelectedSessionRefs((current) => {
        const next = new Set(current);
        if (checked && next.size < 20) next.add(ref); else if (!checked) next.delete(ref);
        return next;
      })}
      onSelectAll={(checked) => setSelectedSessionRefs(checked
        ? new Set(selectedAgentSessions.filter((session) => session.status === "discovered").slice(0, 20).map((session) => session.session_ref)) : new Set())}
      onNavigate={onNavigate} />
    : dispatch.isPending ? <Skeleton variant="page" label="正在读取 Agent" />
    : <div className="oc-agent-state" role="alert"><p>找不到这个对象，它可能已被移除或归档位置已经变化。</p>
      <button type="button" onClick={() => onNavigate(CONNECTED_HREF)}>回到 Agent</button></div>;

  const facts: ReadonlySet<string> | undefined = selectedSession ? sessionFacts(selectedSession)
    : selectedAgent ? new Set<string>([...agentFacts(selectedAgent), ...(batchSessions.length ? ["agent.session-selected"] : [])])
    : target ? new Set<string>() : undefined;
  const selection = batchSessions.length ? {
    label: `已选 ${batchSessions.length} 个 Session`,
    sentenceValue: batchSessions.map((session) => `- ${session.session_ref}｜${session.title}｜${session.session_at || session.created_at}｜${session.project ?? "未指定项目"}`).join("\n").slice(0, 8192),
  } : undefined;

  const openKind = selectedSession ? "Session" : selectedMachine ? "机器" : "Agent";
  const openMeta = selectedSession ? `${selectedSession.status_label} · ${selectedSession.project ?? "未指定项目"}`
    : selectedMachine ? `${selectedMachine.online ? "在线" : "离线"} · ${selectedMachine.held.length}/${selectedMachine.capacity} 正在执行`
    : selectedAgent ? selectedAgent.machine_label ?? selectedAgent.machine ?? "" : "";
  const bar = detail ? <span className="oc-region-bar__title"><b>{openKind}</b>{openMeta ? <small>{openMeta}</small> : null}</span> : undefined;
  return <>
    <ResourcePage module="agent" target={target} label="Agent" onNavigate={onNavigate} primaryPending={dispatch.isPending}
      facts={facts} selection={selection} actionInputs={actionInputs} heading={{ title: "Agent", summary }}
      bar={bar} collection={collection} explorer={explorer} object={object} />
    <Dialog open={connect} onOpenChange={(open: boolean) => { if (!open) onNavigate(underHref); }} title="接入 Agent" className="oc-connect-dialog">
      <ConnectPanel agents={agents} onNavigate={onNavigate} />
      <div className="oc-connect-dialog__foot"><button type="button" onClick={() => onNavigate(underHref)}>完成</button></div>
    </Dialog>
  </>;
}
