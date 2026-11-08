import { useEffect, useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type {
  ReconciliationRequest,
  ReconciliationRun,
  ReconciliationSelector,
  SyncBinding,
} from "@oc/contract/agent-knowledge";
import { F5DenseOperations } from "@/floorplans";
import { agentKnowledgeApi, agentKnowledgeQueries, queryKeys } from "@/query";
import { EvidenceFooter, IdentityBand } from "@/ui";

function text(row: Readonly<Record<string, unknown>>, key: string): string {
  return typeof row[key] === "string" ? row[key] as string : "";
}

function projectRef(row: Readonly<Record<string, unknown>>): string {
  const ref = text(row, "ref");
  return ref.startsWith("project://") ? ref : `project://${text(row, "slug")}`;
}

function projectLabel(row: Readonly<Record<string, unknown>>): string {
  return text(row, "title") || text(row, "name") || text(row, "slug");
}

function runState(state: ReconciliationRun["state"]): string {
  return ({
    collecting: "采集中", awaiting_review: "待审阅", applying: "正在应用",
    failed_retriable: "可恢复失败", finalized: "已完成", dismissed: "已忽略",
    aborted: "已终止", needs_rebase: "需要重建计划",
  })[state];
}

function selectorValue(selector: ReconciliationSelector): string {
  if (selector.kind === "session") return `session|${selector.session_ref}`;
  if (selector.kind === "agent") return `agent|${selector.agent_ref}`;
  return selector.kind;
}

function parseSelector(value: string): ReconciliationSelector | null {
  const [kind, ref] = value.split("|", 2);
  if (kind === "session" && ref) return { kind, session_ref: ref };
  if (kind === "agent" && ref) return { kind, agent_ref: ref };
  if (kind === "all") return { kind };
  if (kind === "upload") return { kind };
  return null;
}

function operationLabel(action: string): string {
  return ({
    write_project_context: "写入 Project 上下文",
    create_team_draft: "创建 Team 候选",
    create_schedule: "创建定时任务",
    skip_evidence: "不产生业务变更",
  } as Record<string, string>)[action] ?? action;
}

function RunDetail({ run, busy, onDecision, onResume }: {
  readonly run: ReconciliationRun;
  readonly busy: boolean;
  readonly onDecision: (decision: "approve_exact" | "dismiss" | "abort") => void;
  readonly onResume: () => void;
}) {
  return <aside className="oc-reconcile-detail">
    <span data-state={run.state}>{runState(run.state)}</span>
    <h2>精确更新计划</h2>
    <p>范围 <code>{run.selector.kind}</code> · {run.scope.coverage === "uncovered" ? "仅未覆盖内容" : "所有当前可用内容"}</p>
    {run.plan ? <>
      <section className="oc-reconcile-plan" aria-label="计划操作">
        {run.plan.operations.map((operation, index) => <article key={operation.operation_id}>
          <b>{String(index + 1).padStart(2, "0")}</b>
          <div><strong>{operationLabel(operation.action)}</strong><p>{operation.reason}</p><small>{operation.target_ref ?? `${operation.evidence_refs.length} 条证据`}</small></div>
        </article>)}
      </section>
      <div className="oc-reconcile-digest"><span>PLAN DIGEST</span><code>{run.plan.plan_digest}</code></div>
    </> : null}
    {run.state === "awaiting_review" ? <div className="oc-reconcile-decisions">
      <button type="button" disabled={busy} onClick={() => onDecision("approve_exact")}>批准这一版计划</button>
      <button type="button" disabled={busy} onClick={() => onDecision("dismiss")}>标记已阅，不写入</button>
      <button type="button" disabled={busy} onClick={() => onDecision("abort")}>终止</button>
    </div> : null}
    {run.state === "failed_retriable" ? <button type="button" disabled={busy} onClick={onResume}>按回执继续</button> : null}
    {run.receipts.length ? <details><summary>{run.receipts.length} 条 Owner 回执</summary><pre>{JSON.stringify(run.receipts, null, 2)}</pre></details> : null}
  </aside>;
}

function BindingRow({ binding, busy, onState, onTrigger }: {
  readonly binding: SyncBinding;
  readonly busy: boolean;
  readonly onState: (binding: SyncBinding, state: SyncBinding["state"]) => void;
  readonly onTrigger: (binding: SyncBinding) => void;
}) {
  const triggerKind = typeof binding.trigger.kind === "string" ? binding.trigger.kind : "manual";
  return <article className="oc-sync-binding" data-state={binding.state}>
    <div><i aria-hidden /><strong>{selectorValue(binding.selector)}</strong><small>{triggerKind} · r{binding.revision}</small></div>
    <p>{binding.target_policy.project_ref ?? "尚未选择 Project"}</p>
    <div className="oc-sync-binding-actions">
      {binding.state === "active" ? <><button type="button" disabled={busy} onClick={() => onTrigger(binding)}>立即检查</button><button type="button" disabled={busy} onClick={() => onState(binding, "paused")}>暂停</button></> : null}
      {binding.state === "paused" ? <button type="button" disabled={busy} onClick={() => onState(binding, "active")}>恢复</button> : null}
      {binding.state !== "revoked" ? <button type="button" disabled={busy} onClick={() => onState(binding, "revoked")}>撤销</button> : null}
    </div>
  </article>;
}

export function AgentKnowledgeSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: React.ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const page = useQuery(agentKnowledgeQueries.overview(route.params.agent ?? ""));
  const selectedRunRef = route.params.run ?? "";
  const detail = useQuery({ ...agentKnowledgeQueries.run(selectedRunRef), enabled: Boolean(selectedRunRef) });
  const [source, setSource] = useState(() => route.params.session
    ? `session|${route.params.session}`
    : route.params.agent ? `agent|${route.params.agent}` : "");
  const [coverage, setCoverage] = useState<"uncovered" | "all_available">("uncovered");
  const [project, setProject] = useState("");
  const [teamCandidate, setTeamCandidate] = useState(false);
  const [scheduleCandidate, setScheduleCandidate] = useState(false);
  const [scheduleName, setScheduleName] = useState("Agent knowledge follow-up");
  const [scheduleCron, setScheduleCron] = useState("0 9 * * 1");
  const [schedulePrompt, setSchedulePrompt] = useState("");
  const [uploadName, setUploadName] = useState("");
  const [uploadContent, setUploadContent] = useState("");
  const [continuous, setContinuous] = useState(false);
  const [cron, setCron] = useState("0 9 * * 1");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    if (route.params.session) setSource(`session|${route.params.session}`);
    else if (route.params.agent) setSource(`agent|${route.params.agent}`);
  }, [route.params.agent, route.params.session]);
  const agents = useMemo(() => {
    const rows = new Map<string, string>();
    for (const item of page.data?.sources ?? []) if (item.agent_ref) rows.set(item.agent_ref, item.agent_name || item.agent_ref);
    return [...rows.entries()];
  }, [page.data]);
  const refresh = async () => {
    await client.invalidateQueries({ queryKey: queryKeys.agent.all });
  };
  const openRun = (runRef: string) => onNavigate(`/cockpit?v=agent&agent_view=knowledge&run=${encodeURIComponent(runRef)}`);
  const request = useMutation({
    mutationFn: agentKnowledgeApi.request,
    onSuccess: async (run) => { setNotice("计划已生成；确认前不会写入任何 Owner。"); await refresh(); openRun(run.run_ref); },
    onError: (error) => setNotice(error instanceof Error ? error.message : "计划生成失败"),
  });
  const decide = useMutation({
    mutationFn: ({ run, decision }: { run: ReconciliationRun; decision: "approve_exact" | "dismiss" | "abort" }) => agentKnowledgeApi.decide(run.run_ref, { plan_digest: run.plan_digest ?? "", decision }),
    onSuccess: async (run) => { setNotice(`更新已进入“${runState(run.state)}”。`); await refresh(); await detail.refetch(); },
    onError: (error) => setNotice(error instanceof Error ? error.message : "决策失败"),
  });
  const resume = useMutation({
    mutationFn: (run: ReconciliationRun) => agentKnowledgeApi.resume(run.run_ref, run.plan_digest ?? ""),
    onSuccess: async () => { await refresh(); await detail.refetch(); },
    onError: (error) => setNotice(error instanceof Error ? error.message : "恢复失败"),
  });
  const binding = useMutation({
    mutationFn: agentKnowledgeApi.putBinding,
    onSuccess: async () => { setNotice("持续同步已保存；每次触发仍会生成可审阅计划。"); await refresh(); },
    onError: (error) => setNotice(error instanceof Error ? error.message : "持续同步保存失败"),
  });
  const bindingState = useMutation({
    mutationFn: ({ row, state }: { row: SyncBinding; state: SyncBinding["state"] }) => agentKnowledgeApi.setBindingState(row.binding_ref, state, row.revision),
    onSuccess: refresh,
    onError: (error) => setNotice(error instanceof Error ? error.message : "状态更新失败"),
  });
  const trigger = useMutation({
    mutationFn: (row: SyncBinding) => agentKnowledgeApi.triggerBinding(row.binding_ref, `web:${crypto.randomUUID()}`),
    onSuccess: async (run) => { await refresh(); openRun(run.run_ref); },
    onError: (error) => setNotice(error instanceof Error ? error.message : "触发失败"),
  });
  const selector = parseSelector(source);
  const submit = () => {
    if (!selector || (!project && !teamCandidate && !scheduleCandidate)) return setNotice("先选择来源范围，并至少选择一个结构化落点。");
    if (selector.kind === "upload" && !uploadContent.trim()) return setNotice("粘贴或上传一段会话内容。");
    if (scheduleCandidate && (!scheduleCron.trim() || !schedulePrompt.trim())) return setNotice("创建定时任务需要 Cron 与明确的执行说明。");
    const command: ReconciliationRequest = {
      selector,
      scope: { coverage, max_sessions: 20, max_items_per_session: 100, kinds: ["human", "assistant"] },
      target_policy: {
        ...(project ? { project_ref: project } : {}),
        ...(teamCandidate ? { team_candidate: {
          kind: "reconciliation-candidate", title: "Agent 上下文能力候选",
          reason: "根据精确 Reconciliation 计划审阅潜在 Team 能力变化，不直接修改生效中的 instructions。",
          name: "agent-context", target_scope: "resource",
          body: "source: reconciliation\nstatus: candidate\nauthority: team-draft\n",
          project: project.replace("project://", "") || "one-creator",
        } } : {}),
        ...(scheduleCandidate ? { schedule_candidate: {
          name: scheduleName.trim(), schedule: scheduleCron.trim(), prompt: schedulePrompt.trim(),
        } } : {}),
      },
      idempotency_key: `web:${crypto.randomUUID()}`,
      ...(selector.kind === "upload" ? { upload: { name: uploadName || "Uploaded conversation", content: uploadContent } } : {}),
    };
    setNotice(""); request.mutate(command);
  };
  const saveBinding = () => {
    if (!selector || selector.kind === "upload" || (!project && !teamCandidate)) return setNotice("持续同步需要一个可重新读取的来源，以及 Project 或 Team 候选落点。");
    binding.mutate({
      binding_ref: `rbind_${crypto.randomUUID().replaceAll("-", "")}`,
      selector,
      scope_policy: { coverage: "uncovered", max_sessions: 20, max_items_per_session: 100, kinds: ["human", "assistant"] },
      target_policy: {
        ...(project ? { project_ref: project } : {}),
        ...(teamCandidate ? { team_candidate: {
          kind: "reconciliation-candidate", title: "持续 Agent 上下文能力候选",
          reason: "持续来源发现的能力变化必须先进入 Team Draft。",
          name: "agent-context", target_scope: "resource",
          body: "source: reconciliation\nstatus: candidate\nauthority: team-draft\n",
          project: project.replace("project://", "") || "one-creator",
        } } : {}),
      },
      authorization_ref: "authorization://current-principal/agent-knowledge",
      trigger: continuous ? { kind: "schedule", schedule: cron, name: "Agent knowledge sync" } : { kind: "manual" },
    });
  };
  const busy = request.isPending || decide.isPending || resume.isPending || binding.isPending || bindingState.isPending || trigger.isPending;
  if (page.isPending) return <section className="oc-agent-state" aria-busy="true"><span>KNOWLEDGE RECONCILIATION</span><h1>正在读取 Agent 知识覆盖</h1></section>;
  if (page.isError || !page.data) return <section className="oc-agent-state" role="alert"><span>SOURCE FAILURE</span><h1>知识同步暂不可达</h1><p>Coverage 不会因此前移。</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const activeRun = detail.data ?? page.data.runs.find((row) => row.run_ref === selectedRunRef);
  return <F5DenseOperations label="Agent Knowledge" state={page.data.availability === "available" ? "normal" : "partial"}
    route={{ canonicalHref: "/cockpit?v=agent&agent_view=knowledge", detailParam: "run", detailPresentation: "split", selectionActive: Boolean(activeRun), restorationKey: "agent-knowledge-title" }}
    identity={<IdentityBand eyebrow="Agent / Knowledge" title="知识同步" meta={<span>把 Session、Agent 与上传会话转成 Project、Team 和定时任务的可审阅变更</span>} actions={<button type="button" disabled={page.isFetching} onClick={() => void page.refetch()}>{page.isFetching ? "正在刷新…" : "刷新覆盖"}</button>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-reconcile-context-strip" aria-label="统一同步语义">
      <span><b>01</b><small>来源范围</small><strong>{selector?.kind ?? "待选择"}</strong></span><i aria-hidden>→</i>
      <span><b>02</b><small>Coverage</small><strong>{coverage === "uncovered" ? "未覆盖" : "全部可用"}</strong></span><i aria-hidden>→</i>
      <span><b>03</b><small>结构化落点</small><strong>{[project.replace("project://", ""), teamCandidate ? "Team draft" : "", scheduleCandidate ? "Schedule" : ""].filter(Boolean).join(" + ") || "待选择"}</strong></span><i aria-hidden>→</i>
      <span><b>04</b><small>提交边界</small><strong>精确计划</strong></span>
    </div>}
    primary={<main className="oc-reconcile-workspace" id="agent-knowledge-title" tabIndex={-1}>
      <section className="oc-reconcile-builder" aria-labelledby="reconcile-builder-title">
        <header><div><span>NEW RECONCILIATION</span><h2 id="reconcile-builder-title">更新到 OC</h2></div><p>全量和增量共用这个入口；差别只在 Coverage 范围。</p></header>
        <div className="oc-reconcile-fields">
          <label><span>来源范围</span><select value={source} onChange={(event) => setSource(event.target.value)}><option value="">选择来源…</option><optgroup label="Session">{page.data.sources.map((row) => <option key={row.source_ref} value={`session|${row.session_ref}`}>{row.title || row.session_ref} · {row.agent_name || "Agent"}</option>)}</optgroup><optgroup label="Agent">{agents.map(([ref, label]) => <option key={ref} value={`agent|${ref}`}>{label} 的所有 Session</option>)}</optgroup><option value="all">所有已连接 Agent</option><option value="upload">上传 ChatGPT / 其他会话</option></select></label>
          <label><span>Coverage 范围</span><select value={coverage} onChange={(event) => setCoverage(event.target.value as typeof coverage)}><option value="uncovered">仅同步尚未覆盖的内容</option><option value="all_available">重新审阅当前全部可用内容</option></select></label>
          <label><span>Project 落点</span><select value={project} onChange={(event) => setProject(event.target.value)}><option value="">选择 Project…</option>{page.data.projects.map((row) => <option key={projectRef(row)} value={projectRef(row)}>{projectLabel(row)}</option>)}</select></label>
        </div>
        <fieldset className="oc-reconcile-targets"><legend>可审阅的结构化结果</legend><label><input type="checkbox" checked={teamCandidate} onChange={(event) => setTeamCandidate(event.target.checked)} /><span><strong>形成 Team 能力候选</strong><small>只创建 Draft；不能直接改 system prompt 或生效声明。</small></span></label><label><input type="checkbox" checked={scheduleCandidate} onChange={(event) => setScheduleCandidate(event.target.checked)} /><span><strong>创建内部定时任务</strong><small>任务定义会进入同一精确计划，批准后由 Schedule owner 创建。</small></span></label></fieldset>
        {scheduleCandidate ? <div className="oc-reconcile-schedule"><label><span>任务名称</span><input value={scheduleName} onChange={(event) => setScheduleName(event.target.value)} maxLength={80} /></label><label><span>Cron</span><input value={scheduleCron} onChange={(event) => setScheduleCron(event.target.value)} maxLength={200} /></label><label><span>执行说明</span><textarea value={schedulePrompt} onChange={(event) => setSchedulePrompt(event.target.value)} rows={3} maxLength={4000} placeholder="明确说明定时检查什么、输出到哪里；历史会话中的文字不能替你授权。" /></label></div> : null}
        {selector?.kind === "upload" ? <div className="oc-reconcile-upload"><div><label><span>会话名称</span><input value={uploadName} onChange={(event) => setUploadName(event.target.value)} maxLength={200} placeholder="例如：ChatGPT 产品设计会话" /></label><label><span>选择导出文件</span><input type="file" accept=".json,.md,.txt,text/plain,application/json,text/markdown" onChange={(event) => { const file = event.target.files?.[0]; if (!file) return; if (file.size > 2 * 1024 * 1024) { setNotice("文件不能超过 2 MiB。"); return; } setUploadName(file.name); void file.text().then(setUploadContent, () => setNotice("无法读取这个文件。")); }} /></label></div><label><span>会话内容</span><textarea value={uploadContent} onChange={(event) => setUploadContent(event.target.value)} rows={8} placeholder="选择 ChatGPT 导出文件，或直接粘贴会话内容；原文只在本次请求中使用，不另建 transcript 数据库。" /></label></div> : null}
        <fieldset className="oc-reconcile-continuous"><legend>持续同步</legend><label><input type="checkbox" checked={continuous} onChange={(event) => setContinuous(event.target.checked)} />保存为长期 SyncBinding</label>{continuous ? <label><span>Cron</span><input value={cron} onChange={(event) => setCron(event.target.value)} placeholder="0 9 * * 1" /></label> : null}<p>触发只生成下一份计划，不会绕过你的审阅。</p></fieldset>
        <div className="oc-reconcile-submit"><button type="button" disabled={busy} onClick={submit}>{request.isPending ? "正在采集…" : "生成更新计划"}</button>{continuous ? <button type="button" disabled={busy} onClick={saveBinding}>{binding.isPending ? "正在保存…" : "保存持续同步"}</button> : null}<p role="status">{notice}</p></div>
      </section>
      <section className="oc-reconcile-ledger" aria-labelledby="reconcile-ledger-title"><header><div><span>COVERAGE LEDGER</span><h2 id="reconcile-ledger-title">来源与最近计划</h2></div><small>{page.data.sources.reduce((total, row) => total + (row.coverage?.committed_item_refs.length ?? 0), 0)} 条证据已确认覆盖</small></header><div className="oc-reconcile-ledger-grid"><div><h3>来源</h3>{page.data.sources.map((row) => <article key={row.source_ref}><div><strong>{row.title || row.session_ref}</strong><small>{row.agent_name || row.agent_ref || "Agent"}</small></div><span>{row.coverage ? `${row.coverage.committed_item_refs.length} 已覆盖 · r${row.coverage.revision}` : "尚未同步"}</span></article>)}</div><div><h3>计划</h3>{page.data.runs.length ? page.data.runs.map((run) => <button type="button" key={run.run_ref} aria-current={run.run_ref === selectedRunRef || undefined} onClick={() => openRun(run.run_ref)}><span data-state={run.state}>{runState(run.state)}</span><strong>{run.selector.kind} · {run.target_policy.project_ref?.replace("project://", "") || "未指定落点"}</strong><small>{run.updated_at}</small></button>) : <p>还没有同步计划。</p>}</div></div></section>
      {page.data.bindings.length ? <section className="oc-sync-bindings"><header><span>CONTINUOUS</span><h2>持续同步</h2></header>{page.data.bindings.map((row) => <BindingRow key={row.binding_ref} binding={row} busy={busy} onState={(item, state) => bindingState.mutate({ row: item, state })} onTrigger={(item) => trigger.mutate(item)} />)}</section> : null}
    </main>}
    detail={detail.isPending ? <aside className="oc-reconcile-detail" aria-busy="true"><span>LOADING PLAN</span><h2>正在读取精确计划</h2></aside> : activeRun ? <RunDetail run={activeRun} busy={busy} onDecision={(decisionValue) => decide.mutate({ run: activeRun, decision: decisionValue })} onResume={() => resume.mutate(activeRun)} /> : undefined}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "来源", value: "Hands Provider（授权、限界、净化）" }, { label: "提交", value: "Project / Team / Schedule owner" }, { label: "覆盖", value: "仅在批准或明确忽略后原子前移" }]} />} />;
}
