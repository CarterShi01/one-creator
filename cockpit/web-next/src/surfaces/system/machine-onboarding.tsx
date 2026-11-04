import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { F10SettingsAdmission } from "@/floorplans";
import { systemQueries } from "@/query";
import { EvidenceFooter, IdentityBand } from "@/ui";
import "./machine-onboarding.css";

const stateLabels = {
  ready: "可用", "binary-missing": "未安装", "needs-auth": "需要登录",
  "version-too-low": "需要更新", unknown: "尚未确认",
} as const;
const stateRemedies = {
  ready: "可以通过 OC 使用",
  "binary-missing": "请使用 Agent 自己的安装方式完成安装",
  "needs-auth": "请在这台机器上使用 Agent 自己的登录方式重新登录",
  "version-too-low": "请更新这台机器上的 Agent",
  unknown: "重新检查后仍未知时，请查看连接诊断",
} as const;

function displayTime(value?: string | null): string {
  return value ? new Date(value).toLocaleString("zh-CN", { hour12: false }) : "—";
}

function displayMachine(host: RuntimeOnboarding["hosts"][number]): string {
  return host.name?.trim() || host.machine_ref?.replace(/^machine:\/\//, "") || "未命名机器";
}

function displayAgent(harness: string): string {
  const value = harness.toLowerCase();
  if (value === "pi") return "Pi";
  if (value === "codex") return "Codex";
  if (value === "claude" || value === "claude-code") return "Claude";
  return harness;
}

function AgentStates({ host, detailed = false }: { host: RuntimeOnboarding["hosts"][number]; detailed?: boolean }) {
  if (!host.checks.length) return <p className="oc-machine-agent-empty">尚未上报 Agent 状态</p>;
  return <ul className="oc-machine-agent-states">
    {host.checks.map((check) => <li key={check.harness} data-usable={check.usable || undefined}>
      <div><strong>{displayAgent(check.harness)}</strong><span>{stateLabels[check.state]}</span></div>
      {detailed ? <small>{stateRemedies[check.state]}</small> : null}
    </li>)}
  </ul>;
}

function connectionDiagnosisHref(hostRef?: string): string {
  const params = new URLSearchParams({ v: "onboarding", system: "health", health_view: "connections" });
  if (hostRef) params.set("source", hostRef);
  return `/cockpit?${params.toString()}`;
}

export function ConnectionDiagnostics({ navigation, selectedRef, onNavigate }: { navigation: ReactNode; selectedRef?: string; onNavigate: (href: string) => void }) {
  const query = useQuery(systemQueries.onboarding());
  const hosts = query.data?.hosts ?? [];
  const selected = hosts.find((host) => host.ref === selectedRef);
  const rows = selected ? [selected] : hosts;
  return <F10SettingsAdmission label="连接诊断" route={{ canonicalHref: connectionDiagnosisHref(selectedRef), restorationKey: "connection-diagnostics-title" }}
    identity={<IdentityBand eyebrow="System · Health" title="连接诊断" meta={<span>{rows.length} 项机器观测 · 仅用于排障</span>} actions={<button type="button" disabled={query.isFetching} onClick={() => void query.refetch()}>{query.isFetching ? "正在检查…" : "重新检查"}</button>} />}
    tertiaryNavigation={navigation}
    primary={<section className="oc-machine-diagnostics" id="connection-diagnostics-title" tabIndex={-1}>
      <p>这里显示机器关联和 Agent 检查的技术事实，不代表当前 Session，也不会修改机器。</p>
      {selected ? <button type="button" onClick={() => onNavigate(connectionDiagnosisHref())}>查看全部机器诊断</button> : null}
      {query.isPending ? <p role="status">正在读取连接诊断…</p>
        : query.isError ? <div className="oc-machine-warning" role="alert"><strong>连接诊断不可达</strong><p>不会把读取失败显示为没有机器。</p></div>
        : !rows.length ? <div className="oc-machine-empty"><h2>没有机器诊断记录</h2><p>接入机器后再重新检查。</p></div>
        : rows.map((host) => <article className="oc-machine-diagnostic" key={host.ref}>
          <header><div><h2>{displayMachine(host)}</h2><code>{host.ref}</code></div><span data-online={host.online === true || undefined}>{host.online === true ? "在线" : host.online === false ? "离线" : "未知"}</span></header>
          <dl><div><dt>OC Machine</dt><dd>{host.machine_ref ?? "未关联"}</dd></div><div><dt>后台状态</dt><dd>{host.status}</dd></div><div><dt>观测时间</dt><dd>{displayTime(host.observed_at)}</dd></div></dl>
          <AgentStates host={host} detailed />
        </article>)}
    </section>}
    evidence={<EvidenceFooter {...(query.data?.observed_at ? { observedAt: query.data.observed_at } : {})} items={[{ label: "诊断来源", value: "Agent 运行服务" }, { label: "账号关联", value: query.data?.owner_ref ?? "尚未确认" }]} />} />;
}
