import { useEffect, useState, type ReactNode } from "react";
import { fallbackPoll } from "@/query/resource-changes";
import { getPlatformBridge } from "@/platform/runtime";
import {
  HOSTED_AGENT_STATE_LABEL, HOSTING_CONFIRM_LABEL, HOSTING_DEGRADED, HOSTING_ERRORS,
  type HostedAgent, type HostingBridge, type HostingState,
} from "@/platform/hosting";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { DispatchMachine } from "@oc/contract/work-dispatch";
import { agentApi, agentQueries, hostingInstallCommand, instantLabel, machineLoadLabel, queryKeys, taskDetailHref, taskProjectLabel } from "@/query";

/**
 * 自动化 › 执行 › 托管: the computers whose OC application starts Agents and
 * takes 托管 Tasks by itself. On this computer it is one block that walks
 * through two steps in place; a computer without a desktop is added with one
 * command. Every line here says only what the hosting component reported.
 */

type Confirm = HostingState["confirm"];
const CONFIRM_LEVELS: readonly { readonly value: Confirm; readonly label: string }[] =
  (["ask", "project-files", "never"] as const).map((value) => ({ value, label: HOSTING_CONFIRM_LABEL[value] }));

function copy(text: string, done: () => void) {
  void getPlatformBridge().copyText(text).then(done).catch(() => undefined);
}

/** ① The Agents on this computer, each with the one thing that would make it ready. */
function AgentRows({ state, bridge, working, act }: {
  readonly state: HostingState; readonly bridge: HostingBridge; readonly working: string | null;
  readonly act: (name: string, task: () => Promise<HostingState>) => Promise<void>;
}) {
  const [copied, setCopied] = useState("");
  const agents = state.agents;
  const action = (agent: HostedAgent): ReactNode => {
    if (agent.state === "needs-auth" && agent.loginHint) {
      return <button type="button" disabled={working !== null}
        onClick={() => { void act("login", () => bridge.openLogin(agent.id)); }}>打开终端登录</button>;
    }
    if ((agent.state === "not-installed" || agent.state === "version-too-low") && agent.installHint) {
      return <button type="button" onClick={() => copy(agent.installHint, () => setCopied(agent.id))}>
        {copied === agent.id ? "已复制" : agent.state === "version-too-low" ? "复制更新命令" : "复制安装命令"}</button>;
    }
    return null;
  };
  return <div className="oc-hosting__step" aria-labelledby="hosting-agents-title">
    <h3 id="hosting-agents-title">① 这台电脑上的 Agent</h3>
    {agents === null ? <p role="status">正在检查这台电脑上的 Agent…</p>
      : !agents.length ? <p>没有读到可托管的 Agent。</p>
        : <ul className="oc-hosting__agents">{agents.map((agent) => <li key={agent.id} data-state={agent.state}>
          <i aria-hidden="true" /><strong>{agent.label}</strong>
          <span>{HOSTED_AGENT_STATE_LABEL[agent.state]}</span>
          {action(agent)}
        </li>)}</ul>}
    <div className="oc-hosting__foot"><small>至少要有一个就绪。</small>
      <button type="button" disabled={working !== null} onClick={() => { void act("detect", () => bridge.detectAgents()); }}>
        {working === "detect" ? "正在检查…" : "重新检查"}</button></div>
    <small>这里只列支持本机托管协议的 Agent。OpenCode 支持托管；OpenClaw 是另一款产品，目前只支持在「接入 Agent」中连接 OC。</small>
  </div>;
}

/** ② Which Projects, and their folders on this computer. Kept on this computer only. */
function ProjectRows({ state, bridge, projects, working, act }: {
  readonly state: HostingState; readonly bridge: HostingBridge; readonly projects: readonly string[]; readonly working: string | null;
  readonly act: (name: string, task: () => Promise<HostingState>) => Promise<void>;
}) {
  const [project, setProject] = useState("");
  const mapped = Object.entries(state.projects);
  const unmapped = projects.filter((slug) => !(slug in state.projects));
  return <div className="oc-hosting__step" aria-labelledby="hosting-projects-title">
    <h3 id="hosting-projects-title">② 让它在哪些项目里干活</h3>
    {mapped.length ? <ul className="oc-hosting__projects">{mapped.map(([slug, folder]) => <li key={slug}>
      <strong>{slug}</strong><span aria-hidden="true">→</span><code>{folder}</code>
      <button type="button" disabled={working !== null} onClick={() => { void act("add-project", () => bridge.addProject(slug)); }}>更换</button>
      <button type="button" data-variant="quiet" disabled={working !== null} onClick={() => { void act("remove-project", () => bridge.removeProject(slug)); }}>移除</button>
    </li>)}</ul> : null}
    {unmapped.length ? <div className="oc-hosting__add">
      <label><span>＋ 添加一个项目和它在这台电脑上的文件夹</span>
        <select id="hosting-project" value={project} onChange={(event) => setProject(event.target.value)}>
          <option value="">选择一个项目</option>
          {unmapped.map((slug) => <option key={slug} value={slug}>{slug}</option>)}
        </select></label>
      <button id="hosting-add-project" type="button" disabled={working !== null || !project}
        onClick={() => { void act("add-project", () => bridge.addProject(project)).then(() => setProject("")); }}>选择文件夹…</button>
    </div> : projects.length ? null : <small>这个 OC 里还没有项目。</small>}
  </div>;
}

/** 设置: how many at once, which operations need the person, and starting with the computer. */
function Settings({ state, bridge, working, act, onRemove }: {
  readonly state: HostingState; readonly bridge: HostingBridge; readonly working: string | null;
  readonly act: (name: string, task: () => Promise<HostingState>) => Promise<void>;
  readonly onRemove: () => void;
}) {
  const [removing, setRemoving] = useState(false);
  return <div className="oc-hosting__settings">
    <label className="oc-hosting__row"><span>同时做几个任务</span>
      <select id="hosting-concurrency" value={state.concurrency} disabled={working !== null}
        onChange={(event) => { void act("configure", () => bridge.configure({ concurrency: Number(event.target.value) })); }}>
        {[1, 2, 3, 4].map((count) => <option key={count} value={count}>{count}</option>)}
      </select></label>
    <fieldset className="oc-hosting__confirm"><legend>遇到要确认的操作</legend>
      {CONFIRM_LEVELS.map((level) => <label key={level.value}>
        <input type="radio" name="hosting-confirm" value={level.value} checked={state.confirm === level.value} disabled={working !== null}
          onChange={() => { void act("configure", () => bridge.configure({ confirm: level.value })); }} />
        <span>{level.label}{level.value === "project-files" ? "（默认）" : ""}</span>
      </label>)}
      {state.confirm === "never" ? <p className="oc-hosting__warning" role="alert">都不问：Agent 会不经确认执行任何命令。只建议在专用的虚拟机里用。</p> : null}
    </fieldset>
    <label className="oc-hosting__check">
      <input type="checkbox" checked={state.autostart} disabled={working !== null}
        onChange={(event) => { void act("configure", () => bridge.configure({ autostart: event.target.checked })); }} />
      <span>开机后自动托管</span></label>
    {state.enabled ? removing
      ? <p className="oc-hosting__foot">移除后这台电脑的托管凭据立即作废。
        <button type="button" data-variant="danger" disabled={working !== null} onClick={() => { setRemoving(false); onRemove(); }}>确认移除</button>
        <button type="button" data-variant="quiet" onClick={() => setRemoving(false)}>取消</button></p>
      : <p className="oc-hosting__foot"><button id="hosting-remove" type="button" data-variant="quiet" onClick={() => setRemoving(true)}>从 OC 移除这台电脑</button></p> : null}
  </div>;
}

/** This computer: turn hosting on in two steps, then one truthful line and one action. */
function LocalHosting({ bridge, projects, onAddMachine }: {
  readonly bridge: HostingBridge; readonly projects: readonly string[]; readonly onAddMachine: () => void;
}) {
  const client = useQueryClient();
  const [state, setState] = useState<HostingState | null>(null);
  const [working, setWorking] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [setup, setSetup] = useState(false);
  const [resumeAfterLogin, setResumeAfterLogin] = useState(true);
  const [open, setOpen] = useState<"agents" | "settings" | null>(null);

  useEffect(() => {
    let stopped = false;
    const off = bridge.observe((next) => { if (!stopped) setState(next); });
    void bridge.state().then((next) => { if (!stopped) setState(next); }, () => { if (!stopped) setFailure("component_failed"); });
    return () => { stopped = true; off(); };
  }, [bridge]);

  /** Every action answers with the new state; a failure is said in plain words and changes nothing else. */
  async function act(name: string, task: () => Promise<HostingState>) {
    if (working) return;
    setWorking(name); setFailure(null);
    try {
      setState(await task());
      await client.invalidateQueries({ queryKey: queryKeys.agent.all });
    } catch (error) {
      const code = (error as { code?: string } | null)?.code;
      const message = error instanceof Error ? error.message : "";
      setFailure(code ?? Object.keys(HOSTING_ERRORS).find((key) => HOSTING_ERRORS[key] === message) ?? "component_failed");
    } finally { setWorking(null); }
  }

  // Entering the steps reads the Agents at once; nobody has to press "check".
  const agentsUnread = state?.agents === null;
  useEffect(() => {
    if (setup && agentsUnread) void act("detect", () => bridge.detectAgents());
  }, [setup, agentsUnread]); // eslint-disable-line react-hooks/exhaustive-deps

  if (!state) return <section className="oc-hosting" aria-labelledby="hosting-local-title" aria-busy="true">
    <header><h2 id="hosting-local-title">这台电脑</h2></header><p>正在读取托管状态…</p></section>;

  const problem = failure ?? state.error;
  const active = state.phase === "on" || state.phase === "starting" || state.phase === "stopping";
  const ready = (state.agents ?? []).filter((agent) => agent.state === "ready" && agent.allowed);
  const degraded = active && state.status === "degraded" && state.degradedReason;
  const badge = !state.available ? "不可用" : state.phase === "starting" ? "正在开启" : state.phase === "stopping" ? "正在停止"
    : degraded || state.phase === "error" ? "需要处理" : active ? "托管中" : "未开启";
  const tone = !state.available ? "muted" : degraded || state.phase === "error" ? "attention" : active ? "on" : "off";
  const blocked = !ready.length ? (state.agents === null ? "正在检查 Agent…" : "还没有就绪的 Agent")
    : !Object.keys(state.projects).length ? "还没有选项目文件夹" : "";
  const needsLogin = (state.agents ?? []).find((agent) => agent.state === "needs-auth");

  const degradedAction = (): ReactNode => {
    switch (state.degradedReason) {
      case "no-agent-ready": return needsLogin
        ? <button type="button" data-variant="primary" disabled={working !== null} onClick={() => { void act("login", () => bridge.openLogin(needsLogin.id)); }}>打开终端登录</button>
        : <button type="button" data-variant="primary" onClick={() => setOpen("agents")}>查看 Agent</button>;
      case "no-project-folder": return <button type="button" data-variant="primary" onClick={() => setOpen("agents")}>添加项目文件夹</button>;
      case "daily-cap-reached": return <button type="button" onClick={() => setOpen("settings")}>调整上限</button>;
      default: return null;
    }
  };

  return <section className="oc-hosting" aria-labelledby="hosting-local-title" data-phase={state.phase} data-tone={tone}>
    <header><h2 id="hosting-local-title">这台电脑</h2>{state.machineLabel ? <small>{state.machineLabel}</small> : null}
      <span id="hosting-phase" data-tone={tone}><i aria-hidden="true" />{badge}</span></header>
    {problem ? <p className="oc-dispatch-error" role="alert">{HOSTING_ERRORS[problem] ?? HOSTING_ERRORS.component_failed}</p> : null}

    {!state.available ? <div className="oc-hosting__line">
      <p>这个版本的 OC 在这台电脑的系统上还不能托管。</p>
      <button type="button" onClick={onAddMachine}>添加没有桌面的电脑</button></div>

      : !active && !setup ? <>
        <p>让这台电脑上的 OC 替你启动 Agent 干活：它自己领取「托管」的任务，一轮轮推进到验收通过。用的是这里已经装好并登录的 Agent，不需要安装别的东西。</p>
        <div className="oc-hosting__primary">
          <button id="hosting-enable" type="button" data-variant="primary" disabled={working !== null}
            onClick={() => setSetup(true)}>在这台电脑上开启托管</button></div>
        {state.enabled ? <details className="oc-hosting__fold" open={open === "settings"}><summary>设置</summary>
          <Settings state={state} bridge={bridge} working={working} act={act} onRemove={() => { void act("remove", () => bridge.remove()); }} /></details> : null}
      </>

      : !active ? <div className="oc-hosting__setup">
        <AgentRows state={state} bridge={bridge} working={working} act={act} />
        <ProjectRows state={state} bridge={bridge} projects={projects} working={working} act={act} />
        <label className="oc-hosting__check">
          <input type="checkbox" checked={resumeAfterLogin} disabled={working !== null}
            onChange={(event) => setResumeAfterLogin(event.target.checked)} />
          <span>登录电脑后自动继续托管（推荐）</span>
        </label>
        {!resumeAfterLogin ? <small>不自动继续：重启或退出 OC 后，需要你手动打开 OC，托管才会恢复。</small> : null}
        <div className="oc-hosting__primary">
          {blocked ? <small role="status">{blocked}，所以还不能开始。</small> : null}
          <button type="button" data-variant="quiet" onClick={() => setSetup(false)}>取消</button>
          <button type="button" data-variant="primary" disabled={working !== null || Boolean(blocked)}
            onClick={() => { void act("enable", async () => {
              const enabled = await bridge.enable();
              return enabled.autostart === resumeAfterLogin ? enabled : bridge.configure({ autostart: resumeAfterLogin });
            }).then(() => setSetup(false)); }}>
            {working === "enable" ? "正在开启…" : resumeAfterLogin ? "完成，自动继续托管" : "完成，开始托管"}</button>
        </div>
      </div>

      : <>
        <div className="oc-hosting__line" role="status">
          {degraded ? <p>{HOSTING_DEGRADED[state.degradedReason!]}{state.degradedReason === "no-agent-ready" && needsLogin ? ` ${needsLogin.label} 需要登录。` : ""}</p>
            : <p>{state.phase === "starting" ? "正在开启托管…" : state.phase === "stopping" ? "正在停止托管…"
              : `${ready.length} 个 Agent 就绪 · 正在做 ${state.holds.length} 个任务 · 今天已做 ${state.tasksToday} 个`}</p>}
          {degraded ? degradedAction() : null}
          <button id="hosting-disable" type="button" disabled={working !== null || state.phase === "stopping"}
            onClick={() => { void act("disable", () => bridge.disable()); }}>{working === "disable" ? "正在停止…" : "停止托管"}</button>
        </div>
        <small>关掉窗口后 OC 会留在后台继续托管。</small>
        <details className="oc-hosting__fold" open={open === "agents"} onToggle={(event) => { if (!(event.target as HTMLDetailsElement).open && open === "agents") setOpen(null); }}>
          <summary>Agent 与项目</summary>
          <AgentRows state={state} bridge={bridge} working={working} act={act} />
          <ProjectRows state={state} bridge={bridge} projects={projects} working={working} act={act} />
        </details>
        <details className="oc-hosting__fold" open={open === "settings"} onToggle={(event) => { if (!(event.target as HTMLDetailsElement).open && open === "settings") setOpen(null); }}>
          <summary>设置</summary>
          <Settings state={state} bridge={bridge} working={working} act={act} onRemove={() => { void act("remove", () => bridge.remove()); }} />
        </details>
      </>}
  </section>;
}

function MachineCard({ machine, labels, busy, onRemove, onNavigate }: {
  readonly machine: DispatchMachine;
  readonly labels: ReadonlyMap<string, string>;
  readonly busy: boolean;
  readonly onRemove: (machine: DispatchMachine) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const [confirming, setConfirming] = useState(false);
  return <article className="oc-hosting-machine" data-online={machine.online || undefined}>
    <div><strong>{machine.label}</strong><small><i aria-hidden="true" />{machine.online ? "在线" : `离线 · 最后在线 ${instantLabel(machine.last_seen_at)}`}{machine.version ? ` · v${machine.version}` : ""}</small></div>
    <span>{machine.agents.length ? `就绪：${machine.agents.map((agent) => labels.get(agent) ?? agent).join("、")}` : "没有就绪的 Agent"} · {machineLoadLabel(machine)}</span>
    <span>{machine.held.length ? machine.held.map((lease) => {
      const href = taskDetailHref(lease.task_id);
      return <a key={lease.lease_id} href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{taskProjectLabel(lease.project)} · 任务 #{lease.task_id}</a>;
    }) : machine.projects.length ? "空闲" : "还没有选项目文件夹"}</span>
    {confirming
      ? <span><button type="button" data-variant="danger" disabled={busy} onClick={() => onRemove(machine)}>确认移除</button><button type="button" data-variant="quiet" onClick={() => setConfirming(false)}>取消</button></span>
      : <button type="button" data-variant="quiet" onClick={() => setConfirming(true)}>移除</button>}
  </article>;
}

function AddMachine({ known, onClose }: { readonly known: ReadonlySet<string>; readonly onClose: () => void }) {
  const setup = useQuery(agentQueries.hostingSetup());
  const registration = useMutation({ mutationFn: agentApi.createHostingRegistration });
  const dispatch = useQuery({ ...agentQueries.dispatch(), refetchInterval: () => fallbackPoll(registration.data ? 3_000 : 15_000) });
  const [copied, setCopied] = useState(false);
  const command = registration.data ? hostingInstallCommand(setup.data, registration.data.token) : null;
  const joined = (dispatch.data?.machines ?? []).filter((machine) => machine.online && !known.has(machine.machine));
  return <section className="oc-hosting-add" aria-labelledby="hosting-add-title">
    <header><h3 id="hosting-add-title">添加没有桌面的电脑</h3><button type="button" data-variant="quiet" onClick={onClose}>关闭</button></header>
    <p>有桌面的电脑不需要这一步：在那台电脑上打开 OC 应用，到这一页开启托管。下面的命令只给没有桌面的服务器用。</p>
    <ol className="oc-hosting-steps">
      <li>在那台服务器上装好并登录要用的 Agent。{setup.data?.requirements.length ? `要求：${setup.data.requirements.join("；")}。` : ""}</li>
      <li>生成安装命令（含一次性安装码，1 小时内有效，只能用一次）：
        {setup.isPending ? <p>正在读取安装信息…</p> : !setup.data?.install_command
          ? <p role="alert">这个 OC 还没有提供没有桌面的电脑用的托管安装包。</p>
          : command
            ? <div className="oc-hosting-command"><code>{command}</code><button type="button" onClick={() => copy(command, () => setCopied(true))}>{copied ? "已复制" : "复制"}</button></div>
            : <button type="button" data-variant="primary" disabled={registration.isPending} onClick={() => registration.mutate()}>{registration.isPending ? "正在生成…" : "生成安装命令"}</button>}
        {registration.isError ? <p role="alert">{registration.error instanceof Error ? registration.error.message : "生成失败"}</p> : null}
      </li>
      <li>在那台服务器的终端里粘贴运行。装好后它会连上这个 OC，再用 <code>{setup.data?.project_command ?? "oc-hosting project add <project> <folder>"}</code> 选项目文件夹。</li>
    </ol>
    {command ? joined.length
      ? <p className="oc-hosting-ready" role="status">已上线：{joined.map((machine) => machine.label).join("、")}。新建任务时选「交给托管的电脑」即可。</p>
      : <p aria-live="polite">等待它上线…</p> : null}
  </section>;
}

/** The computers that host Agents: this one first, then every other one. */
export function MachinesSection({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const hosting = getPlatformBridge().hosting;
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.hostingSetup());
  const [adding, setAdding] = useState(false);
  const remove = useMutation({
    mutationFn: (machine: DispatchMachine) => agentApi.removeHostingMachine(machine.machine),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: queryKeys.agent.all }); },
  });
  const machines = dispatch.data?.machines ?? [];
  const labels = new Map((setup.data?.agents ?? []).map((agent) => [agent.id, agent.label] as const));
  const online = machines.filter((machine) => machine.online).length;
  const projects = (dispatch.data?.projects ?? []).flatMap((row) => row.project ? [row.project] : []);
  return <>
    {hosting ? <LocalHosting bridge={hosting} projects={projects} onAddMachine={() => setAdding(true)} />
      : <section className="oc-hosting" aria-labelledby="hosting-local-title" data-tone="muted">
        <header><h2 id="hosting-local-title">这台电脑</h2></header>
        <p>托管需要 OC 桌面应用。在装着 Agent 的电脑上打开它，到这一页开启。</p></section>}
    <section className="oc-dispatch-group" aria-labelledby="hosting-machines-title">
      <header><h2 id="hosting-machines-title">托管的电脑</h2>
        <small>{machines.length ? `${online} 台在线，共 ${machines.length} 台` : "还没有"}</small>
        <button type="button" onClick={() => setAdding(true)}>＋ 添加没有桌面的电脑</button></header>
      {adding ? <AddMachine known={new Set(machines.map((machine) => machine.machine))} onClose={() => setAdding(false)} /> : null}
      {remove.isError ? <p className="oc-dispatch-error" role="alert">{remove.error instanceof Error ? remove.error.message : "移除失败"}</p> : null}
      {dispatch.isPending ? <p>正在读取…</p>
        : machines.length ? <div className="oc-hosting-machines">{machines.map((machine) => <MachineCard key={machine.machine} machine={machine} labels={labels} busy={remove.isPending} onRemove={(item) => remove.mutate(item)} onNavigate={onNavigate} />)}</div>
          : <p>还没有电脑在托管。没有托管时，任务等你让某个 Agent 去领。</p>}
    </section>
  </>;
}
