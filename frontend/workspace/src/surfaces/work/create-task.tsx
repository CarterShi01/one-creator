import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { TaskMutationRequest } from "@oc/contract/task";
import { agentQueries, machineLoadLabel, taskProjectLabel, unattendedMachines } from "@/query";

type CreateMode = "manual" | "hosted";

const HOSTING_HREF = "/cockpit?v=automation&automation_view=running";

/** 交给托管的电脑: which computer and Agent run it; a pointer to start hosting when no computer is. */
function HostedChoice({ project, machine, agent, onMachine, onAgent, onNavigate }: {
  readonly project: string | null; readonly machine: string; readonly agent: string;
  readonly onMachine: (value: string) => void; readonly onAgent: (value: string) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const dispatch = useQuery(agentQueries.dispatch());
  const setup = useQuery(agentQueries.hostingSetup());
  const machines = unattendedMachines(dispatch.data, project);
  const labels = new Map((setup.data?.agents ?? []).map((row) => [row.id, row.label] as const));
  const chosen = machines.find((row) => row.machine === machine);
  const agents = [...new Set((chosen ? [chosen] : machines).flatMap((row) => row.agents))].sort();
  if (dispatch.isPending) return <section className="oc-m5-create-readiness"><span>托管</span><p>正在查看你的电脑…</p></section>;
  if (!machines.length) {
    return <section className="oc-m5-create-readiness"><span>托管</span>
      <p>还没有电脑在托管。<a href={HOSTING_HREF} onClick={(event) => { event.preventDefault(); onNavigate(HOSTING_HREF); }}>去开启 →</a></p>
      <small>也可以先建好，有电脑开始托管后它会被领走。</small></section>;
  }
  return <section className="oc-m5-create-readiness" data-ready="true"><span>托管</span>
    <label>在哪台电脑上<select value={machine} onChange={(event) => { onMachine(event.target.value); onAgent(""); }}>
      <option value="">任意托管的电脑</option>
      {machines.map((row) => <option key={row.machine} value={row.machine}>{row.label} · {machineLoadLabel(row)}</option>)}
    </select></label>
    <label>用哪个 Agent<select value={agent} onChange={(event) => onAgent(event.target.value)}>
      <option value="">任意就绪的 Agent</option>
      {agents.map((id) => <option key={id} value={id}>{labels.get(id) ?? id}</option>)}
    </select></label>
    <p>那台电脑上的 Agent 会一轮轮推进到通过验收；卡住会自动重开，叫停几秒内生效。</p></section>;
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
  const dispatch = useQuery(agentQueries.dispatch());
  const hostingOnline = unattendedMachines(dispatch.data, project || null).length > 0;
  const [machine, setMachine] = useState(""); const [agent, setAgent] = useState("");
  const automatic = mode !== "manual";
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const objective = description.trim() || title.trim();
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({ action: "create", request_id: requestId, title: title.trim(), description, acceptance: criteria, dependencies: [], execution_mode: automatic ? "automatic" : "manual", ...(automatic ? { use_project_default_agent: true as const } : {}), ...(mode === "hosted" ? { unattended: true as const, ...(machine ? { machine } : {}), ...(agent ? { agent } : {}) } : {}), ...(brief.trim() ? { brief: brief.trim() } : {}), spec: { objective, desired_outcomes: [objective], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] } }, project || null); }}>
    <span>新建完整任务 · {taskProjectLabel(project)}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>所属项目<select value={project} onChange={(event) => setProject(event.target.value)}><option value="">无项目</option>{projects.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>谁来做<select value={mode} onChange={(event) => setMode(event.target.value as CreateMode)}><option value="hosted">交给托管的电脑</option><option value="manual">我自己安排</option></select>{mode === "hosted" && dispatch.data && !hostingOnline ? <small>还没有电脑在托管。</small> : null}</label>
    <label className="oc-m5-create-acceptance">完成标准 <small>每行一条，Agent 会据此提交验收证据</small><textarea required rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：变更已部署到测试环境"} /></label>
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "hosted" ? <HostedChoice project={project || null} machine={machine} agent={agent} onMachine={setMachine} onAgent={setAgent} onNavigate={onNavigate} /> : null}
    {mode === "manual" ? <section className="oc-m5-create-readiness"><span>我自己安排</span><p>建好后，在你的 Agent 里说“去做 OC 的这个任务”，它就会领取；也可以自己推进。</p></section> : null}
    <div><button disabled={busy || !title.trim() || criteria.length === 0}>{busy ? "正在创建…" : "创建 Task"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}
