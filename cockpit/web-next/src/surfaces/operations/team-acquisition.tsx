import { useEffect, useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { SpacePage } from "@oc/contract/experience";
import type { AcquisitionResult, AcquisitionTask, CapabilityCandidate } from "@oc/contract/team-acquisition";
import { acquisitionApi, acquisitionKeys, queryKeys } from "@/query";
import { currentPatch, errorText } from "./team-shared";
import "./team-acquisition.css";

const statusLabel: Record<string, string> = {
  discovered: "待固定", staged: "内容已固定", failed: "读取失败",
  passed: "通过", findings: "发现风险", unavailable: "当前未安装",
  "needs-adaptation": "需要适配", active: "进行中", review: "等待审核",
};
const stageLabel: Record<string, string> = {
  inspect: "检查现状", discover: "查找方案", adapt: "比较与适配",
  validate: "验证", review: "审核", effective: "生效确认",
};
const goals = [
  ["introduce", "引入能力"], ["improve", "优化能力"], ["equip", "调整角色与装备"],
  ["merge", "合并重复能力"], ["retire", "下线能力"], ["diagnose", "排查能力问题"],
] as const;
const kinds = [["skill", "Skill"], ["plugin", "Plugin"], ["role", "Role 方法"], ["tool", "工具"], ["mcp", "MCP"]] as const;
type Act = (label: string, action: () => Promise<AcquisitionResult>) => void;

function TeamAssistant({ task }: { readonly task: AcquisitionTask }) {
  const client = useQueryClient();
  const [message, setMessage] = useState("");
  const [answer, setAnswer] = useState("");
  const [activeRun, setActiveRun] = useState("");
  const status = useQuery({ queryKey: acquisitionKeys.assistantStatus, queryFn: ({ signal }) => acquisitionApi.assistantStatus(signal) });
  const session = useQuery({ queryKey: acquisitionKeys.assistantSession(task.task_id), queryFn: ({ signal }) => acquisitionApi.assistantSession(task.task_id, signal), enabled: status.data?.assistant.status === "configured" });
  const run = useQuery({ queryKey: acquisitionKeys.assistantRun(activeRun), queryFn: ({ signal }) => acquisitionApi.assistantRun(task.task_id, activeRun, signal), enabled: Boolean(activeRun), refetchInterval: (query) => ["completed", "failed", "cancelled", "interrupted"].includes(query.state.data?.run.status ?? "") ? false : 1500 });
  const mutation = useMutation({ mutationFn: async (action: () => Promise<unknown>) => action(), onSuccess: async (value) => { const row = value as { run_id?: string; run?: { run_id?: string } }; const ident = row.run_id ?? row.run?.run_id; if (ident) setActiveRun(ident); await client.invalidateQueries({ queryKey: acquisitionKeys.assistantSession(task.task_id) }); } });
  const current = run.data?.run;
  const terminal = current && ["completed", "failed", "cancelled", "interrupted"].includes(current.status);
  useEffect(() => { if (terminal) void client.invalidateQueries({ queryKey: acquisitionKeys.assistantSession(task.task_id) }); }, [client, task.task_id, terminal]);
  const available = status.data?.assistant.status === "configured";
  return <aside className="oc-acq-assistant" aria-label="团队助手">
    <header><span>TEAM HERMES</span><h4>团队助手</h4><small>{status.data?.assistant.detail ?? "读取协作环境…"}</small></header>
    <div className="oc-acq-messages">{session.data?.session?.messages.slice(-10).map((row, index) => <div key={row.id ?? index} data-role={row.role}><b>{row.role === "assistant" ? "助手" : "你"}</b><p>{typeof row.content === "string" ? row.content : JSON.stringify(row.content)}</p></div>)}{!session.data?.session?.messages.length ? <p>围绕当前能力建设提出目标、让助手检查现状、比较方案或准备材料。</p> : null}</div>
    {current ? <section className="oc-acq-current-run"><strong>{current.status}</strong>{current.output ? <p>{current.output}</p> : null}{current.error ? <p role="alert">{current.error}</p> : null}{current.question ? <p>{current.question}</p> : null}
      {current.pending_clarify_id ? <><textarea value={answer} onChange={(event) => setAnswer(event.target.value)} placeholder="补充说明" /><button disabled={!answer.trim() || mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "clarify", pending_id: current.pending_clarify_id!, response: answer }))}>回复并继续</button></> : null}
      {current.pending_approval_id ? <div className="oc-acq-actions"><button disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "approve", choice: "once" }))}>仅允许这次</button><button disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "approve", choice: "deny" }))}>拒绝</button></div> : null}
      {!terminal ? <button disabled={mutation.isPending} type="button" onClick={() => mutation.mutate(() => acquisitionApi.assistantControl({ task_id: task.task_id, run_id: current.run_id, action: "stop" }))}>停止当前运行</button> : null}
    </section> : null}
    <form onSubmit={(event) => { event.preventDefault(); const text = message; setMessage(""); mutation.mutate(() => acquisitionApi.assistantTurn(task.task_id, text)); }}><label>给团队助手<input value={message} onChange={(event) => setMessage(event.target.value)} maxLength={4000} placeholder="例如：先检查现有声明和历史采纳记录" /></label><button disabled={!available || mutation.isPending || !message.trim() || Boolean(current && !terminal)}>发送</button></form>
    {status.isError || session.isError || run.isError || mutation.isError ? <p role="alert">{errorText(status.error ?? session.error ?? run.error ?? mutation.error)}</p> : null}
  </aside>;
}

function Candidate({ candidate, task, busy, act }: {
  readonly candidate: CapabilityCandidate; readonly task: AcquisitionTask;
  readonly busy: boolean; readonly act: Act;
}) {
  const [name, setName] = useState("");
  const [body, setBody] = useState("");
  const [evidence, setEvidence] = useState("");
  const safeUrl = /^https:\/\//.test(candidate.url) ? candidate.url : null;
  return <article className="oc-acq-candidate" data-state={candidate.status}>
    <header><span>{candidate.kind} · {candidate.source}</span><strong>{statusLabel[candidate.status] ?? candidate.status}</strong></header>
    <h4>{candidate.name}</h4><p>{candidate.description}</p>
    {safeUrl ? <a href={safeUrl} target="_blank" rel="noreferrer">打开原始来源 ↗</a> : null}
    {candidate.error ? <p role="alert">{candidate.error}</p> : null}
    {candidate.digest ? <>
      <p className="oc-acq-digest" title={candidate.digest}>固定版本 · {candidate.digest.slice(0, 16)} · {candidate.revision}</p>
      <details><summary>来源文件 · {candidate.files.length}</summary>{candidate.files.map((file) => <details key={file.path}><summary>{file.path} · {file.bytes} bytes</summary><pre>{file.preview}</pre></details>)}</details>
      {candidate.checks?.length ? <dl className="oc-acq-checks">{candidate.checks.map((check) => <div key={check.provider}><dt>{check.provider} · {statusLabel[check.status] ?? check.status}</dt><dd>{check.summary}</dd></div>)}</dl> : <p>尚未运行格式与安全检查。</p>}
      <div className="oc-acq-actions"><button type="button" disabled={busy} onClick={() => act("检查结果已保存", () => acquisitionApi.check(task.task_id, candidate.candidate_id))}>运行可用检查</button></div>
      <details><summary>形成接入提案</summary><div className="oc-acq-assess">
        <p>根据改动类型填写必要证据。安全扫描不会代替目标运行时验证或人工判断。</p>
        <label>能力名称<input value={name} onChange={(event) => setName(event.target.value)} pattern="[a-z][a-z0-9-]{0,63}" maxLength={64} placeholder="例如 paper-tracking" /></label>
        <label>送审依据<textarea rows={4} value={evidence} onChange={(event) => setEvidence(event.target.value)} maxLength={4000} placeholder="说明比较结果、适用范围、实际验证与仍存在的限制" /></label>
        <label>接入方案（YAML）<textarea rows={7} value={body} onChange={(event) => setBody(event.target.value)} maxLength={50000} placeholder={"kind: skill\nbind_to: researcher\ncomponents:\n  - SKILL.md\n"} /></label>
        <button disabled={busy || !/^[a-z][a-z0-9-]{0,63}$/.test(name) || !body.trim() || !evidence.trim()} type="button" onClick={() => act("变更已送入审核", () => acquisitionApi.promote(task.task_id, candidate.candidate_id, name, body, evidence))}>送入审核</button>
      </div></details>
    </> : <button disabled={busy || candidate.source === "team-curated"} type="button" onClick={() => act("候选版本已固定", () => acquisitionApi.stage(task.task_id, candidate.candidate_id))}>{candidate.source === "team-curated" ? "选择具体资料或公开仓库" : candidate.status === "failed" ? "重新读取并固定" : "读取并固定版本"}</button>}
  </article>;
}

function ConstructionRecord({ task, busy, act, sourceRows }: {
  readonly task: AcquisitionTask; readonly busy: boolean; readonly act: Act;
  readonly sourceRows: readonly { readonly id: string; readonly label: string; readonly status: string; readonly search: boolean }[];
}) {
  const [query, setQuery] = useState("");
  const [kind, setKind] = useState("skill");
  const [sources, setSources] = useState<string[]>(["team-curated", "github"]);
  const [url, setUrl] = useState("");
  const lastSearch = task.searches.at(-1);
  const submitSearch = (event: FormEvent) => { event.preventDefault(); act("搜索记录已保存", () => acquisitionApi.search(task.task_id, query, sources, kind)); };
  return <div className="oc-acq-workspace">
    <header><span>{goals.find(([id]) => id === task.goal)?.[1] ?? task.goal}{task.target_role ? ` · ${task.target_role}` : ""}</span><h3>{task.title}</h3><p>{task.brief}</p><small>当前：{stageLabel[task.stage] ?? task.stage} · 下一步：{task.pending_action}</small></header>
    <ol className="oc-acq-stages" aria-label="能力建设进度">{["inspect", "discover", "adapt", "validate", "review", "effective"].map((stage) => <li key={stage} aria-current={stage === task.stage ? "step" : undefined}>{stageLabel[stage]}</li>)}</ol>
    <div className="oc-acq-record-columns"><div className="oc-acq-record-main">
    <div className="oc-acq-entry">
      <form onSubmit={submitSearch}><h4>查找可复用方案</h4><label>关键词<input required value={query} onChange={(event) => setQuery(event.target.value)} maxLength={300} placeholder="例如 arxiv paper tracking" /></label>
        <label>能力类型<select value={kind} onChange={(event) => setKind(event.target.value)}><option value="any">全部类型</option>{kinds.map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
        <fieldset><legend>来源</legend>{sourceRows.filter((source) => source.search).map((source) => <label className="oc-acq-checkbox" key={source.id}><input type="checkbox" checked={sources.includes(source.id)} disabled={source.status === "unavailable"} onChange={(event) => setSources((current) => event.target.checked ? [...new Set([...current, source.id])] : current.filter((id) => id !== source.id))} />{source.label}{source.status === "unavailable" ? " · 未配置" : ""}</label>)}</fieldset>
        <button disabled={busy || !sources.length || !query.trim()}>搜索</button>
      </form>
      <form onSubmit={(event) => { event.preventDefault(); act("来源链接已保存", () => acquisitionApi.import(task.task_id, url, kind === "any" ? "repository" : kind)); }}><h4>加入指定来源</h4><p>已有明确的仓库、Skill 文件或公开资料时，从这里加入。</p><label>公开 HTTPS 链接<input type="url" required value={url} maxLength={2048} onChange={(event) => setUrl(event.target.value)} placeholder="GitHub 仓库、SKILL.md 或公开资料" /></label><button disabled={busy || !url.trim()}>加入候选</button></form>
    </div>
    {lastSearch ? <div className="oc-acq-search-receipt" role="status"><strong>搜索记录 · “{lastSearch.query}”</strong>{lastSearch.sources.map((source) => <p key={source.source}>{source.source} · {source.status === "failed" ? `失败：${source.detail}` : `${source.count} 个结果`}</p>)}</div> : null}
    <div className="oc-acq-candidates" aria-label="候选方案">{task.candidates.map((candidate) => <Candidate key={candidate.candidate_id} candidate={candidate} task={task} busy={busy} act={act} />)}{!task.candidates.length ? <p className="oc-acq-empty">先检查现有能力，再从团队已有收集或公开来源查找方案。</p> : null}</div>
    </div><TeamAssistant task={task} /></div>
  </div>;
}

export function AcquisitionWorkbench({ page, taskId, onNavigate }: { readonly page: SpacePage; readonly taskId: string; readonly onNavigate: (href: string) => void }) {
  const client = useQueryClient();
  const sourceQuery = useQuery({ queryKey: acquisitionKeys.sources, queryFn: ({ signal }) => acquisitionApi.sources(signal) });
  const tasks = useQuery({ queryKey: acquisitionKeys.list, queryFn: ({ signal }) => acquisitionApi.list(signal) });
  const selected = useQuery({ queryKey: acquisitionKeys.task(taskId), queryFn: ({ signal }) => acquisitionApi.get(taskId, signal), enabled: Boolean(taskId) });
  const [title, setTitle] = useState(""); const [brief, setBrief] = useState("");
  const [goal, setGoal] = useState("introduce"); const [targetRole, setTargetRole] = useState("");
  const [receipt, setReceipt] = useState("");
  const mutation = useMutation({ mutationFn: async (input: { label: string; action: () => Promise<AcquisitionResult> }) => ({ label: input.label, result: await input.action() }), onSuccess: async ({ label, result }) => { setReceipt(label); client.setQueryData(acquisitionKeys.task(result.task.task_id), result); await client.invalidateQueries({ queryKey: acquisitionKeys.list }); if (result.draft_id) await client.invalidateQueries({ queryKey: queryKeys.space.page() }); if (!taskId) onNavigate(currentPatch({ team_task: result.task.task_id })); }, onError: async () => { if (taskId) await client.invalidateQueries({ queryKey: acquisitionKeys.task(taskId) }); } });
  const act: Act = (label, action) => mutation.mutate({ label, action });
  const failure = tasks.error ?? sourceQuery.error ?? (taskId ? selected.error : null);
  const rows = tasks.data?.tasks ?? [];
  return <section className="oc-acquisition" aria-label="能力建设">
    <header className="oc-acq-heading"><div><h2>能力建设</h2><p>引入、优化或调整 Team 的 Role、Skill 与 Tool；来源、检查、验证和审核保持可追溯。</p></div><button type="button" onClick={() => { setReceipt(""); onNavigate(currentPatch({ team_task: null })); }}>新建建设</button></header>
    {sourceQuery.data ? <div className="oc-acq-provider-strip" aria-label="开源检查工具">{sourceQuery.data.checkers.map((item) => <span key={item.id} data-state={item.status}><b>{item.label}</b> · {item.status === "ready" ? "可用" : "未安装"} · {item.purpose}</span>)}</div> : null}
    {failure ? <div role="alert"><p>{errorText(failure)}</p><button type="button" onClick={() => void client.invalidateQueries({ queryKey: acquisitionKeys.all })}>重新读取</button></div> : null}
    {mutation.isPending ? <p role="status" aria-live="polite">正在执行并保存结果…</p> : null}{mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}{receipt ? <p className="oc-acq-success" role="status">{receipt}</p> : null}
    <div className="oc-acq-layout"><nav className="oc-acq-tasks" aria-label="能力建设列表"><h3>能力建设</h3>{tasks.isPending ? <p>读取中…</p> : null}{rows.map((task) => <button type="button" key={task.task_id} aria-current={task.task_id === taskId ? "page" : undefined} onClick={() => onNavigate(currentPatch({ team_task: task.task_id }))}><strong>{task.title}</strong><span>{stageLabel[task.stage] ?? task.stage} · {task.pending_action}</span></button>)}{!tasks.isPending && !rows.length ? <p>还没有能力建设。</p> : null}</nav>
      {!taskId ? <form className="oc-acq-create" onSubmit={(event) => { event.preventDefault(); act("能力建设已创建", () => acquisitionApi.create(brief, targetRole, goal, title)); }}><h3>新建能力建设</h3><label>建设类型<select value={goal} onChange={(event) => setGoal(event.target.value)}>{goals.map(([id, label]) => <option key={id} value={id}>{label}</option>)}</select></label><label>标题<input required value={title} onChange={(event) => setTitle(event.target.value)} maxLength={120} placeholder="例如：为 Researcher 接入资料核验能力" /></label><label>目标与约束<textarea required rows={5} value={brief} onChange={(event) => setBrief(event.target.value)} maxLength={4000} placeholder="说明需要解决的问题、适用范围和边界" /></label><label>影响角色<select value={targetRole} onChange={(event) => setTargetRole(event.target.value)}><option value="">团队通用或稍后确定</option>{page.team.portal?.roster.map((role) => <option key={role.name} value={role.name}>{role.name}</option>)}</select></label><button disabled={mutation.isPending || !title.trim() || !brief.trim()}>创建能力建设</button></form> : selected.data ? <ConstructionRecord key={taskId} task={selected.data.task} busy={mutation.isPending} act={act} sourceRows={sourceQuery.data?.sources ?? []} /> : <p>读取能力建设中…</p>}
    </div>
  </section>;
}
