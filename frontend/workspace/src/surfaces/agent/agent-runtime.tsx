import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { DispatchAgent, Lease } from "@oc/contract/work-dispatch";
import { F5DenseOperations } from "@/floorplans";
import { agentQueries, reachabilityLabel } from "@/query";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { HeldLease } from "../work/dispatch-surface";

const DISPATCH_HREF = "/cockpit?v=work&work_view=dispatch";

function byUrgency(left: Lease, right: Lease): number {
  return Number(right.state === "waiting_human") - Number(left.state === "waiting_human")
    || (right.last_progress?.at ?? right.updated_at).localeCompare(left.last_progress?.at ?? left.updated_at);
}

/**
 * Agent › 运行: what each connected Agent is doing right now. Dispatch itself
 * (waiting Tasks, pausing claims) lives in Work › 任务派发 (ADR 0156).
 */
export function AgentRuntimeSurface({ navigation, onNavigate }: {
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const dispatch = useQuery(agentQueries.dispatch());
  if (dispatch.isPending) return <section className="oc-agent-state" aria-busy="true"><span>AGENT RUNTIME</span><h1>正在读取 Agent 运行情况</h1></section>;
  if (dispatch.isError) return <section className="oc-agent-state" role="alert"><span>SOURCE FAILURE</span><h1>Agent 运行情况暂不可达</h1><p>{dispatch.error instanceof Error ? dispatch.error.message : "读取失败"}</p><button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></section>;
  const page = dispatch.data;
  const held = [...page.held].sort(byUrgency);
  const byAgent = new Map<string, Lease[]>();
  for (const lease of held) byAgent.set(lease.holder.key, [...(byAgent.get(lease.holder.key) ?? []), lease]);
  const known = new Set(page.agents.map((agent) => agent.agent_key));
  const others = held.filter((lease) => !known.has(lease.holder.key));
  const busy = page.agents.filter((agent) => byAgent.has(agent.agent_key)).length;
  const questions = held.filter((lease) => lease.state === "waiting_human").length;
  const row = (agent: DispatchAgent) => {
    const leases = byAgent.get(agent.agent_key) ?? [];
    return <article key={agent.agent_key} className="oc-agent-card" data-state={agent.state}>
      <header><strong>{agent.label || agent.agent}</strong><span className="oc-agent-chip" data-state={agent.state}>{reachabilityLabel(agent.state, agent.heartbeat_minutes, agent.wake_level)}</span></header>
      {leases.length ? <div className="oc-dispatch-leases">{leases.map((lease) => <HeldLease key={lease.lease_id} lease={lease} onNavigate={onNavigate} />)}</div> : <p>空闲，没有持有 Task。</p>}
    </article>;
  };
  return <F5DenseOperations label="Agent 运行" state="normal" route={{ canonicalHref: "/cockpit?v=agent", restorationKey: "agent-runtime-title" }}
    identity={<IdentityBand eyebrow="Agent" title="运行" meta={<span>{page.agents.length} 个 Agent · {busy} 个正在做事 · {held.length} 个 Task 进行中 · {questions} 个问题等你回答</span>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>Agent 独立运行，自己领取就绪的 Task；OC 只记录谁在做什么。派发与暂停在“工作 › 任务派发”。</p><a href={DISPATCH_HREF} onClick={(event) => { event.preventDefault(); onNavigate(DISPATCH_HREF); }}>打开任务派发 →</a><button type="button" disabled={dispatch.isFetching} onClick={() => void dispatch.refetch()}>{dispatch.isFetching ? "正在刷新…" : "刷新"}</button></div>}
    primary={<main className="oc-agent-directory" id="agent-runtime-title" tabIndex={-1}>
      {page.paused ? <aside className="oc-agent-warning" role="status"><strong>派发已全部暂停</strong><p>Agent 不会领到新的 Task；已领取的 Task 继续进行。</p></aside> : null}
      {page.agents.length ? <section className="oc-agent-cards" aria-label="Agent 运行情况">{page.agents.map(row)}</section>
        : <section className="oc-agent-empty"><h2>尚未接入 Agent</h2><p>接入的 Agent 会在登记后出现在这里，并显示它正在做的 Task。</p></section>}
      {others.length ? <section className="oc-dispatch-group" aria-labelledby="agent-runtime-others"><header><span>OTHER HOLDERS</span><h2 id="agent-runtime-others">其他持有者</h2><small>{others.length} 个 Task</small></header>
        <div className="oc-dispatch-leases">{others.map((lease) => <HeldLease key={lease.lease_id} lease={lease} onNavigate={onNavigate} />)}</div></section> : null}
    </main>}
    detail={null}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "来源", value: "Work dispatch" }, { label: "Agent", value: String(page.agents.length) }, { label: "进行中", value: String(held.length) }]} />} />;
}
