import { useState, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { EnrolledMachine, RuntimeOnboarding } from "@oc/contract/runtime-onboarding";
import { F10SettingsAdmission } from "@/floorplans";
import { systemQueries } from "@/query";
import { getPlatformBridge } from "@/platform/runtime";
import { EvidenceFooter, IdentityBand } from "@/ui";
import "./machine-onboarding.css";

const SETUP_GUIDE = "https://oc.enjoyapier.cloud/setup";
const NATIVE_AGENT_PROMPT = `请按照 ${SETUP_GUIDE} 把当前 Agent 和这台机器接入 OC。`;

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

function displayEnrolled(machine: EnrolledMachine): string {
  return machine.label?.trim() || machine.machine_ref.replace(/^machine:\/\//, "");
}

/** An unreadable Provider reads as "未能读取", never as "未启用". */
function residentText(machine: EnrolledMachine): string {
  if (machine.resident_state === "not-enabled") return "未启用";
  if (machine.resident_state === "unknown") return "未能读取";
  return machine.online === true ? "已启用 · 在线"
    : machine.online === false ? "已启用 · 离线" : "已启用 · 状态未知";
}

function displayAgent(harness: string): string {
  const value = harness.toLowerCase();
  if (value === "pi") return "Pi";
  if (value === "codex") return "Codex";
  if (value === "claude" || value === "claude-code") return "Claude";
  return harness;
}

function CopyText({ value, label }: { value: string | null; label: string }) {
  const [message, setMessage] = useState("");
  if (!value) return <p role="status">当前部署尚未提供这项接入信息。</p>;
  return <div className="oc-machine-command"><code>{value}</code><button type="button" onClick={() => {
    void getPlatformBridge().copyText(value).then(() => setMessage("已复制"), () => setMessage("复制失败，请手动复制"));
  }}>{label}</button><span role="status">{message}</span></div>;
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

export function MachineConnections({ onNavigate, navigation }: { onNavigate: (href: string) => void; navigation: ReactNode }) {
  const query = useQuery(systemQueries.onboarding());
  const [enabling, setEnabling] = useState<string | null>(null);
  // Admission is the trunk, so a Machine stays listed while the runtime
  // Provider is unreadable. `machines === null` means not read, never "none".
  const machines = query.data?.machines ?? null;
  const unread = query.isError || (!query.isPending && machines === null);
  const providerDegraded = Boolean(query.data && (query.data.availability !== "available" || query.data.error));
  const resident = (machines ?? []).filter((machine) => machine.resident_state === "enabled").length;
  const selected = (machines ?? []).find((machine) => machine.machine_ref === enabling);
  return <F10SettingsAdmission label="机器与 Agent" route={{ canonicalHref: "/cockpit?v=onboarding", restorationKey: "machine-connections-title" }}
    identity={<IdentityBand eyebrow="System · Connections" title="机器与 Agent" meta={<span>{machines ? `${machines.length} 台已接入 · ${resident} 台已启用常驻执行` : "机器状态未读取"}</span>} />}
    tertiaryNavigation={navigation}
    primary={<section className="oc-machine-overview" id="machine-connections-title" tabIndex={-1}>
      <div className="oc-machine-overview-toolbar"><p>这里确认机器接入、常驻执行和 Agent 可用性。Session、Project 和 Task 统一在工作台查看。</p><div><button type="button" disabled={query.isFetching} onClick={() => void query.refetch()}>{query.isFetching ? "正在检查…" : "重新检查"}</button><button type="button" onClick={() => onNavigate("/cockpit?v=workbench")}>前往运行中心</button></div></div>
      {query.isPending ? <p role="status" className="oc-machine-empty">正在读取机器状态…</p>
        : unread ? <div className="oc-machine-warning" role="alert"><strong>暂时无法读取机器状态</strong><p>已有连接不会因此被删除，这也不表示没有机器。请重新检查，或前往系统健康查看诊断。</p></div>
        : !machines?.length ? <div className="oc-machine-empty"><h2>还没有接入机器</h2><p>使用当前 OC 账号接入第一台开发机。</p><button type="button" onClick={() => onNavigate("/cockpit?v=onboarding&connection_view=add")}>接入新机器</button></div>
        : <>
          {providerDegraded ? <div className="oc-machine-warning" role="alert"><strong>暂时无法读取常驻执行状态</strong><p>下面的机器接入来自你的 OC 账号，不受影响。常驻执行一列显示为“未能读取”，不代表尚未启用。</p></div> : null}
          <div className="oc-machine-matrix" role="table" aria-label="机器与 Agent 状态">
            <div className="oc-machine-matrix-head" role="row"><span role="columnheader">机器</span><span role="columnheader">常驻执行</span><span role="columnheader">Agent 可用性</span><span role="columnheader">最后检查</span><span role="columnheader">操作</span></div>
            {machines.map((machine) => {
              const host = query.data?.hosts.find((row) => row.ref === machine.host_ref);
              return <article role="row" key={machine.machine_ref} data-online={machine.online === true || undefined}>
                <div role="cell"><strong>{displayEnrolled(machine)}</strong><small>{machine.machine_ref.replace(/^machine:\/\//, "")}</small></div>
                <div role="cell" data-label="常驻执行" className="oc-machine-connection-state" data-resident={machine.resident_state}><i aria-hidden /><span>{residentText(machine)}</span></div>
                <div role="cell" data-label="Agent 可用性">{host ? <AgentStates host={host} />
                  : <p className="oc-machine-agent-empty">{machine.resident_state === "not-enabled" ? "启用常驻执行后可见" : "尚未上报 Agent 状态"}</p>}</div>
                <time role="cell" data-label="最后检查" {...(machine.last_seen ? { dateTime: machine.last_seen } : {})}>{displayTime(machine.last_seen)}</time>
                <div role="cell" data-label="操作">{machine.resident_state === "not-enabled"
                  ? <button type="button" aria-expanded={enabling === machine.machine_ref} onClick={() => setEnabling((value) => value === machine.machine_ref ? null : machine.machine_ref)}>启用常驻执行</button>
                  : <button type="button" onClick={() => onNavigate(connectionDiagnosisHref(machine.host_ref ?? undefined))}>诊断</button>}</div>
              </article>;
            })}
          </div>
          {selected ? <section className="oc-machine-enable" aria-label="启用常驻执行">
            <h2>让 {displayEnrolled(selected)} 常驻执行</h2>
            <p>启用后，OC 可以在这台机器上建立 Session 并自动执行已验收的 Task。把下面这句话发给这台机器上已经安装并登录的 Agent；它会先检查前置条件，再向你确认，然后完成安装和启动。你不需要打开终端。</p>
            <CopyText value={selected.enable_prompt} label="复制给 Agent" />
            <details><summary>Agent 无法执行时的手动命令</summary><div><p>在这台机器上执行。命令已指定本机 Machine；省略它会让启用后的运行现场无法归属到这台机器。</p><CopyText value={selected.enable_command} label="复制连接命令" /></div></details>
            <button type="button" onClick={() => setEnabling(null)}>收起</button>
          </section> : null}
        </>}
    </section>}
    evidence={<EvidenceFooter {...(query.data?.observed_at ? { observedAt: query.data.observed_at } : {})} items={[{ label: "范围", value: "当前 OC 账号" }, { label: "现场", value: "工作台" }, { label: "状态", value: "实时检查" }]} />} />;
}

export function MachineOnboarding({ onNavigate, navigation }: { onNavigate: (href: string) => void; navigation: ReactNode }) {
  const query = useQuery(systemQueries.connectionSetup());
  const data = query.isError ? undefined : query.data;
  return <F10SettingsAdmission label="接入新机器" route={{ canonicalHref: "/cockpit?v=onboarding&connection_view=add", restorationKey: "machine-onboarding-title" }}
    identity={<IdentityBand eyebrow="System · Connections" title="接入新机器" meta={<span>使用同一个 OC 账号完成安装、确认和 Agent 检查</span>} />}
    tertiaryNavigation={navigation}
    primary={<main className="oc-machine-onboarding" id="machine-onboarding-title" tabIndex={-1}>
      <ol className="oc-machine-steps" aria-label="接入新机器步骤">
        <li><span>1</span><section><h2>给 Agent 发一句话</h2><p>在已经安装并登录的 Pi、Codex 或 Claude 中发送下面这句话。macOS Codex 桌面应用和 Windows Claude VS Code 扩展都支持；Agent 会自行选择本机 adapter，你不需要打开终端或复制安装命令。</p><CopyText value={NATIVE_AGENT_PROMPT} label="复制给 Agent" /></section></li>
        <li><span>2</span><section><h2>使用 OC 账号确认</h2><p>Agent 会显示一个 OC 地址。打开地址，继续使用当前 OC 账号并点击“允许接入”，再把页面显示的一次性验证码发回同一段对话。验证码十分钟后失效，并且只能使用一次。</p></section></li>
        <li><span>3</span><section><h2>新建对话开始使用</h2><p>接入完成后，在 Codex 或 Claude 的新对话用 <code>/mcp</code> 确认 <code>oc-app</code> 已连接。macOS、Linux 与 Windows 使用同一套 OC Client 和能力。接入只给出 Session 与能力；要让 OC 在这台机器上自动执行 Task，再到“机器与 Agent”对准它选择“启用常驻执行”。</p><button type="button" onClick={() => onNavigate("/cockpit?v=onboarding")}>查看机器与 Agent</button></section></li>
      </ol>
      <section aria-label="常驻 Agent 适配">
        <h2>同一 Host，多个独立 Agent 会话</h2>
        <p>以下目录表示当前部署支持的适配，不代表本机已经登录或有调用额度。先在目标机器检查依赖和授权，再创建常驻会话；不需要为每种 Agent 再启动一个 Host，也不会接管当前 IDE 对话。</p>
        {(data?.managed_agent_launchers ?? []).map((agent) => <details className="oc-machine-alternatives" key={agent.agent}>
          <summary>{agent.label}</summary><div>
            <p>{agent.strategy === "sdk" ? "使用独立 SDK 运行环境与官方授权。" : "复用原生 Agent 运行环境。"}{agent.resume === "cold" ? "恢复方式为冷恢复，不承诺原进程或 IDE 对话重连。" : "恢复行为由运行服务管理。"}</p>
            <CopyText value={agent.check_command ?? null} label="复制检查命令" />
            <CopyText value={agent.prepare_command ?? null} label="复制依赖准备命令" />
            <CopyText value={agent.resident_command ?? null} label="复制常驻启动命令" />
          </div>
        </details>)}
        {!query.isPending && !data?.managed_agent_launchers?.length ? <p role="status">适配目录尚未读取；不影响已有机器连接。</p> : null}
      </section>
      <details className="oc-machine-alternatives"><summary>其他安装方式</summary><div><p>仅在 Agent 无法自动执行接入时使用。它们仍然进入同一套 OC 账号确认流程。</p>
        {query.isPending ? <p role="status">正在读取安装信息…</p> : query.isError ? <div className="oc-machine-warning" role="alert"><p>暂时无法读取安装信息。</p><button type="button" onClick={() => void query.refetch()}>重新读取</button></div> : <>
          <h3>Windows Claude + WSL</h3><CopyText value={data?.windows_claude_command ?? null} label="复制 PowerShell 命令" />
          <h3>macOS、Linux 或 WSL 终端</h3><CopyText value={data?.bootstrap_command ?? null} label="复制 Shell 命令" />
          <h3>给已接入的机器启用常驻执行</h3><p>推荐在“机器与 Agent”里对准那台机器启用，那里给出的命令会带上它的 Machine。下面这条不带 Machine，启用后的运行现场无法归属到任何机器。</p><CopyText value={data?.connect_command ?? null} label="复制连接命令" />
        </>}
      </div></details>
    </main>}
    evidence={<EvidenceFooter items={[{ label: "身份", value: "当前 OC 账号" }, { label: "推荐", value: "原生 Agent 接入" }, { label: "Task", value: "不需要" }]} />} />;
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
