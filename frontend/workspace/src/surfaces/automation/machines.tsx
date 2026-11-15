import { useState, type ReactNode } from "react";
import { fallbackPoll } from "@/query/resource-changes";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { DispatchMachine } from "@oc/contract/work-dispatch";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import { agentApi, agentQueries, autopilotInstallCommand, instantLabel, machineLoadLabel, queryKeys, taskDetailHref, taskProjectLabel } from "@/query";

/**
 * OC 自动驾驶 (OC Autopilot, ADR 0155): only for people who want their Agents
 * to work on their own. Like a CI provider's self-hosted runners page: what it
 * is, the machines, and "Add machine" with a one-time install code.
 */

function MachineCard({ machine, labels, busy, onRemove, onNavigate }: {
  readonly machine: DispatchMachine;
  readonly labels: ReadonlyMap<string, string>;
  readonly busy: boolean;
  readonly onRemove: (machine: DispatchMachine) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  return <article className="oc-dispatch-project" data-paused={!machine.online || undefined}>
    <div><strong>{machine.label}</strong><small>{machine.online ? "在线 · 随叫随到" : `离线 · 最后在线 ${instantLabel(machine.last_seen_at)}`}{machine.version ? ` · v${machine.version}` : ""}</small></div>
    <span>{machine.agents.length ? machine.agents.map((agent) => labels.get(agent) ?? agent).join("、") : "没有就绪的 Agent"} · {machineLoadLabel(machine)}</span>
    <span>{machine.projects.length ? `服务：${machine.projects.join("、")}` : "还没有设置项目文件夹（在那台机器上运行 oc-autopilot project add）"}</span>
    <span>{machine.held.length ? machine.held.map((lease) => {
      const href = taskDetailHref(lease.task_id);
      return <a key={lease.lease_id} href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{taskProjectLabel(lease.project)} #{lease.task_id}{lease.last_progress ? `：${lease.last_progress.summary}` : ""}</a>;
    }) : "空闲"}</span>
    {confirming
      ? <span><button type="button" disabled={busy} onClick={() => onRemove(machine)}>确认移除并吊销凭据</button><button type="button" onClick={() => setConfirming(false)}>取消</button></span>
      : <button type="button" onClick={() => setConfirming(true)}>移除</button>}
  </article>;
}

function AddMachine({ known, onClose }: { readonly known: ReadonlySet<string>; readonly onClose: () => void }) {
  const setup = useQuery(agentQueries.autopilotSetup());
  const registration = useMutation({ mutationFn: agentApi.createAutopilotRegistration });
  const dispatch = useQuery({ ...agentQueries.dispatch(), refetchInterval: () => fallbackPoll(registration.data ? 3_000 : 15_000) });
  const [copied, setCopied] = useState(false);
  const command = registration.data ? autopilotInstallCommand(setup.data, registration.data.token) : null;
  const joined = (dispatch.data?.machines ?? []).filter((machine) => machine.online && !known.has(machine.machine));
  return <section className="oc-dispatch-group" aria-labelledby="autopilot-add-title">
    <header><h2 id="autopilot-add-title">添加一台机器</h2><button type="button" onClick={onClose}>关闭</button></header>
    <ol className="oc-autopilot-steps">
      <li>在要自动干活的机器上准备好 Agent：安装并登录 Claude Code、Codex 或其他支持的 Agent。当前安装包支持 Linux x86_64 与 arm64，不需要系统 Python。</li>
      <li>生成安装命令（含一次性安装码，1 小时内有效，只能用一次）：
        {setup.isPending ? <p>正在读取安装信息…</p> : !setup.data?.install_command
          ? <p role="alert">这个 OC 还没有配置自动驾驶的下载地址（OC_OFFICIAL_HOME_ORIGIN），请联系管理员。</p>
          : command
            ? <div className="oc-autopilot-command"><code>{command}</code><button type="button" onClick={() => void navigator.clipboard?.writeText(command).then(() => setCopied(true)).catch(() => undefined)}>{copied ? "已复制" : "复制"}</button></div>
            : <button type="button" disabled={registration.isPending} onClick={() => registration.mutate()}>{registration.isPending ? "正在生成…" : "生成安装命令"}</button>}
        {registration.isError ? <p role="alert">{registration.error instanceof Error ? registration.error.message : "生成失败"}</p> : null}
      </li>
      <li>在那台机器的终端里粘贴运行。装好后它会自动连上这个 OC、启动后台服务，并问你为哪些项目、在哪个文件夹干活。</li>
    </ol>
    {command ? joined.length
      ? <p className="oc-autopilot-ready" role="status">已上线：{joined.map((machine) => machine.label).join("、")}。现在新建任务时选「自动驾驶」即可。</p>
      : <p aria-live="polite">等待机器上线…</p> : null}
    {setup.data?.agents.length ? <small>支持的 Agent：{setup.data.agents.map((agent) => agent.label).join("、")}。</small> : null}
  </section>;
}

export function AutopilotSurface({ navigation, onNavigate }: {
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.autopilotSetup());
  const [adding, setAdding] = useState(false);
  const remove = useMutation({
    mutationFn: (machine: DispatchMachine) => agentApi.removeAutopilotMachine(machine.machine),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: queryKeys.agent.all }); },
  });
  const machines = dispatch.data?.machines ?? [];
  const labels = new Map((setup.data?.agents ?? []).map((agent) => [agent.id, agent.label] as const));
  const online = machines.filter((machine) => machine.online);
  return <F5DenseOperations label="OC Autopilot" state={(dispatch.isError && dispatch.data === undefined) ? "partial" : "normal"} route={{ canonicalHref: "/cockpit?v=agent&agent_view=autopilot", restorationKey: "agent-autopilot-title" }}
    identity={<IdentityBand eyebrow="Agent" title="自动驾驶" meta={<span>{online.length} 台机器在线 · {machines.reduce((total, machine) => total + machine.held.length, 0)} 个任务在做</span>}
      actions={<button type="button" onClick={() => setAdding(true)}>＋ 添加机器</button>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>只在你想让 Agent 自己干活时才需要：把 OC 自动驾驶装在跑 Agent 的机器上，它会领取「自动驾驶」任务，一轮轮推进到验收通过，卡住自动重来，叫停几秒内生效。只用 MCP 接入 Agent 不需要它。</p><button type="button" disabled={dispatch.isFetching} onClick={() => void dispatch.refetch()}>{dispatch.isFetching ? "正在刷新…" : "刷新"}</button></div>}
    primary={<main className="oc-dispatch" id="agent-autopilot-title" tabIndex={-1}>
      {adding ? <AddMachine known={new Set(machines.map((machine) => machine.machine))} onClose={() => setAdding(false)} /> : null}
      {remove.isError ? <p className="oc-dispatch-error" role="alert">{remove.error instanceof Error ? remove.error.message : "移除失败"}</p> : null}
      <section className="oc-dispatch-group" aria-labelledby="autopilot-machines-title">
        <header><h2 id="autopilot-machines-title">机器</h2><small>{machines.length} 台</small></header>
        {dispatch.isPending ? <p>正在读取机器…</p>
          : machines.length ? <div className="oc-dispatch-projects">{machines.map((machine) => <MachineCard key={machine.machine} machine={machine} labels={labels} busy={remove.isPending} onRemove={(item) => remove.mutate(item)} onNavigate={onNavigate} />)}</div>
          : <p>还没有机器。点「添加机器」，在跑 Agent 的机器上运行一条命令即可。</p>}
      </section>
    </main>}
    detail={null}
    evidence={<EvidenceFooter {...(dispatch.data ? { observedAt: dispatch.data.observed_at } : {})} items={[
      { label: "在线", value: String(online.length) },
      { label: "并发合计", value: String(online.reduce((total, machine) => total + machine.capacity, 0)) },
    ]} />} />;
}
