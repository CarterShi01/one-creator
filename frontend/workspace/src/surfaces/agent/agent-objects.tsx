import type { AgentSession, AgentSessionOutput } from "@oc/contract/agent-records";
import type { DispatchAgent, DispatchMachine } from "@oc/contract/work-dispatch";
import { sessionOutputDestination, sessionStatusTone, taskDetailHref, whenLabel } from "@/query";
import { ActionIcon } from "@/ui/enterprise";
import { ResourceEmpty } from "../resource";

const OUTPUT_KIND: Readonly<Record<AgentSessionOutput["kind"], string>> = {
  page: "项目资料", team_draft: "团队草案", task: "工作 Task",
};

export function MachineObject({ machine, agents, onNavigate }: {
  readonly machine: DispatchMachine; readonly agents: readonly DispatchAgent[];
  readonly onNavigate: (href: string) => void;
}) {
  const members = agents.filter((agent) => agent.machine === machine.machine);
  const automation = "/cockpit?v=automation&automation_view=running";
  return <article className="oc-object oc-agent-object" aria-labelledby="machine-object-title">
    <header className="oc-object__head">
      <div className="oc-object__title"><ActionIcon name="monitor" size={18} />
        <h1 id="machine-object-title" tabIndex={-1} data-restoration-key="surface-title">{machine.label}</h1>
        <span className="oc-status" data-tone={machine.online ? "ok" : "idle"}>{machine.online ? "在线" : "离线"}</span></div>
      <dl className="oc-object__facts oc-agent-facts">
        <div><dt>机器标识</dt><dd>{machine.machine}</dd></div>
        <div><dt>版本</dt><dd>{machine.version || "—"}</dd></div>
        <div><dt>最近连接</dt><dd>{machine.last_seen_at ? whenLabel(machine.last_seen_at) : "还没有"}</dd></div>
        <div><dt>执行容量</dt><dd>{machine.held.length} / {machine.capacity}</dd></div>
        <div><dt>服务项目</dt><dd>{machine.projects.length ? machine.projects.join("、") : "全部可见项目"}</dd></div>
      </dl>
      <p className="oc-resource-muted">这里说明这台机器能提供什么执行能力；实时 Session、暂停和停止统一在自动化 › 执行。</p>
      <p><a href={automation} onClick={(event) => { event.preventDefault(); onNavigate(automation); }}>去自动化查看运行 →</a></p>
    </header>
    <section className="oc-object__section oc-agent-section"><h2>Agent <small>{members.length} 个</small></h2>
      {members.length ? <ul className="oc-agent-machine-agents">{members.map((agent) => <li key={agent.agent_key}>
        <span><strong>{agent.label || agent.agent}</strong><small>{agent.agent} · {agent.state === "on_call" ? "可自动领取" : "需要提醒"}</small></span>
        <span>{agent.projects.length ? agent.projects.join("、") : "全部项目"}</span></li>)}</ul>
        : <ResourceEmpty title="这台机器还没有可用 Agent" />}
    </section>
    <section className="oc-object__section oc-agent-section"><h2>当前工作 <small>{machine.held.length} 个 Task</small></h2>
      {machine.held.length ? <ul className="oc-agent-machine-work">{machine.held.map((lease) => {
        const href = taskDetailHref(lease.task_id, lease.project);
        return <li key={lease.lease_id}><a href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>Task #{lease.task_id}</a>
          <span>{lease.agent}{lease.last_progress?.summary ? ` · ${lease.last_progress.summary}` : ""}</span></li>;
      })}</ul> : <p className="oc-resource-muted">现在没有 Task 在这台机器上执行。</p>}
    </section>
  </article>;
}

function OutputRow({ output, onNavigate }: { readonly output: AgentSessionOutput; readonly onNavigate: (href: string) => void }) {
  const destination = sessionOutputDestination(output);
  return <li><span className="oc-agent-output__icon"><ActionIcon name={output.kind === "page" ? "file-plus" : output.kind === "task" ? "circle-dot" : "user-plus"} size={15} /></span>
    <span><strong>{output.title || OUTPUT_KIND[output.kind]}</strong><small>{OUTPUT_KIND[output.kind]} · {output.state === "written" ? "已写入" : "批准后写入"}</small>
      {output.ref ? <code>{output.ref}</code> : null}</span>
    {destination && output.state === "written" ? <a href={destination.href} onClick={(event) => { event.preventDefault(); onNavigate(destination.href); }}>{destination.label} →</a> : <span />}</li>;
}

export function SessionObject({ session, agent, onNavigate }: {
  readonly session: AgentSession; readonly agent: DispatchAgent | undefined;
  readonly onNavigate: (href: string) => void;
}) {
  const groups = (["page", "team_draft", "task"] as const).map((kind) => ({ kind, rows: session.outputs.filter((row) => row.kind === kind) })).filter((group) => group.rows.length);
  return <article className="oc-object oc-agent-object" aria-labelledby="session-object-title">
    <header className="oc-object__head">
      <div className="oc-object__title"><ActionIcon name="history" size={18} />
        <h1 id="session-object-title" tabIndex={-1} data-restoration-key="surface-title">{session.title}</h1>
        <span className="oc-status" data-tone={sessionStatusTone[session.status]}>{session.status_label}</span></div>
      <p className="oc-agent-session-summary">{session.summary || "这个 Session 没有留下摘要。"}</p>
      <dl className="oc-object__facts oc-agent-facts">
        <div><dt>所属 Agent</dt><dd>{agent?.label || session.agent?.label || "—"}</dd></div>
        <div><dt>会话时间</dt><dd>{whenLabel(session.session_at || session.created_at)}</dd></div>
        <div><dt>项目</dt><dd>{session.project || "未指定"}</dd></div>
        <div><dt>扫描时间</dt><dd>{session.scanned_at ? whenLabel(session.scanned_at) : "不是扫描产生"}</dd></div>
        <div><dt>最近状态变化</dt><dd>{whenLabel(session.updated_at)}</dd></div>
      </dl>
    </header>
    <section className="oc-object__section oc-agent-section" aria-labelledby="session-outputs-title"><h2 id="session-outputs-title">归档出的内容 <small>从这份原材料提炼到项目、团队和工作</small></h2>
      {groups.length ? <div className="oc-agent-output-groups">{groups.map((group) => <section key={group.kind}>
        <h3>{OUTPUT_KIND[group.kind]}</h3><ul>{group.rows.map((output, index) => <OutputRow key={`${output.kind}:${output.ref ?? index}`} output={output} onNavigate={onNavigate} />)}</ul>
      </section>)}</div> : <ResourceEmpty title={session.status === "discovered" ? "还没有准备归档" : "没有产生其他 OC 资源"} />}
      {session.outputs.some((output) => output.state === "written" && output.ref) ? <p className="oc-resource-muted">链接保存的是归档当时的位置。目标后来移动或删除时，目标页会说明找不到；这里保留原始记录，不做级联改写。</p> : null}
    </section>
  </article>;
}
