import { useEffect, useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import type { ProjectCard } from "@oc/contract/cockpit";
import type { TaskMutationRequest } from "@oc/contract/task";
import { agentExecutors, agentQueries, executorLoadLabel, taskProjectLabel } from "@/query";

type CreateMode = "manual" | "hosted";

const HOSTING_HREF = "/cockpit?v=automation&automation_view=running";

/** One user-facing executor choice; machine + Agent remain an implementation detail. */
function HostedChoice({ project, executor, onExecutor, onNavigate }: {
  readonly project: string | null; readonly executor: string;
  readonly onExecutor: (value: string) => void;
  readonly onNavigate: (href: string) => void;
}) {
  const dispatch = useQuery(agentQueries.dispatch());
  const executors = agentExecutors(dispatch.data, project);
  if (dispatch.isPending) return <section className="oc-m5-create-readiness"><span>托管</span><p>正在查看你的电脑…</p></section>;
  return <section className="oc-m5-create-readiness" data-ready={executors.some((row) => row.available) || undefined}><span>自动化 Agent 执行器</span>
    <label>由谁执行<select value={executor} onChange={(event) => onExecutor(event.target.value)}>
      <option value="">任意可用执行器</option>
      {executors.map((row) => <option key={row.executor_ref} value={row.executor_ref} disabled={!row.available}>
        {row.label} · {executorLoadLabel(row)}
      </option>)}
    </select></label>
    {!executors.length ? <p>还没有执行器。Task 可以先排队，执行器上线后自动领取。 <a href={HOSTING_HREF} onClick={(event) => { event.preventDefault(); onNavigate(HOSTING_HREF); }}>去自动化查看 →</a></p>
      : <p>执行器会持续推进到通过验收；容量已满时在这里排队，暂停和叫停从自动化页精确控制。</p>}
  </section>;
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
  const [executor, setExecutor] = useState("");
  const selectedExecutor = agentExecutors(dispatch.data, project || null).find((row) => row.executor_ref === executor);
  useEffect(() => {
    if (executor && dispatch.data && !selectedExecutor) setExecutor("");
  }, [executor, dispatch.data, selectedExecutor]);
  const automatic = mode !== "manual";
  const criteria = acceptance.split("\n").map((item) => item.trim()).filter(Boolean);
  const objective = description.trim() || title.trim();
  return <form className="oc-m5-create-task" onSubmit={(event: FormEvent) => { event.preventDefault(); onCreate({
    action: "create", request_id: requestId, title: title.trim(),
    description: criteria.length || !brief.trim() ? description : `${description}\n\n${brief.trim()}`.trim(),
    dependencies: [], execution_mode: automatic ? "automatic" : "manual",
    ...(automatic ? { use_project_default_agent: true as const } : {}),
    ...(mode === "hosted" ? { unattended: true as const, ...(selectedExecutor ? { machine: selectedExecutor.machine, agent: selectedExecutor.agent } : {}) } : {}),
    ...(criteria.length ? {
      acceptance: criteria, ...(brief.trim() ? { brief: brief.trim() } : {}),
      spec: { objective, desired_outcomes: [objective], success_criteria: criteria, in_scope: [], out_of_scope: [], constraints: [], assumptions: [], source_refs: [] },
    } : {}),
  }, project || null); }}>
    <span>先记下一件事 · {taskProjectLabel(project)}</span><label>标题<input required maxLength={200} value={title} onChange={(event) => setTitle(event.target.value)} autoFocus /></label>
    <label>所属项目<select value={project} onChange={(event) => { setProject(event.target.value); setExecutor(""); }}><option value="">无项目</option>{projects.map((item) => <option key={item.slug} value={item.slug}>{item.title}</option>)}</select></label>
    <label>任务目标<textarea rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="要完成什么，最终交付什么结果" /></label><label>谁来执行<select value={mode} onChange={(event) => setMode(event.target.value as CreateMode)}><option value="hosted">自动化 Agent 执行器</option><option value="manual">我自己安排</option></select></label>
    <label className="oc-m5-create-acceptance">完成标准 <small>{automatic ? "每行一条，Agent 会据此提交验收证据" : "可稍后补充；交给 Agent 开工前必须明确"}</small><textarea required={automatic} rows={4} value={acceptance} onChange={(event) => setAcceptance(event.target.value)} placeholder={"例如：测试全部通过\n例如：关键结论附有来源"} /></label>
    <label>执行补充 <small>可选，写入本 Task 的执行约定</small><textarea rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} placeholder="边界、注意事项或验证方式" /></label>
    {mode === "hosted" ? <HostedChoice project={project || null} executor={executor} onExecutor={setExecutor} onNavigate={onNavigate} /> : null}
    {mode === "manual" ? <section className="oc-m5-create-readiness"><span>我自己安排</span><p>可以先记下，自己推进。交给 Agent 时，先补齐完成标准与执行约定，再领取。</p></section> : null}
    <div><button disabled={busy || !title.trim() || automatic && criteria.length === 0}>{busy ? "正在创建…" : "记下这件事"}</button><button type="button" onClick={onCancel}>取消</button></div></form>;
}
