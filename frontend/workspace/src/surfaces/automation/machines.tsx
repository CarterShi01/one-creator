import { useEffect, useState } from "react";
import { fallbackPoll } from "@/query/resource-changes";
import { getPlatformBridge } from "@/platform/runtime";
import { HOSTED_AGENT_STATE_LABEL, HOSTING_ERRORS, type HostingBridge, type HostingState } from "@/platform/hosting";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { DispatchMachine } from "@oc/contract/work-dispatch";
import { agentApi, agentQueries, autopilotInstallCommand, instantLabel, machineLoadLabel, queryKeys, taskDetailHref, taskProjectLabel } from "@/query";

/**
 * 自动化 › 执行 › 托管: the computers that take Tasks and drive Agents without a
 * person. On a computer with the OC application it is one button ("本机托管");
 * the application registers, starts and watches it. A computer without a
 * desktop is added with one command. Nothing here is a separate product.
 */

/** This computer: turn hosting on, see what it is doing, choose its folders. */
function LocalHosting({ bridge, projects }: { readonly bridge: HostingBridge; readonly projects: readonly string[] }) {
  const client = useQueryClient();
  const [state, setState] = useState<HostingState | null>(null);
  const [working, setWorking] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const [project, setProject] = useState("");
  const [confirming, setConfirming] = useState<"remove" | "full-access" | null>(null);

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
    } finally { setWorking(null); setConfirming(null); }
  }

  if (!state) return <section className="oc-dispatch-group oc-hosting" aria-labelledby="hosting-local-title" aria-busy="true">
    <header><h2 id="hosting-local-title">这台电脑</h2></header><p>正在读取托管状态…</p></section>;

  const problem = failure ?? state.error;
  const mapped = Object.entries(state.projects);
  const unmapped = projects.filter((slug) => !(slug in state.projects));
  const active = state.phase === "on" || state.phase === "starting";
  const badge = !state.available ? "不可用" : state.phase === "on" ? "托管中" : state.phase === "starting" ? "正在开启"
    : state.phase === "stopping" ? "正在停止" : state.phase === "error" ? "需要处理" : "未开启";

  return <section className="oc-dispatch-group oc-hosting" aria-labelledby="hosting-local-title" data-phase={state.phase}>
    <header><h2 id="hosting-local-title">这台电脑</h2><small>{state.machineLabel}</small>
      <span id="hosting-phase" data-phase={state.phase}>{badge}</span></header>
    {problem ? <p className="oc-dispatch-error" role="alert">{HOSTING_ERRORS[problem] ?? HOSTING_ERRORS.component_failed}</p> : null}

    {!state.available ? <p>{HOSTING_ERRORS.not_bundled} 需要无人值守时，可以用下面的命令把另一台电脑加进来。</p>
      : !active ? <>
        <p>开启后，OC 会在这台电脑上自己领取「自动驾驶」任务，启动这里已经安装并登录的 Agent，一轮轮推进到验收通过。不需要安装别的东西。{state.enabled ? "" : "第一次开启时，这台电脑会登记到你的 OC。"}</p>
        <div className="oc-hosting__actions">
          <button id="hosting-enable" type="button" disabled={working !== null || state.phase === "stopping"}
            onClick={() => { void act("enable", () => bridge.enable()); }}>{working === "enable" ? "正在开启…" : "在这台电脑上开启托管"}</button>
          {state.enabled ? (confirming === "remove"
            ? <><button type="button" disabled={working !== null} onClick={() => { void act("remove", () => bridge.remove()); }}>确认移除并吊销这台电脑的托管凭据</button>
              <button type="button" onClick={() => setConfirming(null)}>取消</button></>
            : <button id="hosting-remove" type="button" disabled={working !== null} onClick={() => setConfirming("remove")}>从 OC 移除这台电脑</button>) : null}
        </div>
      </> : <>
        <p role="status">{state.phase === "starting" ? "正在开启托管…"
          : state.holds.length ? `正在做 ${state.holds.length} 个任务。` : "托管已开启，正在等待「自动驾驶」任务。"}
          {state.taskLimit ? ` 今天已开始 ${state.tasksToday}/${state.taskLimit} 个。` : ""}关掉窗口后 OC 会留在后台继续托管。</p>
        {state.holds.length ? <ul className="oc-hosting__tasks">{state.holds.map((hold) =>
          <li key={hold.task}>{hold.title || hold.task} · {hold.agent} · 第 {hold.round} 轮{hold.restarts ? ` · 重来 ${hold.restarts} 次` : ""}</li>)}</ul> : null}
        <div className="oc-hosting__actions">
          <button id="hosting-disable" type="button" disabled={working !== null} onClick={() => { void act("disable", () => bridge.disable()); }}>
            {working === "disable" ? "正在停止…" : "停止托管"}</button>
        </div>
      </>}

    {state.available && state.enabled ? <>
      <div className="oc-hosting__block" aria-labelledby="hosting-projects-title">
        <h3 id="hosting-projects-title">项目文件夹</h3>
        <p>托管只为这里列出的项目领取任务，并且只在对应的文件夹里工作。这份名单只存在这台电脑上，OC 改不了它。</p>
        {mapped.length ? <ul className="oc-hosting__projects">{mapped.map(([slug, folder]) => <li key={slug}>
          <strong>{slug}</strong><code>{folder}</code>
          <button type="button" disabled={working !== null} onClick={() => { void act("remove-project", () => bridge.removeProject(slug)); }}>移除</button>
        </li>)}</ul> : <p className="oc-hosting__hint" role="status">还没有项目文件夹，所以现在不会领取任何任务。</p>}
        {unmapped.length ? <div className="oc-hosting__actions">
          <label>项目<select id="hosting-project" value={project} onChange={(event) => setProject(event.target.value)}>
            <option value="">选择一个项目</option>
            {unmapped.map((slug) => <option key={slug} value={slug}>{slug}</option>)}
          </select></label>
          <button id="hosting-add-project" type="button" disabled={working !== null || !project}
            onClick={() => { void act("add-project", () => bridge.addProject(project)).then(() => setProject("")); }}>选择它在这台电脑上的文件夹…</button>
        </div> : projects.length ? null : <p className="oc-hosting__hint">这个 OC 里还没有项目。</p>}
      </div>

      <div className="oc-hosting__block" aria-labelledby="hosting-agents-title">
        <h3 id="hosting-agents-title">这台电脑上的 Agent</h3>
        {state.agents === null ? <p>托管会驱动这台电脑上已经安装并登录的 Agent（Claude Code、Codex 等）。</p>
          : state.engineReady === false ? <p className="oc-dispatch-error" role="alert">托管引擎没能启动，暂时读不到 Agent 的状态。</p>
            : <ul className="oc-hosting__agents">{state.agents.filter((agent) => agent.state !== "binary-missing" && agent.state !== "unavailable").map((agent) =>
              <li key={agent.id} data-state={agent.state}><strong>{agent.label}</strong><span>{HOSTED_AGENT_STATE_LABEL[agent.state]}</span></li>)}
              {state.agents.every((agent) => agent.state === "binary-missing" || agent.state === "unavailable")
                ? <li>没有找到已安装的 Agent。先在这台电脑上安装并登录 Claude Code、Codex 或其他支持的 Agent。</li> : null}</ul>}
        <div className="oc-hosting__actions">
          <button id="hosting-detect" type="button" disabled={working !== null} onClick={() => { void act("detect", () => bridge.detectAgents()); }}>
            {working === "detect" ? "正在检查…" : state.agents === null ? "检查这台电脑上的 Agent" : "重新检查"}</button>
        </div>
      </div>

      <details className="oc-hosting__block">
        <summary>更多设置</summary>
        <label>同时进行的任务数
          <select id="hosting-concurrency" value={state.concurrency} disabled={working !== null}
            onChange={(event) => { void act("configure", () => bridge.configure({ concurrency: Number(event.target.value) })); }}>
            {[1, 2, 3, 4].map((count) => <option key={count} value={count}>{count}</option>)}
          </select></label>
        {state.fullAccess
          ? <p>完全放权已开启：Agent 可以在这台电脑上执行任何命令。
            <button type="button" disabled={working !== null} onClick={() => { void act("configure", () => bridge.configure({ fullAccess: false })); }}>关闭完全放权</button></p>
          : confirming === "full-access"
            ? <p role="alert">完全放权会让 Agent 不经询问执行任何命令，只建议在专用的虚拟机或容器里使用。
              <button type="button" disabled={working !== null} onClick={() => { void act("configure", () => bridge.configure({ fullAccess: true })); }}>我明白，开启</button>
              <button type="button" onClick={() => setConfirming(null)}>取消</button></p>
            : <p>默认情况下，Agent 遇到有风险的命令会停下来交回任务。
              <button id="hosting-full-access" type="button" disabled={working !== null} onClick={() => setConfirming("full-access")}>开启完全放权…</button></p>}
      </details>
    </> : null}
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
  return <article className="oc-dispatch-project" data-paused={!machine.online || undefined}>
    <div><strong>{machine.label}</strong><small>{machine.online ? "在线 · 托管中" : `离线 · 最后在线 ${instantLabel(machine.last_seen_at)}`}{machine.version ? ` · v${machine.version}` : ""}</small></div>
    <span>{machine.agents.length ? machine.agents.map((agent) => labels.get(agent) ?? agent).join("、") : "没有就绪的 Agent"} · {machineLoadLabel(machine)}</span>
    <span>{machine.projects.length ? `服务：${machine.projects.join("、")}` : "还没有设置项目文件夹（在那台电脑的 OC 应用里设置；无界面电脑运行 oc-autopilot project add）"}</span>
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
    <header><h2 id="autopilot-add-title">添加一台没有桌面的电脑</h2><button type="button" onClick={onClose}>关闭</button></header>
    <p>有桌面的电脑不需要这一步：在那台电脑上安装 OC 应用，连接这个 OC，然后在这一页点「在这台电脑上开启托管」。下面的命令只给没有桌面的服务器用。</p>
    <ol className="oc-autopilot-steps">
      <li>在那台服务器上准备好 Agent：安装并登录 Claude Code、Codex 或其他支持的 Agent。当前支持 Linux x86_64 与 arm64，不需要系统 Python。</li>
      <li>生成安装命令（含一次性安装码，1 小时内有效，只能用一次）：
        {setup.isPending ? <p>正在读取安装信息…</p> : !setup.data?.install_command
          ? <p role="alert">这个 OC 还没有提供无界面电脑的托管安装包。</p>
          : command
            ? <div className="oc-autopilot-command"><code>{command}</code><button type="button" onClick={() => void navigator.clipboard?.writeText(command).then(() => setCopied(true)).catch(() => undefined)}>{copied ? "已复制" : "复制"}</button></div>
            : <button type="button" disabled={registration.isPending} onClick={() => registration.mutate()}>{registration.isPending ? "正在生成…" : "生成安装命令"}</button>}
        {registration.isError ? <p role="alert">{registration.error instanceof Error ? registration.error.message : "生成失败"}</p> : null}
      </li>
      <li>在那台服务器的终端里粘贴运行。装好后它会自动连上这个 OC、启动后台服务，并问你为哪些项目、在哪个文件夹干活。</li>
    </ol>
    {command ? joined.length
      ? <p className="oc-autopilot-ready" role="status">已上线：{joined.map((machine) => machine.label).join("、")}。现在新建任务时选「自动驾驶」即可。</p>
      : <p aria-live="polite">等待机器上线…</p> : null}
    {setup.data?.agents.length ? <small>支持的 Agent：{setup.data.agents.map((agent) => agent.label).join("、")}。</small> : null}
  </section>;
}

/** The computers that host Agents: this one first, then every other one. */
export function MachinesSection({ onNavigate }: { readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const hosting = getPlatformBridge().hosting;
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.autopilotSetup());
  const [adding, setAdding] = useState(false);
  const remove = useMutation({
    mutationFn: (machine: DispatchMachine) => agentApi.removeAutopilotMachine(machine.machine),
    onSuccess: async () => { await client.invalidateQueries({ queryKey: queryKeys.agent.all }); },
  });
  const machines = dispatch.data?.machines ?? [];
  const labels = new Map((setup.data?.agents ?? []).map((agent) => [agent.id, agent.label] as const));
  const online = machines.filter((machine) => machine.online).length;
  const projects = (dispatch.data?.projects ?? []).flatMap((row) => row.project ? [row.project] : []);
  return <>
    {hosting ? <LocalHosting bridge={hosting} projects={projects} /> : null}
    <section className="oc-dispatch-group" aria-labelledby="autopilot-machines-title">
      <header><h2 id="autopilot-machines-title">托管中的电脑</h2>
        <small>{machines.length ? `${online} 台在线，共 ${machines.length} 台` : "还没有"}</small>
        <button type="button" onClick={() => setAdding(true)}>＋ 添加没有桌面的电脑</button></header>
      {adding ? <AddMachine known={new Set(machines.map((machine) => machine.machine))} onClose={() => setAdding(false)} /> : null}
      {remove.isError ? <p className="oc-dispatch-error" role="alert">{remove.error instanceof Error ? remove.error.message : "移除失败"}</p> : null}
      {dispatch.isPending ? <p>正在读取…</p>
        : machines.length ? <div className="oc-dispatch-projects">{machines.map((machine) => <MachineCard key={machine.machine} machine={machine} labels={labels} busy={remove.isPending} onRemove={(item) => remove.mutate(item)} onNavigate={onNavigate} />)}</div>
          : <p>{hosting
            ? "只在你想让 Agent 无人值守地干活时才需要托管。在上面开启这台电脑；其他电脑装上 OC 应用后同样只需点一次。"
            : "只在你想让 Agent 无人值守地干活时才需要托管：在跑 Agent 的电脑上安装 OC 应用，连接这个 OC，然后在「自动化 → 执行」里点「在这台电脑上开启托管」。只用 MCP 接入 Agent 不需要它。"}</p>}
    </section>
  </>;
}
