import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { DispatchAgent, DispatchOverview } from "@oc/contract/work-dispatch";
import { F5DenseOperations } from "@/floorplans";
import { agentApi, agentQueries, durationLabel, instantLabel, queryKeys, reachabilityLabel, wakeLevelLabel } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { ModuleActions } from "../actions";

function CopyText({ value, label }: { readonly value: string | null; readonly label: string }) {
  const [status, setStatus] = useState("");
  if (!value) return <p role="status">当前部署尚未提供这项接入信息。</p>;
  return <div className="oc-agent-copy"><code>{value}</code><button type="button" onClick={() => {
    void getPlatformBridge().copyText(value).then(() => setStatus("已复制"), () => setStatus("复制失败，请手动复制"));
  }}>{label}</button><span role="status">{status}</span></div>;
}

function idleLabel(agent: DispatchAgent): string {
  if (!agent.last_seen_at) return "还没有调用过 OC";
  return agent.idle_seconds == null ? instantLabel(agent.last_seen_at) : `${durationLabel(agent.idle_seconds)}前`;
}

/** An Agent the person allowed that has not declared itself yet; older servers never send one. */
const unregistered = (agent: DispatchAgent): boolean => agent.registered === false;

function AgentCard({ agent, selected, busy, onSelect, onPing }: {
  readonly agent: DispatchAgent;
  readonly selected: boolean;
  readonly busy: boolean;
  readonly onSelect: () => void;
  readonly onPing: () => void;
}) {
  const pending = unregistered(agent);
  return <article className="oc-agent-card" data-state={agent.state} data-registered={pending ? "false" : undefined} aria-current={selected || undefined}>
    <header>
      <button type="button" className="oc-agent-card__title" onClick={onSelect}><i aria-hidden /><strong>{agent.label || agent.agent}</strong></button>
      <span className="oc-agent-chip" data-state={agent.state}>{pending ? "已连接" : reachabilityLabel(agent.state, agent.heartbeat_minutes, agent.wake_level)}</span>
    </header>
    {pending ? <p className="oc-agent-card__note">你已经允许它连接。它还没有告诉 OC 自己的种类和唤醒方式；有任务时，请在这个 Agent 里说“去 OC 领任务”。</p> : null}
    <dl>
      <div><dt>最近一次调用</dt><dd>{idleLabel(agent)}</dd></div>
      {pending ? <div><dt>允许连接</dt><dd>{instantLabel(agent.connected_at)}</dd></div>
        : <div><dt>实测响应</dt><dd>{agent.last_wake_latency_seconds == null ? "尚未测量" : durationLabel(agent.last_wake_latency_seconds)}</dd></div>}
      <div><dt>服务的项目</dt><dd>{pending ? "尚未登记" : agent.projects.length ? agent.projects.join("、") : "全部可见项目"}</dd></div>
    </dl>
    {pending ? null : <footer>
      {agent.probe_pending ? <span role="status">等待它下一次调用</span> : null}
      <button type="button" disabled={busy || agent.probe_pending} onClick={onPing}>叫一声</button>
    </footer>}
  </article>;
}

function SetupDrawer({ onClose }: { readonly onClose: () => void }) {
  const setup = useQuery(agentQueries.setupInstruction());
  return <aside className="oc-agent-detail" aria-label="接入 Agent"><h2>让 Agent 接入 OC</h2>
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
    <p>你同意之后，这个 Agent 立刻出现在这里。它登记自己之后，这里才会显示它的种类、唤醒方式和实测响应；“叫一声”只会在它下一次调用 OC 时得到回应。</p>
    <button type="button" onClick={onClose}>完成</button>
  </aside>;
}

function AgentDetail({ agent }: { readonly agent: DispatchAgent }) {
  if (unregistered(agent)) {
    return <aside className="oc-agent-detail"><span>已连接</span><h2>{agent.label || agent.agent}</h2>
      <dl>
        <div><dt>允许连接</dt><dd>{instantLabel(agent.connected_at)}</dd></div>
        <div><dt>最近一次调用</dt><dd>{instantLabel(agent.last_seen_at)}</dd></div>
        <div><dt>种类与唤醒方式</dt><dd>尚未登记</dd></div>
      </dl>
      <p>你已经允许这个 Agent 经 MCP 访问 OC，它现在就可以读取和操作你允许的内容。</p>
      <p>它还没有登记自己，所以 OC 不知道它是哪一种 Agent、多久会来查看一次。在这个 Agent 里说“请调用 work/claim/register-agent 登记你自己”，这里就会补全。</p>
      <p>要收回这次允许，请到「成员与凭证」撤销它的连接。</p>
    </aside>;
  }
  return <aside className="oc-agent-detail"><span>{reachabilityLabel(agent.state, agent.heartbeat_minutes, agent.wake_level)}</span><h2>{agent.label || agent.agent}</h2>
    <code>{agent.agent_key}</code>
    <dl>
      <div><dt>Agent 种类</dt><dd>{agent.agent}</dd></div>
      <div><dt>唤醒方式</dt><dd>{wakeLevelLabel[agent.wake_level]}{agent.wake_level === "heartbeat" && agent.heartbeat_minutes ? ` · 每 ${agent.heartbeat_minutes} 分钟` : ""}</dd></div>
      <div><dt>最近一次调用</dt><dd>{instantLabel(agent.last_seen_at)}</dd></div>
      <div><dt>实测响应</dt><dd>{agent.last_wake_latency_seconds == null ? "尚未测量" : durationLabel(agent.last_wake_latency_seconds)}</dd></div>
    </dl>
    {agent.wake_detail ? <p>{agent.wake_detail}</p> : null}
    <p>{agent.state === "needs_reminder" ? "OC 无法主动叫醒它。有任务时，请在这个 Agent 里说“去 OC 领任务”。" : agent.state === "periodic" ? "它会按自己的定时任务来 OC 查看；等待时间最长约为一个周期。" : "有任务时，它会很快来领取。"}</p>
  </aside>;
}

export function AgentConnectionsSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: React.ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const dispatch = useQuery(agentQueries.dispatch());
  const [showSetup, setShowSetup] = useState(false);
  const ping = useMutation({
    mutationFn: (agent: DispatchAgent) => agentApi.ping(agent.agent_key),
    onSuccess: async (receipt) => {
      client.setQueryData<DispatchOverview>(queryKeys.agent.dispatch(), (current) => current ? {
        ...current, agents: current.agents.map((row) => row.agent_key === receipt.agent.agent_key ? receipt.agent : row),
      } : current);
      await client.invalidateQueries({ queryKey: queryKeys.agent.all, refetchType: "none" });
    },
  });
  const agents = dispatch.data?.agents ?? [];
  const selected = agents.find((row) => row.agent_key === route.params.agent);
  const select = (key: string | null) => {
    const params = new URLSearchParams({ v: "agent" });
    if (key) params.set("agent", key);
    onNavigate(`/cockpit?${params.toString()}`);
  };
  if (dispatch.isPending) return <section className="oc-agent-state" aria-busy="true"><h1>正在读取已接入的 Agent</h1></section>;
  if ((dispatch.isError && dispatch.data === undefined)) return <section className="oc-agent-state" role="alert"><h1>Agent 连接暂不可达</h1><p>已有接入不会因此被删除，也不会被显示成“没有”。</p><button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></section>;
  const counts = { on_call: 0, periodic: 0, needs_reminder: 0 };
  for (const agent of agents) counts[agent.state] += 1;
  const awaitingRegistration = agents.filter(unregistered).length;
  return <F5DenseOperations label="Agent Connections" state="normal" route={{ canonicalHref: "/cockpit?v=agent", detailParam: "agent", detailPresentation: "drawer", selectionActive: Boolean(selected || showSetup), restorationKey: "agent-connections-title" }}
    identity={<IdentityBand eyebrow="Agent" title="Agent 与连接" meta={<span>{agents.length} 个 Agent · {counts.on_call} 个随叫随到 · {counts.periodic} 个定时查看 · {counts.needs_reminder} 个需要你提醒{awaitingRegistration ? ` · 其中 ${awaitingRegistration} 个尚未登记` : ""}</span>} actions={<><ModuleActions module="agent" /><button type="button" onClick={() => { setShowSetup(true); select(null); }}>＋ 接入 Agent</button></>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>每个 Agent 只看一件事：有任务时它多快会来领取。</p><button type="button" disabled={dispatch.isFetching} onClick={() => void dispatch.refetch()}>{dispatch.isFetching ? "正在检查…" : "重新检查"}</button></div>}
    primary={<main className="oc-agent-directory" id="agent-connections-title" tabIndex={-1}>
      {ping.isError ? <p className="oc-dispatch-error" role="alert">{ping.error instanceof Error ? ping.error.message : "没能叫到这个 Agent"}</p> : null}
      {agents.length ? <section className="oc-agent-cards" aria-label="已接入的 Agent">{agents.map((agent) => <AgentCard key={agent.agent_key} agent={agent} selected={selected?.agent_key === agent.agent_key}
        busy={ping.isPending} onSelect={() => { setShowSetup(false); select(agent.agent_key); }} onPing={() => ping.mutate(agent)} />)}</section>
        : <section className="oc-agent-empty"><h2>尚未接入 Agent</h2><p>产品可独立使用。接入只需要一个 MCP 地址和你在浏览器里同意一次；你同意之后，Agent 就会出现在这里。</p><button type="button" onClick={() => setShowSetup(true)}>查看接入方式</button></section>}
    </main>}
    detail={showSetup ? <SetupDrawer onClose={() => setShowSetup(false)} /> : selected ? <AgentDetail agent={selected} />
      : <aside className="oc-agent-detail"><h2>选择一个 Agent</h2><p>查看它的唤醒方式、最近一次调用和实测响应。</p></aside>}
    evidence={<EvidenceFooter observedAt={dispatch.data.observed_at} items={[{ label: "Agent", value: "MCP 授权与 register-agent 登记" }, { label: "响应", value: "OC 实测" }, { label: "状态", value: "Work dispatch" }]} />} />;
}
