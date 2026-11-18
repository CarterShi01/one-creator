import { useMemo, useState, type ChangeEvent, type FormEvent } from "react";
import type { TeamOpsRun, TeamResourceDraft } from "@oc/contract/cockpit";
import type { SpacePage } from "@oc/contract/experience";
import { operationsApi, type TeamGraphReview } from "@/query";
import { AcquisitionDesk } from "./team-acquisition";
import { currentPatch, errorText, OperationShell, useTeamAction } from "./team-shared";
import { TeamVersions } from "./team-versions";
import { Dialog } from "@/ui/primitives";

interface LensProps {
  readonly page: SpacePage;
  readonly onNavigate: (href: string) => void;
}
type PendingAction = {
  label: string;
  explanation: string;
  review?: TeamGraphReview;
  run: () => Promise<Record<string, unknown>>;
};

function ProviderStrip({ page }: { readonly page: SpacePage }) {
  return (
    <div className="oc-m8-provider-strip">
      {page.team.portal?.ops?.providers.map((provider) => (
        <article key={provider.name} data-state={provider.status}>
          <span>{provider.kind} · PROVIDER</span>
          <strong>{provider.name}</strong>
          <small>
            {provider.status} · {provider.capabilities.join(" · ")}
          </small>
          <em>
            {provider.authority_ceiling} · {provider.scheduler_available ? provider.scheduler : "scheduler unavailable"} · {provider.adopt_exposed ? "adopt exposed" : "no direct adopt"}
          </em>
        </article>
      ))}
    </div>
  );
}

export function BuildLens({ page, onNavigate, taskId = "" }: LensProps & { readonly taskId?: string }) {
  const portal = page.team.portal!;
  const ops = portal.ops;
  const skills = portal.resources.filter((resource) => resource.kind === "skill");
  const firstSkill = skills[0]?.name ?? "";
  const { mutation, receipt } = useTeamAction();
  const [skill, setSkill] = useState(firstSkill);
  const [taskset, setTaskset] = useState(ops?.tasksets.find((item) => item.reviewed && item.skill === firstSkill)?.taskset_id ?? "");
  const [backend, setBackend] = useState("mock");
  const [model, setModel] = useState("");
  const [tasks, setTasks] = useState<readonly Record<string, unknown>[]>([]);
  const [fileName, setFileName] = useState("");
  const [reviewed, setReviewed] = useState(false);
  const [parseMessage, setParseMessage] = useState("");
  const reviewedTasksets = ops?.tasksets.filter((item) => item.reviewed && (!skill || item.skill === skill)) ?? [];

  const importTasks = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    setFileName(file?.name ?? "");
    setReviewed(false);
    setTasks([]);
    setParseMessage("");
    if (!file) return;
    try {
      const parsed = JSON.parse(await file.text()) as unknown;
      const rows = Array.isArray(parsed) ? parsed : parsed && typeof parsed === "object" && Array.isArray((parsed as { tasks?: unknown }).tasks) ? (parsed as { tasks: unknown[] }).tasks : null;
      if (!rows || rows.some((row) => !row || typeof row !== "object" || Array.isArray(row))) throw new Error("文件必须是任务对象数组，或包含 tasks 数组的对象");
      setTasks(rows as Record<string, unknown>[]);
      setParseMessage(`已读取 ${rows.length} 条任务；确认内容与敏感信息后才能入库。`);
    } catch (error) {
      setParseMessage(`无法读取任务集：${errorText(error)}`);
    }
  };
  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate({
      label: "taskset recorded",
      run: () =>
        operationsApi.submitTaskset({
          skill,
          tasks,
          reviewed,
          note: `Cockpit import: ${fileName}`,
        }),
    });
  };
  const evolve = (dryRun: boolean) =>
    mutation.mutate({
      label: dryRun ? "evolution rehearsal" : "evolution started",
      refresh: !dryRun,
      run: () =>
        operationsApi.runEvolution({
          skill,
          taskset_id: taskset,
          backend,
          ...(model ? { model } : {}),
          max_tasks: 8,
          edit_budget: 2,
          dry_run: dryRun,
        }),
    });

  return (
    <OperationShell page={page} lens="build" onNavigate={onNavigate}>
      <AcquisitionDesk page={page} taskId={taskId} onNavigate={onNavigate} />
      <details>
        <summary>已有能力优化 · SkillOpt</summary>
        <header>
          <span>EVIDENCE → CANDIDATE</span>
          <h2>能力构建流水线</h2>
          <p>经过人工确认的评测事实进入受限 Provider；生成结果仍只是候选。</p>
        </header>
        {!ops ? (
          <p role="status">当前身份没有 Team Operations 投影；能力目录仍可正常浏览。</p>
        ) : (
          <>
            <ProviderStrip page={page} />
            <div className="oc-m8-op-grid">
              <form onSubmit={submit}>
                <h3>01 · 导入评测证据</h3>
                <label>
                  归属 Skill
                  <select
                    required
                    value={skill}
                    onChange={(event) => {
                      setSkill(event.target.value);
                      setTaskset("");
                    }}
                  >
                    {skills.map((item) => (
                      <option key={item.name} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  任务集 JSON
                  <input type="file" accept="application/json,.json" onChange={(event) => void importTasks(event)} />
                </label>
                {parseMessage ? <p role="status">{parseMessage}</p> : null}
                <label className="oc-m8-reviewed">
                  <input type="checkbox" checked={reviewed} onChange={(event) => setReviewed(event.target.checked)} />
                  <span>我已检查任务内容与敏感信息，允许进入 Team 评测证据库</span>
                </label>
                <button disabled={mutation.isPending || !skill || !tasks.length || !reviewed}>保存任务集{tasks.length ? ` · ${tasks.length}` : ""}</button>
              </form>
              <section>
                <h3>02 · 发起受限优化</h3>
                <label>
                  目标 Skill
                  <select
                    required
                    value={skill}
                    onChange={(event) => {
                      setSkill(event.target.value);
                      setTaskset("");
                    }}
                  >
                    {skills.map((item) => (
                      <option key={item.name} value={item.name}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  已审核 Taskset
                  <select required value={taskset} onChange={(event) => setTaskset(event.target.value)}>
                    <option value="">选择 Taskset</option>
                    {reviewedTasksets.map((item) => (
                      <option value={item.taskset_id} key={item.taskset_id}>
                        {item.taskset_id} · {item.task_count} tasks
                      </option>
                    ))}
                  </select>
                </label>
                <div>
                  <label>
                    Backend
                    <select value={backend} onChange={(event) => setBackend(event.target.value)}>
                      <option value="mock">mock · 链路预演</option>
                      <option value="codex">codex · 真实评测</option>
                    </select>
                  </label>
                  <label>
                    Model
                    <input value={model} onChange={(event) => setModel(event.target.value)} placeholder="Provider 默认" />
                  </label>
                </div>
                <p>最多 8 个任务，编辑预算 2；Authority ceiling 不由浏览器提升。</p>
                <footer>
                  <button type="button" disabled={mutation.isPending || !skill || !taskset} onClick={() => evolve(true)}>
                    先预演
                  </button>
                  <button type="button" className="is-primary" disabled={mutation.isPending || !skill || !taskset} onClick={() => evolve(false)}>
                    开始优化
                  </button>
                </footer>
              </section>
            </div>
            {receipt ? (
              <p className="oc-m8-receipt" role="status">
                {receipt}
              </p>
            ) : null}
            <section className="oc-m8-taskset-ledger">
              <header>
                <h3>证据账本</h3>
                <span>{ops.tasksets.filter((item) => item.reviewed).length} reviewed</span>
              </header>
              {ops.tasksets.map((item) => (
                <article key={item.taskset_id}>
                  <strong>{item.skill}</strong>
                  <code>{item.taskset_id}</code>
                  <span>
                    {item.task_count} tasks · {item.n_sessions} sessions
                  </span>
                  <small>
                    {item.reviewed ? `reviewed by ${item.reviewed_by ?? "authority"}` : "not reviewed"}
                    {item.note ? ` · ${item.note}` : ""}
                  </small>
                </article>
              ))}
            </section>
          </>
        )}
        {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
      </details>
    </OperationShell>
  );
}

function DraftCard({ draft, busy, onNavigate, onDecide }: { readonly draft: TeamResourceDraft; readonly busy: boolean; readonly onNavigate: (href: string) => void; readonly onDecide: (decision: "approve" | "dismiss") => void }) {
  const concrete = draft.kind !== "team_suggestion";
  return (
    <article className="oc-m8-review-card">
      <header>
        <span>
          {draft.kind} · {draft.source || "draft"}
        </span>
        <code>{draft.draft_id}</code>
      </header>
      <div className="oc-m8-governance-state">
        <strong>待人工批准</strong>
        <small>尚未应用 Team 声明</small>
      </div>
      <h3>{draft.title}</h3>
      <p>{draft.reason}</p>
      {draft.effect ? <small>影响：{draft.effect}</small> : null}
      <div className="oc-m8-review-links">
        {draft.role ? (
          <button type="button" onClick={() => onNavigate(currentPatch({ obj: `role:${draft.role}` }))}>
            {draft.role} →
          </button>
        ) : null}
        {draft.project ? (
          <button type="button" onClick={() => onNavigate(`/cockpit?v=projects&obj=project:${encodeURIComponent(draft.project!)}`)}>
            {draft.project} →
          </button>
        ) : null}
      </div>
      {draft.targets.length ? (
        <details>
          <summary>目标与证据 · {draft.targets.length}</summary>
          {draft.targets.map((target, index) => (
            <code key={index}>{target.object_ref ?? target.path ?? target.layer ?? "unspecified"}</code>
          ))}
        </details>
      ) : null}
      <footer>
        <button type="button" disabled={busy || !concrete} title={concrete ? "审阅并批准精确 Graph 变更与发布" : "治理建议需要先展开成具体 Draft"} onClick={() => onDecide("approve")}>
          批准晋级
        </button>
        <button type="button" disabled={busy} onClick={() => onDecide("dismiss")}>
          驳回
        </button>
      </footer>
    </article>
  );
}

export function ReviewLens({ page, onNavigate }: LensProps) {
  const portal = page.team.portal!;
  const { mutation, receipt } = useTeamAction();
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [reviewing, setReviewing] = useState("");
  const [reviewError, setReviewError] = useState("");
  const candidates = portal.ops?.runs.filter((run) => run.accepted && run.has_proposal && !run.draft_id) ?? [];
  const decide = async (draft: TeamResourceDraft, decision: "approve" | "dismiss") => {
    setReviewError("");
    if (decision === "approve") {
      setReviewing(draft.draft_id);
      try {
        const reviewed = await operationsApi.reviewDraftGraph(draft.draft_id);
        if (!reviewed.ok || !reviewed.review?.review_digest) throw new Error("Authority 没有返回可批准的精确 Graph 审查。");
        setPending({
          label: `批准 · ${draft.title}`,
          explanation: "这一次确认将批准下方精确 Graph 变更及其发布。Authority 会自动提交变更并请求发布；最终状态以批准回执为准。",
          review: reviewed.review,
          run: () => operationsApi.decideDraft(draft.draft_id, "approve", "Cockpit Next exact Graph review", reviewed.review.review_digest),
        });
      } catch (error) {
        setReviewError(errorText(error));
      } finally {
        setReviewing("");
      }
      return;
    }
    setPending({
      label: `驳回 · ${draft.title}`,
      explanation: "Draft 将被驳回并保留审计结果。",
      run: () => operationsApi.decideDraft(draft.draft_id, decision, "Cockpit Next review"),
    });
  };
  const healthTarget = (kind: string, name: string): string | null => {
    if (kind === "orphan" && portal.resources.some((item) => item.name === name)) return `team-resource:${name}`;
    if (kind !== "orphan" && portal.roster.some((item) => item.name === name)) return `role:${name}`;
    return null;
  };

  return (
    <OperationShell page={page} lens="review" onNavigate={onNavigate}>
      <header>
        
        <h2>从候选判断到声明治理</h2>
        <p>来源证据由 Agent 知识同步进入 Team Draft；机器候选、人工 Draft 与结构体检各自保留动作边界。</p>
        <a
          href="/cockpit?v=agent&agent_view=knowledge"
          onClick={(event) => {
            event.preventDefault();
            onNavigate("/cockpit?v=agent&agent_view=knowledge");
          }}
        >
          知识同步
        </a>
      </header>
      {pending ? (
        <Dialog open className="oc-m8-confirm" role="alertdialog" title="确认团队治理动作" onOpenChange={(open) => { if (!open && !mutation.isPending) setPending(null); }}>
          <strong>确认 {pending.label}？</strong>
          <p>{pending.explanation}</p>
          {pending.review ? (
            <dl>
              <dt>精确 Graph 审查</dt>
              <dd><code>{pending.review.review_digest}</code></dd>
              <dt>业务对象</dt>
              <dd><code>{pending.review.subject_digest}</code></dd>
              <dt>发布请求</dt>
              <dd><code>{pending.review.release_digest}</code></dd>
              <dt>变更摘要</dt>
              <dd><code>{JSON.stringify(pending.review.evaluation)}</code></dd>
            </dl>
          ) : null}
          <button type="button" onClick={() => setPending(null)}>
            取消
          </button>
          <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending, { onSuccess: () => setPending(null) })}>
            确认写入
          </button>
          {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
        </Dialog>
      ) : null}
      {reviewError ? <p role="alert">{reviewError}</p> : null}
      <div className="oc-m8-governance-flow">
        <section aria-labelledby="team-candidates-title">
          <header>
            <div>
              <span>01 · PROVIDER CANDIDATES</span>
              <h3 id="team-candidates-title">机器候选</h3>
            </div>
            <strong>{candidates.length}</strong>
          </header>
          <p>通过评测门禁后先停在这里，由人决定是否转成待审 Draft。</p>
          {candidates.length ? (
            candidates.map((run) => (
              <article key={run.run_id} className="oc-m8-review-card">
                <header>
                  <span>
                    {run.provider} · {run.gate_action ?? "accepted"}
                  </span>
                  <code>{run.run_id}</code>
                </header>
                <div className="oc-m8-governance-state">
                  <strong>候选待送审</strong>
                  <small>尚未批准 · 尚未应用</small>
                </div>
                <h3>{run.skill}</h3>
                <p>
                  基线 {formatScore(run.baseline)} → 候选 {formatScore(run.candidate)} · {run.n_tasks ?? 0} 个任务
                </p>
                <button
                  type="button"
                  disabled={mutation.isPending}
                  onClick={() =>
                    setPending({
                      label: `送审 · ${run.skill}`,
                      explanation: "这只会把候选转换成待审 Team Draft；尚未批准，也不会应用 Contexture 声明。",
                      run: () => operationsApi.promoteRun(run.run_id, "Cockpit 人工送审"),
                    })
                  }
                >
                  送入审核
                </button>
              </article>
            ))
          ) : (
            <div className="oc-m8-empty">没有待送审候选。</div>
          )}
        </section>
        <section aria-labelledby="team-drafts-title">
          <header>
            <div>
              <span>02 · TEAM DRAFTS</span>
              <h3 id="team-drafts-title">人工审核</h3>
            </div>
            <strong>{portal.drafts?.length ?? 0}</strong>
          </header>
          <p>Draft 可批准或驳回；批准前生成精确 Graph 审查，一次确认覆盖提交与发布请求。</p>
          {portal.drafts?.length ? portal.drafts.map((draft) => <DraftCard key={draft.draft_id} draft={draft} busy={mutation.isPending || reviewing === draft.draft_id} onNavigate={onNavigate} onDecide={(decision) => decide(draft, decision)} />) : <div className="oc-m8-empty">没有待审核 Draft。</div>}
        </section>
        <section aria-labelledby="team-health-title">
          <header>
            <div>
              <span>03 · STRUCTURAL HEALTH</span>
              <h3 id="team-health-title">结构体检</h3>
            </div>
            <strong>{portal.health.length}</strong>
          </header>
          <p>孤儿能力与过薄职责属于门户结构问题；进入对象后再定位声明。</p>
          {portal.health.length ? (
            portal.health.map((item) => {
              const target = healthTarget(item.kind, item.name);
              return (
                <button key={`${item.kind}:${item.name}`} type="button" className="oc-m8-health-row" data-severity={item.severity} disabled={!target} onClick={() => target && onNavigate(currentPatch({ obj: target }))}>
                  <span>
                    {item.kind} · {item.severity}
                  </span>
                  <strong>{item.name}</strong>
                  <small>{item.detail}</small>
                  {target ? <em>打开对象 →</em> : <em>门户对象不可见</em>}
                </button>
              );
            })
          ) : (
            <div className="oc-m8-empty">体检无异常。</div>
          )}
        </section>
        <section aria-labelledby="team-versions-title">
          <header>
            <div>
              <span>04 · GRAPH VERSIONS</span>
              <h3 id="team-versions-title">版本与回滚</h3>
            </div>
          </header>
          <p>managed Team 的每次提交都有版本；可比较差异，回滚为一次新的受治理提交。</p>
          <TeamVersions />
        </section>
      </div>
      {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
      {receipt ? (
        <p className="oc-m8-receipt" role="status">
          {receipt}
        </p>
      ) : null}
    </OperationShell>
  );
}

function RunRow({ run }: { readonly run: TeamOpsRun }) {
  return (
    <article>
      <i data-accepted={run.accepted || undefined} />
      <strong title={run.skill}>{run.skill}</strong>
      <span>{run.routine_id ? "cron" : "manual"}</span>
      <code>{run.status}</code>
      <em>
        {formatScore(run.baseline)} → {formatScore(run.candidate)}
      </em>
      <small title={run.run_id}>
        {run.provider} · {run.n_tasks ?? 0} tasks
      </small>
    </article>
  );
}

export function RunLens({ page, onNavigate }: LensProps) {
  const portal = page.team.portal!;
  const ops = portal.ops;
  const skills = portal.resources.filter((resource) => resource.kind === "skill");
  const firstSkill = skills[0]?.name ?? "";
  const { mutation, receipt } = useTeamAction();
  const [pending, setPending] = useState<PendingAction | null>(null);
  const [name, setName] = useState("");
  const [skill, setSkill] = useState(firstSkill);
  const [taskset, setTaskset] = useState(ops?.tasksets.find((item) => item.reviewed && item.skill === firstSkill)?.taskset_id ?? "");
  const [time, setTime] = useState("02:00");
  const [backend, setBackend] = useState("mock");
  const provider = ops?.providers.find((item) => item.name === "skillopt-sleep") ?? ops?.providers[0];
  const tasksets = useMemo(() => ops?.tasksets.filter((item) => item.reviewed && (!skill || item.skill === skill)) ?? [], [ops?.tasksets, skill]);
  if (!ops)
    return (
      <OperationShell page={page} lens="run" onNavigate={onNavigate}>
        <p role="status">当前身份没有 Team Operations 投影。</p>
      </OperationShell>
    );
  const schedule = (event: FormEvent) => {
    event.preventDefault();
    const [hour = 0, minute = 0] = time.split(":").map(Number);
    setPending({
      label: `创建日程 · ${name}`,
      explanation: "日程会交给 Provider 自带 cron；OC 记录治理归属和运行回执。",
      run: () =>
        operationsApi.createRoutine({
          name,
          skill,
          taskset_id: taskset,
          hour,
          minute,
          backend,
          max_tasks: 8,
          edit_budget: 2,
        }),
    });
  };

  return (
    <OperationShell page={page} lens="run" onNavigate={onNavigate}>
      <header>
        
        <h2>能力优化任务</h2>
        <p>这里只消费已经人工审核的 Taskset；Session、Agent 与上传来源统一在 Agent → 知识同步采集。</p>
        <a
          href="/cockpit?v=agent&agent_view=knowledge"
          onClick={(event) => {
            event.preventDefault();
            onNavigate("/cockpit?v=agent&agent_view=knowledge");
          }}
        >
          知识同步
        </a>
      </header>
      {pending ? (
        <Dialog open className="oc-m8-confirm" role="alertdialog" title="确认团队任务动作" onOpenChange={(open) => { if (!open && !mutation.isPending) setPending(null); }}>
          <strong>{pending.label}</strong>
          <p>{pending.explanation}</p>
          <button type="button" onClick={() => setPending(null)}>
            取消
          </button>
          <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(pending, { onSuccess: () => setPending(null) })}>
            确认执行
          </button>
          {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
        </Dialog>
      ) : null}
      <details open>
        <summary>固定已审证据优化 · SkillOpt</summary>
        <ProviderStrip page={page} />
        {!provider?.scheduler_available ? (
          <div className="oc-m8-warning" role="status">
            当前部署环境没有可用的系统 cron，不能创建或恢复任务。
          </div>
        ) : null}
        <div className="oc-m8-op-grid">
          <section>
            <h3>学习任务 · {ops.routines.length}</h3>
            {ops.routines.length ? (
              ops.routines.map((routine) => (
                <article key={routine.routine_id}>
                  <span>
                    {routine.status} · 每天 {pad(routine.schedule.hour)}:{pad(routine.schedule.minute)}
                  </span>
                  <h3>{routine.name}</h3>
                  <p>
                    {routine.skill} · 固定已审证据 {routine.taskset_id}
                  </p>
                  <small>
                    {routine.backend}
                    {routine.model ? ` / ${routine.model}` : ""} · {routine.max_tasks} tasks · edit {routine.edit_budget} · {routine.authority_ceiling}
                  </small>
                  <footer>
                    <button
                      type="button"
                      disabled={mutation.isPending}
                      onClick={() =>
                        setPending({
                          label: `立即运行 · ${routine.name}`,
                          explanation: "这会触发一次真实的隔离运行并留下学习记录。",
                          run: () => operationsApi.changeRoutine(routine.routine_id, "run", false),
                        })
                      }
                    >
                      立即运行
                    </button>
                    <button
                      type="button"
                      disabled={mutation.isPending || (!provider?.scheduler_available && routine.status !== "active")}
                      onClick={() =>
                        setPending({
                          label: `${routine.status === "active" ? "暂停" : "恢复"} · ${routine.name}`,
                          explanation: "任务状态将同步到 Provider 日程。",
                          run: () => operationsApi.changeRoutine(routine.routine_id, routine.status === "active" ? "disable" : "restore"),
                        })
                      }
                    >
                      {routine.status === "active" ? "暂停任务" : "恢复任务"}
                    </button>
                  </footer>
                </article>
              ))
            ) : (
              <p className="oc-m8-empty">还没有后台学习任务。</p>
            )}
          </section>
          <form onSubmit={schedule}>
            <h3>创建固定证据每日优化</h3>
            <label>
              任务名称
              <input required maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="例如：夜间优化 coding-style" />
            </label>
            <label>
              每日时间
              <input type="time" required value={time} onChange={(event) => setTime(event.target.value)} />
            </label>
            <label>
              目标 Skill
              <select
                required
                value={skill}
                onChange={(event) => {
                  setSkill(event.target.value);
                  setTaskset("");
                }}
              >
                {skills.map((item) => (
                  <option key={item.name} value={item.name}>
                    {item.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              已审核 Taskset
              <select required value={taskset} onChange={(event) => setTaskset(event.target.value)}>
                <option value="">选择 Taskset</option>
                {tasksets.map((item) => (
                  <option key={item.taskset_id} value={item.taskset_id}>
                    {item.taskset_id} · {item.task_count} tasks
                  </option>
                ))}
              </select>
            </label>
            <label>
              Backend
              <select value={backend} onChange={(event) => setBackend(event.target.value)}>
                <option value="mock">mock · 链路验证</option>
                <option value="codex">codex · 真实评测</option>
              </select>
            </label>
            <button className="is-primary" disabled={mutation.isPending || !provider?.scheduler_available || !name.trim() || !skill || !taskset}>
              创建任务
            </button>
          </form>
        </div>
        <section className="oc-m8-run-ledger">
          <header>
            <h3>运行记录</h3>
            <span>{ops.runs.length} runs</span>
          </header>
          {ops.runs.slice(0, 12).map((run) => (
            <RunRow run={run} key={run.run_id} />
          ))}
        </section>
      </details>
      {mutation.isError ? <p role="alert">{errorText(mutation.error)}</p> : null}
      {receipt ? (
        <p className="oc-m8-receipt" role="status">
          {receipt}
        </p>
      ) : null}
    </OperationShell>
  );
}

function formatScore(value: number | null | undefined): string {
  return typeof value === "number" ? value.toFixed(3) : "—";
}
function pad(value: number): string {
  return String(value).padStart(2, "0");
}
