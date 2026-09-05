import { useEffect, useMemo, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { SpacePage } from "@oc/contract/experience";
import type { AcquisitionResult, AcquisitionSummary, AcquisitionTask, CapabilityCandidate, TeamAssistantRun } from "@oc/contract/team-acquisition";
import { acquisitionApi, acquisitionKeys, queryKeys } from "@/query";
import { currentPatch, errorText } from "./team-shared";
import "./team-acquisition.css";

const terminalStates = new Set(["completed", "failed", "cancelled", "interrupted"]);
const statusLabel: Record<string, string> = {
  discovered: "待读取", staged: "内容已固定", failed: "执行失败", queued: "等待执行",
  running: "正在准备", completed: "本轮完成", interrupted: "执行中断", cancelled: "已停止",
  passed: "通过", findings: "发现风险", unavailable: "当前不可用", "needs-adaptation": "需要适配",
  incomplete: "证据不完整", blocked: "已阻止",
};
const stageOrder = ["inspect", "prepare", "validate", "review", "effective"] as const;
const stageLabel: Record<string, string> = {
  inspect: "检查现状", prepare: "准备方案", validate: "验证效果", review: "审核", effective: "生效确认",
};
const stageIndex = (stage: string) => stage === "discover" || stage === "adapt" ? 1 : Math.max(0, stageOrder.indexOf(stage as typeof stageOrder[number]));
const currentStageLabel = (stage: string) => stageLabel[stageOrder[stageIndex(stage)] ?? "inspect"];
const goalLabel: Record<string, string> = {
  introduce: "引入能力", improve: "优化能力", equip: "调整角色与装备",
  merge: "合并重复能力", retire: "下线能力", diagnose: "排查能力问题",
};
type Act = (label: string, action: () => Promise<AcquisitionResult>) => void;

function EvidenceRail({ stage }: { readonly stage: string }) {
  const current = stageIndex(stage);
  return <ol className="oc-acq-stages" aria-label="能力建设进度">
    {stageOrder.map((item, index) => <li key={item} data-state={index < current ? "done" : index === current ? "current" : "future"} aria-current={index === current ? "step" : undefined}>
      <i aria-hidden="true">{index < current ? "✓" : index + 1}</i><span>{stageLabel[item]}</span>
    </li>)}
  </ol>;
}

function TeamAssistant({ task }: { readonly task: AcquisitionTask }) {
  const client = useQueryClient();
  const [message, setMessage] = useState("");
  const [answer, setAnswer] = useState("");
  const [activeRun, setActiveRun] = useState(task.assistant?.active_run_id ?? "");
  useEffect(() => { if (task.assistant?.active_run_id) setActiveRun(task.assistant.active_run_id); }, [task.assistant?.active_run_id]);
  const status = useQuery({ queryKey: acquisitionKeys.assistantStatus, queryFn: ({ signal }) => acquisitionApi.assistantStatus(signal) });
  const available = status.data?.assistant.status === "configured";
  const session = useQuery({ queryKey: acquisitionKeys.assistantSession(task.task_id), queryFn: ({ signal }) => acquisitionApi.assistantSession(task.task_id, signal), enabled: available });
  const run = useQuery({ queryKey: acquisitionKeys.assistantRun(activeRun), queryFn: ({ signal }) => acquisitionApi.assistantRun(task.task_id, activeRun, signal), enabled: Boolean(activeRun), refetchInterval: (query) => terminalStates.has(query.state.data?.run.status ?? "") ? false : 1500 });
  const mutation = useMutation({
    mutationFn: async (action: () => Promise<unknown>) => action(),
    onSuccess: async (value) => {
      const row = value as { run_id?: string; run?: TeamAssistantRun };
      const ident = row.run_id ?? row.run?.run_id;
      if (ident) setActiveRun(ident);
      await Promise.all([
        client.invalidateQueries({ queryKey: acquisitionKeys.assistantSession(task.task_id) }),
        client.invalidateQueries({ queryKey: acquisitionKeys.task(task.task_id) }),
        client.invalidateQueries({ queryKey: acquisitionKeys.list }),
      ]);
    },
  });
  const current = run.data?.run;
  const terminal = Boolean(current && terminalStates.has(current.status));
  useEffect(() => {
    if (terminal) void Promise.all([
      client.invalidateQueries({ queryKey: acquisitionKeys.assistantSession(task.task_id) }),
      client.invalidateQueries({ queryKey: acquisitionKeys.task(task.task_id) }),
    ]);
  }, [client, task.task_id, terminal]);
  const send = (event: FormEvent) => {
    event.preventDefault();
    const value = message.trim();
    if (!value) return;
    setMessage("");
    mutation.mutate(() => acquisitionApi.assistantTurn(task.task_id, value));
  };
  return <aside className="oc-acq-assistant" aria-label="团队助手">
    <header><div><span>TEAM HERMES</span><h3>团队助手</h3></div><b data-state={available ? "ready" : "offline"}>{available ? "可协作" : "未连接"}</b></header>
    <p className="oc-acq-assistant-detail">{status.data?.assistant.detail ?? "正在读取协作环境…"}</p>
    <div className="oc-acq-messages" aria-live="polite">
      {session.data?.session?.messages.slice(-12).map((row, index) => <article key={row.id ?? index} data-role={row.role}><b>{row.role === "assistant" ? "助手" : "你"}</b><p>{typeof row.content === "string" ? row.content : JSON.stringify(row.content)}</p></article>)}
      {!session.data?.session?.messages.length ? <p className="oc-acq-assistant-empty">助手会检查现有能力、比较可复用方案，并把结果写回左侧。</p> : null}
    </div>
    {current ? <section className="oc-acq-current-run" data-state={current.status}>
      <strong>{statusLabel[current.status] ?? current.status}</strong>
      {current.output ? <p>{current.output}</p> : null}{current.error ? <p role="alert">{current.error}</p> : null}{current.question ? <p>{current.question}</p> : null}
      {current.pending_clarify_id ? <><label>补充必要信息<textarea value={answer} onChange={(event) => setAnswer(event.target.value)} /></label><button disabled={!answer.trim() || mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "clarify", pending_id: current.pending_clarify_id!, response: answer }))}>回复并继续</button></> : null}
      {current.pending_approval_id ? <div className="oc-acq-actions"><button disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "approve", choice: "once" }))}>允许这次工具操作</button><button disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "approve", choice: "deny" }))}>拒绝</button></div> : null}
      {!terminal ? <button className="oc-acq-quiet" disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "stop" }))}>停止本次执行</button> : null}
    </section> : task.assistant?.status === "failed" ? <p role="alert">助手启动失败：{task.assistant.error || "当前暂时不可达，可直接再次发送目标。"}</p> : null}
    <form className="oc-acq-message-box" onSubmit={send}><label>补充要求<textarea rows={3} value={message} onChange={(event) => setMessage(event.target.value)} maxLength={4000} placeholder="例如：只使用已有工具，先给我一个最小方案" /></label><button disabled={!available || mutation.isPending || !message.trim() || Boolean(current && !terminal)}>发送</button></form>
    {status.isError || session.isError || run.isError || mutation.isError ? <p role="alert">{errorText(status.error ?? session.error ?? run.error ?? mutation.error)}</p> : null}
  </aside>;
}

function CandidateCard({ candidate, task, busy, act, recommended }: { readonly candidate: CapabilityCandidate; readonly task: AcquisitionTask; readonly busy: boolean; readonly act: Act; readonly recommended: boolean }) {
  const [name, setName] = useState(candidate.name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 64));
  const [body, setBody] = useState("");
  const [evidence, setEvidence] = useState("");
  const safeUrl = /^https:\/\//.test(candidate.url) ? candidate.url : null;
  return <article className="oc-acq-candidate" data-state={candidate.status}>
    <header><span>{recommended ? "推荐方案" : "备选方案"}</span><b>{statusLabel[candidate.status] ?? candidate.status}</b></header>
    <h4>{candidate.name}</h4><p>{candidate.description}</p>
    <dl><div><dt>类型</dt><dd>{candidate.kind}</dd></div><div><dt>来源</dt><dd>{candidate.source}</dd></div>{candidate.revision ? <div><dt>版本</dt><dd>{candidate.revision}</dd></div> : null}</dl>
    {candidate.error ? <p role="alert">{candidate.error}</p> : null}
    {candidate.digest ? <>
      <p className="oc-acq-digest">已固定内容 · {candidate.digest.slice(0, 12)}</p>
      {candidate.checks?.length ? <div className="oc-acq-checks">{candidate.checks.map((check) => <p key={check.provider}><b>{statusLabel[check.status] ?? check.status}</b> · {check.summary}</p>)}</div> : <button type="button" disabled={busy} onClick={() => act("检查结果已保存", () => acquisitionApi.check(task.task_id, candidate.candidate_id))}>运行适用检查</button>}
      <details className="oc-acq-technical"><summary>来源文件与高级提案</summary>{candidate.files.map((file) => <details key={file.path}><summary>{file.path} · {file.bytes} bytes</summary><pre>{file.preview}</pre></details>)}
        <div className="oc-acq-assess"><p>通常由团队助手准备。需要精确控制时，可手动提交一个有版本的提案。</p><label>能力名称<input value={name} onChange={(event) => setName(event.target.value)} pattern="[a-z][a-z0-9-]{0,63}" maxLength={64} /></label><label>验证依据<textarea rows={3} value={evidence} onChange={(event) => setEvidence(event.target.value)} maxLength={4000} /></label><label>接入方案（YAML）<textarea rows={6} value={body} onChange={(event) => setBody(event.target.value)} maxLength={50000} /></label><button disabled={busy || !/^[a-z][a-z0-9-]{0,63}$/.test(name) || !body.trim() || !evidence.trim()} type="button" onClick={() => act("变更已送入审核", () => acquisitionApi.promote(task.task_id, candidate.candidate_id, name, body, evidence))}>提交这个版本审核</button></div>
      </details>
    </> : <button disabled={busy || candidate.source === "team-curated"} type="button" onClick={() => act("候选版本已固定", () => acquisitionApi.stage(task.task_id, candidate.candidate_id))}>{candidate.source === "team-curated" ? "打开已有收集" : candidate.status === "failed" ? "重新读取来源" : "读取并固定来源"}</button>}
    {safeUrl ? <a href={safeUrl} target="_blank" rel="noreferrer">查看原始来源 ↗</a> : null}
  </article>;
}

function SearchDetails({ task, busy, act, sourceRows }: { readonly task: AcquisitionTask; readonly busy: boolean; readonly act: Act; readonly sourceRows: readonly { readonly id: string; readonly label: string; readonly status: string; readonly search: boolean }[] }) {
  const [query, setQuery] = useState("");
  const [sources, setSources] = useState<string[]>(["team-curated", "github"]);
  const [url, setUrl] = useState("");
  return <details className="oc-acq-search-tools"><summary>继续查找或指定来源</summary><div>
    <form onSubmit={(event) => { event.preventDefault(); act("搜索记录已保存", () => acquisitionApi.search(task.task_id, query, sources, "any")); }}><label>搜索目标<input required value={query} onChange={(event) => setQuery(event.target.value)} maxLength={300} placeholder="描述要查找的能力" /></label><fieldset><legend>来源</legend>{sourceRows.filter((source) => source.search).map((source) => <label key={source.id}><input type="checkbox" checked={sources.includes(source.id)} disabled={source.status === "unavailable"} onChange={(event) => setSources((current) => event.target.checked ? [...new Set([...current, source.id])] : current.filter((id) => id !== source.id))} />{source.label}{source.status === "unavailable" ? " · 未连接" : ""}</label>)}</fieldset><button disabled={busy || !sources.length || !query.trim()}>继续搜索</button></form>
    <form onSubmit={(event) => { event.preventDefault(); act("来源链接已保存", () => acquisitionApi.import(task.task_id, url, "repository")); }}><label>指定 HTTPS 链接<input type="url" required value={url} maxLength={2048} onChange={(event) => setUrl(event.target.value)} placeholder="GitHub 仓库、SKILL.md 或公开资料" /></label><button disabled={busy || !url.trim()}>加入这条来源</button></form>
  </div></details>;
}

function ConstructionRecord({ task, busy, act, sourceRows, onBack }: { readonly task: AcquisitionTask; readonly busy: boolean; readonly act: Act; readonly sourceRows: readonly { readonly id: string; readonly label: string; readonly status: string; readonly search: boolean }[]; readonly onBack: () => void }) {
  const candidate = task.candidates[0];
  const change = task.changes?.at(-1);
  const validations = task.validations?.filter((item) => !change || item.change_digest === change.change_digest) ?? [];
  return <div className="oc-acq-workspace">
    <header className="oc-acq-record-heading"><button className="oc-acq-back" type="button" onClick={onBack}>← 能力建设</button><div><span>{goalLabel[task.goal] ?? "能力建设"}{task.target_role ? ` · ${task.target_role}` : ""}</span><h2>{task.title}</h2><p>{task.brief}</p></div><aside><b>{task.status === "paused" ? "已暂停自动推进" : task.pending_action}</b><small>记录版本 {task.revision}</small><button className="oc-acq-quiet" disabled={busy} type="button" onClick={() => act(task.status === "paused" ? "已从最新结果继续" : "已暂停自动推进", () => acquisitionApi.control(task.task_id, task.status === "paused" ? "resume" : "pause", task.revision, task.controller_generation))}>{task.status === "paused" ? "继续推进" : "暂停推进"}</button></aside></header>
    <EvidenceRail stage={task.stage} />
    <div className="oc-acq-record-columns"><main className="oc-acq-record-main">
      <section className="oc-acq-result-summary"><span>当前结果</span><h3>{change ? `建议准备 ${change.name}` : candidate ? `已找到 ${task.candidate_count} 个可复用方案` : "正在检查现有能力与历史记录"}</h3><p>{change ? change.description : candidate ? "助手会比较来源、适配成本和验证证据。默认只突出当前推荐方案。" : "结果会直接出现在这里；无需先选择 Provider 或填写接入参数。"}</p></section>
      {change ? <section className="oc-acq-change" data-state={change.status}><header><span>建议改动</span><b>{change.status === "submitted" ? "已送审" : "已准备"}</b></header><h3>{change.kind} · {change.name}</h3><p>影响对象：{change.target_role || "团队通用或待确认"}</p><dl><div><dt>改动版本</dt><dd>{change.change_digest.slice(0, 12)}</dd></div><div><dt>材料</dt><dd>{change.proposal.adaptation?.files?.length ?? 0} 个文件</dd></div></dl>{validations.length ? <div className="oc-acq-validations"><h4>目标环境验证</h4>{validations.map((validation) => <article key={validation.validation_id}><b>{statusLabel[validation.outcome ?? validation.status] ?? validation.outcome ?? validation.status}</b><p>{validation.summary}</p><small>{validation.target_hand} · {validation.provider_run_ref}</small></article>)}</div> : <p className="oc-acq-awaiting">等待在目标 Hand 完成代表任务验证。</p>}{change.draft_id ? <p className="oc-acq-review-ready">审核单 {change.draft_id} 已进入统一审核。</p> : null}</section> : null}
      <section className="oc-acq-candidates" aria-label="候选方案">{task.candidates.map((item, index) => <CandidateCard key={item.candidate_id} candidate={item} task={task} busy={busy} act={act} recommended={index === 0} />)}{!task.candidates.length ? <div className="oc-acq-empty"><b>准备工作已经开始</b><p>团队助手正在读取 TeamOps。你可以继续补充要求，离开页面不会停止本次执行。</p></div> : null}</section>
      {task.searches.length ? <details className="oc-acq-history"><summary>搜索记录 · {task.searches.length}</summary>{task.searches.slice().reverse().map((search) => <article key={`${search.at}-${search.query}`}><b>“{search.query}”</b>{search.sources.map((source) => <span key={source.source}>{source.source} · {source.status === "failed" ? source.detail : `${source.count} 个结果`}</span>)}</article>)}</details> : null}
      <SearchDetails task={task} busy={busy} act={act} sourceRows={sourceRows} />
    </main><TeamAssistant task={task} /></div>
  </div>;
}

function ConstructionList({ rows, pending, onOpen }: { readonly rows: readonly AcquisitionSummary[]; readonly pending: boolean; readonly onOpen: (id: string) => void }) {
  const grouped = useMemo(() => ({ waiting: rows.filter((row) => ["waiting_input", "paused"].includes(row.status)), active: rows.filter((row) => !["waiting_input", "paused", "completed", "cancelled"].includes(row.status)), done: rows.filter((row) => ["completed", "cancelled"].includes(row.status)) }), [rows]);
  return <section className="oc-acq-queues" aria-label="能力建设列表">{[["waiting", "需要你处理"], ["active", "进行中"], ["done", "已结束"]].map(([key, label]) => <div key={key}><header><h3>{label}</h3><b>{grouped[key as keyof typeof grouped].length}</b></header>{grouped[key as keyof typeof grouped].map((task) => <button type="button" key={task.task_id} onClick={() => onOpen(task.task_id)}><strong>{task.title}</strong><span>{currentStageLabel(task.stage)} · {task.pending_action}</span></button>)}{!pending && !grouped[key as keyof typeof grouped].length ? <p>当前没有记录</p> : null}</div>)}</section>;
}

export function AcquisitionWorkbench({ page, taskId, onNavigate }: { readonly page: SpacePage; readonly taskId: string; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const sourceQuery = useQuery({ queryKey: acquisitionKeys.sources, queryFn: ({ signal }) => acquisitionApi.sources(signal) });
  const tasks = useQuery({ queryKey: acquisitionKeys.list, queryFn: ({ signal }) => acquisitionApi.list(signal) });
  const selected = useQuery({ queryKey: acquisitionKeys.task(taskId), queryFn: ({ signal }) => acquisitionApi.get(taskId, signal), enabled: Boolean(taskId), refetchInterval: (query) => ["queued", "running"].includes(query.state.data?.task.assistant?.status ?? "") ? 2000 : false });
  const [brief, setBrief] = useState("");
  const [targetRole, setTargetRole] = useState("");
  const [receipt, setReceipt] = useState("");
  const mutation = useMutation({ mutationFn: async (input: { label: string; action: () => Promise<AcquisitionResult> }) => ({ label: input.label, result: await input.action() }), onSuccess: async ({ label, result }) => { setReceipt(label); client.setQueryData(acquisitionKeys.task(result.task.task_id), result); await client.invalidateQueries({ queryKey: acquisitionKeys.list }); if (result.draft_id) await client.invalidateQueries({ queryKey: queryKeys.space.page() }); if (!taskId) onNavigate(currentPatch({ team_task: result.task.task_id })); }, onError: async () => { if (taskId) await client.invalidateQueries({ queryKey: acquisitionKeys.task(taskId) }); } });
  const act: Act = (label, action) => mutation.mutate({ label, action });
  const failure = tasks.error ?? sourceQuery.error ?? (taskId ? selected.error : null);
  const rows = tasks.data?.tasks ?? [];
  const start = (event: FormEvent) => { event.preventDefault(); const requestKey = typeof crypto !== "undefined" && crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`; act("建设目标已保存，助手已开始准备", () => acquisitionApi.start(brief, targetRole, requestKey)); };
  return <section className="oc-acquisition" aria-label="能力建设">
    {failure ? <div className="oc-acq-error" role="alert"><p>{errorText(failure)}</p><button type="button" onClick={() => void client.invalidateQueries({ queryKey: acquisitionKeys.all })}>重新读取</button></div> : null}
    {mutation.isPending ? <p className="oc-acq-progress" role="status" aria-live="polite">正在保存目标并准备下一步…</p> : null}{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}{receipt ? <p className="oc-acq-success" role="status">{receipt}</p> : null}
    {!taskId ? <><header className="oc-acq-heading"><span>TEAMOPS · CAPABILITY CONSTRUCTION</span><h2>告诉团队，你希望它接下来会什么</h2><p>从现有能力和历史经验开始，按需查找开源方案。助手会准备改动与证据，把真正需要你判断的事情留给你。</p></header>
      <form className="oc-acq-create" onSubmit={start}><label>建设目标<textarea required rows={4} value={brief} onChange={(event) => setBrief(event.target.value)} maxLength={4000} autoFocus placeholder="例如：帮 Researcher 补上资料核验能力，优先使用已有工具。也可以直接粘贴一个仓库链接。" /></label><footer><label>影响对象<select value={targetRole} onChange={(event) => setTargetRole(event.target.value)}><option value="">团队通用或由助手判断</option>{page.team.portal?.roster.map((role) => <option key={role.name} value={role.name}>{role.name}</option>)}</select></label><button disabled={mutation.isPending || !brief.trim()}>开始准备 →</button></footer></form>
      <ConstructionList rows={rows} pending={tasks.isPending} onOpen={(id) => onNavigate(currentPatch({ team_task: id }))} />
      <details className="oc-acq-connections"><summary>来源与工具</summary><div>{sourceQuery.data?.sources.map((source) => <span key={source.id}><b>{source.label}</b>{source.status === "ready" ? "可用" : "未连接"}</span>)}{sourceQuery.data?.checkers.map((checker) => <span key={checker.id}><b>{checker.label}</b>{checker.status === "ready" ? "可用" : "未安装"}</span>)}</div></details>
    </> : selected.data ? <ConstructionRecord key={taskId} task={selected.data.task} busy={mutation.isPending} act={act} sourceRows={sourceQuery.data?.sources ?? []} onBack={() => { setReceipt(""); onNavigate(currentPatch({ team_task: null })); }} /> : <p>正在读取能力建设…</p>}
  </section>;
}
