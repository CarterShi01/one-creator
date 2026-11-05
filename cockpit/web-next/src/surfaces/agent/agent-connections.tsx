import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { AgentCenterPage } from "@oc/contract/agent-center";
import { F5DenseOperations } from "@/floorplans";
import { agentQueries } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand } from "@/ui";

const SETUP_GUIDE = "https://oc.enjoyapier.cloud/setup";
const NATIVE_AGENT_PROMPT = `请按照 ${SETUP_GUIDE} 把当前 Agent 和这台机器接入 OC。`;

type ConnectionState = "working" | "ready" | "attention" | "offline";
type RuntimePage = AgentCenterPage["runtime"];
type ConnectionsPage = AgentCenterPage["connections"];
type Host = ConnectionsPage["hosts"][number];

interface AgentLocation {
  readonly hostRef: string;
  readonly hostName: string;
  readonly machineRef: string | null;
  readonly online: boolean | null;
  readonly check: Host["checks"][number] | null;
}

interface AgentConnection {
  readonly key: string;
  readonly label: string;
  readonly harness: string;
  readonly runtimeRefs: readonly string[];
  readonly locations: readonly AgentLocation[];
  readonly activeSessions: number;
  readonly state: ConnectionState;
}

function normalizedHarness(value: string | null | undefined): string {
  const normalized = (value ?? "unknown").trim().toLowerCase()
    .replace(/^(?:agent|harness):\/\//, "").replace(/^hand:/, "").replaceAll("_", "-");
  if (normalized === "claude-code" || normalized.startsWith("claude")) return "claude";
  if (normalized.startsWith("codex")) return "codex";
  if (normalized.startsWith("pi")) return "pi";
  return normalized;
}

function displayAgent(value: string): string {
  return value === "claude" ? "Claude" : value === "codex" ? "Codex" : value === "pi" ? "Pi" : value;
}

function stateOf(locations: readonly AgentLocation[], activeSessions: number): ConnectionState {
  if (activeSessions > 0) return "working";
  if (locations.some((location) => location.online === true && location.check?.usable)) return "ready";
  if (locations.some((location) => location.check && location.check.state !== "unknown")) return "attention";
  return "offline";
}

function connectionRows(runtime: RuntimePage, connections: ConnectionsPage): AgentConnection[] {
  const keys = new Map<string, { label: string; runtimeRefs: Set<string>; locations: AgentLocation[] }>();
  const ensure = (harness: string, label?: string) => {
    const key = normalizedHarness(harness);
    const current = keys.get(key) ?? { label: label ?? displayAgent(key), runtimeRefs: new Set<string>(), locations: [] };
    if (label && current.label === displayAgent(key)) current.label = label;
    keys.set(key, current);
    return current;
  };
  for (const agent of runtime.resources.agents) {
    const row = ensure(agent.harness ?? agent.name ?? agent.ref, agent.name ?? displayAgent(normalizedHarness(agent.harness)));
    row.runtimeRefs.add(agent.ref);
  }
  for (const host of connections.hosts) {
    for (const check of host.checks) ensure(check.harness).locations.push({
      hostRef: host.ref,
      hostName: host.name?.trim() || host.machine_ref?.replace(/^machine:\/\//, "") || host.ref.replace(/^host:\/\//, ""),
      machineRef: host.machine_ref,
      online: host.online,
      check,
    });
  }
  return [...keys.entries()].map(([key, value]) => {
    const activeSessions = runtime.sessions.filter((session) => session.category === "running" && (
      value.runtimeRefs.has(session.agent_ref ?? "") || normalizedHarness(session.agent_name) === key
    )).length;
    return { key, label: value.label, harness: key, runtimeRefs: [...value.runtimeRefs], locations: value.locations, activeSessions, state: stateOf(value.locations, activeSessions) };
  }).sort((left, right) => ({ working: 0, ready: 1, attention: 2, offline: 3 })[left.state] - ({ working: 0, ready: 1, attention: 2, offline: 3 })[right.state] || left.label.localeCompare(right.label));
}

function CopyText({ value, label }: { readonly value: string | null; readonly label: string }) {
  const [status, setStatus] = useState("");
  if (!value) return <p role="status">当前部署尚未提供这项接入信息。</p>;
  return <div className="oc-agent-copy"><code>{value}</code><button type="button" onClick={() => {
    void getPlatformBridge().copyText(value).then(() => setStatus("已复制"), () => setStatus("复制失败，请手动复制"));
  }}>{label}</button><span role="status">{status}</span></div>;
}

function stateLabel(state: ConnectionState): string {
  return ({ working: "正在工作", ready: "可用", attention: "需处理", offline: "未连接" })[state];
}

export function AgentConnectionsSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: React.ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const center = useQuery(agentQueries.center());
  const [showSetup, setShowSetup] = useState(false);
  const rows = useMemo(() => center.data ? connectionRows(center.data.runtime, center.data.connections) : [], [center.data]);
  const selectedKey = route.params.agent ? normalizedHarness(route.params.agent) : null;
  const selected = rows.find((row) => row.key === selectedKey
    || row.runtimeRefs.some((ref) => normalizedHarness(ref) === selectedKey));
  const machines = center.data?.connections.machines;
  const unhosted = (machines ?? []).filter((machine) => !machine.host_ref);
  const select = (key: string | null) => {
    const params = new URLSearchParams({ v: "agent", agent_view: "connections" });
    if (key) params.set("agent", key);
    onNavigate(`/cockpit?${params.toString()}`);
  };
  if (center.isPending) return <section className="oc-agent-state" aria-busy="true"><span>AGENT DIRECTORY</span><h1>正在汇合 Agent 与运行位置</h1></section>;
  if (center.isError || !center.data) return <section className="oc-agent-state" role="alert"><span>SOURCE FAILURE</span><h1>Agent 连接暂不可达</h1><p>已有接入不会因此被删除，也不会被显示成“没有”。</p><button type="button" onClick={() => void center.refetch()}>重新读取</button></section>;
  const { connections } = center.data;
  return <F5DenseOperations label="Agent Connections" state={center.data.runtime.partial || connections.availability !== "available" ? "partial" : "normal"} route={{ canonicalHref: "/cockpit?v=agent&agent_view=connections", detailParam: "agent", detailPresentation: "drawer", selectionActive: Boolean(selected || showSetup), restorationKey: "agent-connections-title" }}
    identity={<IdentityBand eyebrow="Agent" title="Agent 与连接" meta={<span>{rows.length} 个 Agent · {rows.reduce((count, row) => count + row.locations.length, 0)} 个运行位置</span>} actions={<button type="button" onClick={() => { setShowSetup(true); select(null); }}>＋ 接入 Agent</button>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>先看 Agent 是否可用；只有需要定位问题时，才展开它所在的机器。</p><button type="button" disabled={center.isFetching} onClick={() => void center.refetch()}>{center.isFetching ? "正在检查…" : "重新检查"}</button></div>}
    primary={<main className="oc-agent-directory" id="agent-connections-title" tabIndex={-1}>
      {connections.availability !== "available" || connections.error ? <aside className="oc-agent-warning" role="status"><strong>部分连接状态未读取</strong><p>{connections.error?.message ?? "未读取到的运行位置不会被当作离线。"}</p></aside> : null}
      <section className="oc-agent-status-rail" aria-label="Agent 状态轨道">{rows.map((row) => <button type="button" key={row.key} data-state={row.state} aria-current={selected?.key === row.key || undefined} onClick={() => { setShowSetup(false); select(row.key); }}><i aria-hidden /><span><strong>{row.label}</strong><small>{stateLabel(row.state)}</small></span><em>{row.locations.length} 个位置 · {row.activeSessions} 个工作现场</em></button>)}</section>
      {!rows.length ? <section className="oc-agent-empty"><h2>尚未接入 Agent</h2><p>产品可独立使用。所选外部 Agent 可经共同 MCP 访问产品；常驻 Provider 上报与 Host 运行位置不代表全部 MCP 身份。</p><button type="button" onClick={() => setShowSetup(true)}>查看接入方式</button></section> : null}
      {unhosted.length ? <details className="oc-agent-unhosted"><summary>{unhosted.length} 个运行位置尚未承载 Agent</summary>{unhosted.map((machine) => <article key={machine.machine_ref}><div><strong>{machine.label ?? machine.machine_ref.replace(/^machine:\/\//, "")}</strong><small>{machine.resident_state === "not-enabled" ? "尚未启用常驻执行" : "等待 Host 上报"}</small></div>{machine.enable_prompt ? <CopyText value={machine.enable_prompt} label="复制给 Agent" /> : null}</article>)}</details> : null}
    </main>}
    detail={showSetup ? <aside className="oc-agent-detail" aria-label="接入 Agent"><span>CONNECT AGENT</span><h2>让 Agent 接入 OC</h2><p>在目标机器上已经安装并登录的 Agent 中发送下面这句话。Agent 会选择本机适配并引导你用当前 OC 账号确认。</p><CopyText value={NATIVE_AGENT_PROMPT} label="复制给 Agent" /><ol><li>把提示发给 Codex、Claude 或 Pi</li><li>打开 Agent 返回的 OC 地址并允许接入</li><li>把一次性验证码发回同一段对话</li></ol>{connections.setup.managed_agent_launchers.length ? <details><summary>常驻 Agent 适配</summary><section aria-label="常驻 Agent 适配"><p>这些是当前部署支持的适配，不代表本机已经登录或有调用额度。</p>{connections.setup.managed_agent_launchers.map((agent) => <details key={agent.agent}><summary>{agent.label}</summary><div><CopyText value={agent.check_command ?? null} label="复制检查命令" /><CopyText value={agent.prepare_command ?? null} label="复制准备命令" /><CopyText value={agent.resident_command ?? null} label="复制常驻命令" /><small>{agent.resume === "cold" ? "恢复方式为冷恢复。" : "恢复由运行服务管理。"}</small></div></details>)}</section></details> : null}<details><summary>Agent 无法自动接入时</summary><div><CopyText value={connections.setup.bootstrap_command} label="复制安装命令" /><CopyText value={connections.setup.windows_claude_command} label="复制 Windows 命令" /><CopyText value={connections.setup.connect_command} label="复制连接命令" /></div></details><button type="button" onClick={() => setShowSetup(false)}>完成</button></aside> : selected ? <aside className="oc-agent-detail"><span>{stateLabel(selected.state).toUpperCase()}</span><h2>{selected.label}</h2><code>{selected.runtimeRefs.join(" · ") || selected.harness}</code><dl><div><dt>当前工作</dt><dd>{selected.activeSessions}</dd></div><div><dt>运行位置</dt><dd>{selected.locations.length}</dd></div></dl><section>{selected.locations.map((location) => <article key={location.hostRef} data-online={location.online === true || undefined}><header><strong>{location.hostName}</strong><span>{location.online === true ? "在线" : location.online === false ? "离线" : "未知"}</span></header><p>{location.check ? stateLabel(location.check.usable ? "ready" : location.check.state === "unknown" ? "offline" : "attention") : "尚未检查"}</p><small>{location.machineRef ?? location.hostRef}</small><button type="button" onClick={() => onNavigate(`/?v=onboarding&system=health&health_view=connections&source=${encodeURIComponent(location.hostRef)}`)}>连接诊断</button></article>)}</section></aside> : <aside className="oc-agent-detail"><span>AGENT FIRST</span><h2>选择一个 Agent</h2><p>查看它能在哪些位置运行、是否需要登录，以及当前承载了多少工作现场。</p></aside>}
    evidence={<EvidenceFooter observedAt={center.data.observed_at} items={[{ label: "Agent", value: "Runtime Center" }, { label: "位置", value: "OC Account + Host" }, { label: "状态", value: "Provider observation" }]} />} />;
}
