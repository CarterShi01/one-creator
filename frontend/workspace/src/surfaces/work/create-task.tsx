import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { TaskMutationRequest } from "@oc/contract/task";
import { agentQueries, machineLoadLabel, taskProjectLabel, unattendedMachines } from "@/query";

type CreateMode = "manual" | "automatic" | "autopilot";

const HOSTING_HREF = "/cockpit?v=automation&automation_view=running";

/** 托管 (OC Autopilot, ADR 0155): which machine and Agent run it; a pointer to start hosting when no computer is. */
function AutopilotChoice({ project, machine, agent, onMachine, onAgent, onNavigate }: {
  readonly project: string | null; readonly machine: string; readonly agent: string;
  readonly onMachine: (value: string) => void; readonly onAgent: (value: string) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.autopilotSetup());
  const machines = unattendedMachines(dispatch.data, project);
  const labels = new Map((setup.data?.agents ?? []).map((row) => [row.id, row.label] as const));
  const chosen = machines.find((row) => row.machine === machine);
  const agents = [...new Set((chosen ? [chosen] : machines).flatMap((row) => row.agents))].sort();
  if (dispatch.isPending) return <section className="oc-m5-create-readiness"><span>托管</span><p>正在查看你的电脑…</p></section>;
  if (!machines.length) {
    return <section className="oc-m5-create-readiness"><span>托管 · 还没有正在托管的电脑</span>
      <p>托管任务由开启了托管的电脑领取。在跑 Agent 的电脑上打开 OC 应用，<a href={HOSTING_HREF} onClick={(event) => { event.preventDefault(); onNavigate(HOSTING_HREF); }}>到「自动化 → 执行」开启托管 →</a></p>
      <small>也可以先创建，任务会等有电脑开始托管后被领走。</small></section>;
  }
  return <section className="oc-m5-create-readiness" data-ready="true"><span>托管</span>
    <label>在哪台机器上<select value={machine} onChange={(event) => { onMachine(event.target.value); onAgent(""); }}>
      <option value="">任意在线的机器</option>
      {machines.map((row) => <option key={row.machine} value={row.machine}>{row.label} · {machineLoadLabel(row)}</option>)}
    </select></label>
    <label>用哪个 Agent<select value={agent} onChange={(event) => onAgent(event.target.value)}>
      <option value="">任意就绪的 Agent</option>
      {agents.map((id) => <option key={id} value={id}>{labels.get(id) ?? id}</option>)}
    </select></label>
    <p>机器上的 Agent 会一轮轮推进到提交通过验收；卡住会自动重开，叫停几秒内生效。</p></section>;
}

/** A new whole affair; the Project is optional ("无项目"). */
export function CreateTask({ defaultProject, projects, busy, onCancel, onCreate, onNavigate }: {
  readonly defaultProject: string;
  readonly projects: readonly ProjectCard[];
  readonly busy: boolean;
  readonly onCancel: () => void;
  readonly onCreate: (request: Extract<TaskMutationRequest, { action: "create" }>, project: string | null) => void;
  /** Leaves the form for another page (the dialog closes first). */
  readonly onNavigate: (href: string) => void;
}) {
  const [title, setTitle] = useState(""); const [description, setDescription] = useState(""); const [acceptance, setAcceptance] = useState("");
  const [requestId] = useState(() => crypto.randomUUID());
  const [project, setProject] = useState(defaultProject);
  const [brief, setBrief] = useState(""); const [mode, setMode] = useState<CreateMode>("manual");
  const [machine, setMachine] = useState(""); const [agent, setAgent] = useState("");
  const automatic = mode !== "manual";
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const objective = description.trim() || title.trim();
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({ action: "create", request_id: requestId, title: title.trim(), description, acceptance: criteria, dependencies: [], execution_mode: automatic ? "automatic" : "manual", ...(automatic ? { use_project_default_agent: true as const } : {}), ...(mode === "autopilot" ? { unattended: true as const, ...(machine ? { machine } : {}), ...(agent ? { agent } : {}) } : {}), ...(brief.trim() ? { brief: brief.trim() } : {}), spec: { objective, desired_outcomes: [objective], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] } }, project || null); }}>
    <span>新建完整任务 · {taskProjectLabel(project)}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>所属项目<select value={project} onChange={(event) => setProject(event.target.value)}><option value="">无项目</option>{projects.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>推进方式<select value={mode} onChange={(event) => setMode(event.target.value as CreateMode)}><option value="manual">我来推进</option><option value="automatic">交给 Agent（它来领取）</option><option value="autopilot">托管（在你托管的电脑上持续执行到通过）</option></select></label>
    <label className="oc-m5-create-acceptance">完成标准 <small>每行一条，Agent 会据此提交验收证据</small><textarea required rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：变更已部署到测试环境"} /></label>
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "autopilot" ? <AutopilotChoice project={project || null} machine={machine} agent={agent} onMachine={setMachine} onAgent={setAgent} onNavigate={onNavigate} /> : null}
    {mode === "automatic" ? <section className="oc-m5-create-readiness" data-ready="true"><span>AGENT 领取</span><p>Task 可以开始后，{project ? "服务这个项目的" : "已接入的"} Agent 会在下一次查看时领取并执行；建好后在任务的进展里看到它做到哪了。</p></section> : null}
    <div><button disabled={busy || !title.trim() || criteria.length === 0}>{busy ? "正在创建…" : "创建 Task"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}
