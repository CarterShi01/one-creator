import { useState, type FormEvent } from "react";
import { fallbackPoll } from "@/query/resource-changes";
import { useQuery } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { ProjectTask } from "@oc/contract/task";
import type { Lease, LeaseControlAction, LeaseEvent, TaskLeaseView } from "@oc/contract/work-dispatch";
import { instantLabel, invalidateAfterReceipt, leaseStateLabel, queryKeys, workApi, workQueries } from "@/query";
import { Dialog } from "@/ui/primitives";

const eventLabel: Readonly<Record<LeaseEvent["kind"], string>> = {
  claimed: "领取", progress: "进展", asked: "提问", answered: "回答", control: "指令",
  control_acked: "Agent 已收到指令", rejected: "提交被退回", submitted: "提交",
  released: "交还", expired: "租约过期", revoked: "被停止",
};

const OPEN_STATES = new Set<Lease["state"]>(["active", "waiting_human"]);

function leaseIsOpen(view: TaskLeaseView | undefined): boolean {
  return Boolean(view?.lease && OPEN_STATES.has(view.lease.state));
}

function closeLabel(lease: Lease): string {
  if (!lease.close) return leaseStateLabel[lease.state];
  return `${leaseStateLabel[lease.state]} · ${lease.close.detail || lease.close.reason}${lease.close.exhausted ? "（重试次数已用完）" : ""}`;
}

function QuestionBox({ lease, busy, onAnswer }: { readonly lease: Lease; readonly busy: boolean; readonly onAnswer: (answer: string, questionId: string) => void }) {
  const [answer, setAnswer] = useState("");
  const question = lease.question;
  if (!question) return null;
  const submit = (event: FormEvent) => { event.preventDefault(); if (answer.trim()) onAnswer(answer.trim(), question.id); };
  return <form className="oc-m5-lease-question" onSubmit={submit} aria-label="回答 Agent 的问题">
    <strong>Agent 在等你回答</strong>
    <p>{question.text}</p>
    <small>提问于 {instantLabel(question.asked_at)}</small>
    {question.options.length ? <div className="oc-m5-lease-options">{question.options.map((option) => <button type="button" key={option} disabled={busy} onClick={() => setAnswer(option)}>{option}</button>)}</div> : null}
    <label>你的回答<textarea rows={3} maxLength={4000} value={answer} onChange={(event) => setAnswer(event.target.value)} /></label>
    <button type="submit" disabled={busy || !answer.trim()}>发送回答</button>
  </form>;
}

function LeaseControls({ lease, busy, onControl }: { readonly lease: Lease; readonly busy: boolean; readonly onControl: (action: LeaseControlAction, note?: string) => void }) {
  const [steering, setSteering] = useState(false);
  const [note, setNote] = useState("");
  const [confirmStop, setConfirmStop] = useState(false);
  const paused = lease.control.desired === "pause";
  return <div className="oc-m5-lease-controls">
    <div>
      {paused ? <button type="button" disabled={busy} onClick={() => onControl("resume")}>继续</button>
        : <button type="button" disabled={busy} onClick={() => onControl("pause")}>暂停</button>}
      <button type="button" disabled={busy} aria-expanded={steering} onClick={() => setSteering((value) => !value)}>改方向</button>
      <button type="button" disabled={busy} data-tone="danger" onClick={() => setConfirmStop(true)}>停止</button>
    </div>
    {steering ? <form onSubmit={(event) => { event.preventDefault(); if (!note.trim()) return; onControl("steer", note.trim()); setNote(""); setSteering(false); }}>
      <label>新的方向 <small>Agent 下一次调用 OC 时收到，并一直有效到下一次改方向</small><textarea rows={3} maxLength={1000} required value={note} onChange={(event) => setNote(event.target.value)} /></label>
      <div><button type="submit" disabled={busy || !note.trim()}>发送方向</button><button type="button" onClick={() => setSteering(false)}>取消</button></div>
    </form> : null}
    {confirmStop ? <Dialog open title="确认停止" role="alertdialog" onOpenChange={(open) => { if (!open && !busy) setConfirmStop(false); }}>
      <strong>停止这次执行？</strong>
      <p>租约立即结束，Task 会被标记为阻塞；Agent 在下一次调用 OC 时停下。之后可以把 Task 移回待办，让 Agent 重新领取。</p>
      <div><button type="button" data-tone="danger" disabled={busy} onClick={() => { onControl("stop"); setConfirmStop(false); }}>确认停止</button><button type="button" onClick={() => setConfirmStop(false)}>取消</button></div>
    </Dialog> : null}
  </div>;
}

export function LeasePanel({ task }: { readonly task: ProjectTask }) {
  const query = useQuery({
    ...workQueries.lease(task.id),
    enabled: Boolean(task.id),
    refetchInterval: (current) => leaseIsOpen(current.state.data) ? fallbackPoll(10_000) : false,
    refetchIntervalInBackground: false,
  });
  const refresh = () => invalidateAfterReceipt([queryKeys.work.lease(task.id), queryKeys.work.task(task.id),
    queryKeys.work.board(), queryKeys.agent.all, queryKeys.today.overview()]);
  const control = useMutation({
    mutationFn: ({ action, note }: { readonly action: LeaseControlAction; readonly note?: string }) =>
      workApi.controlLease(task.id, action, note ?? "", query.data?.lease?.control.revision),
    onSuccess: refresh,
  });
  const answer = useMutation({
    mutationFn: ({ text, questionId }: { readonly text: string; readonly questionId: string }) =>
      workApi.answerLease(task.id, text, questionId),
    onSuccess: refresh,
  });
  const busy = control.isPending || answer.isPending;
  const view = query.data;
  const lease = view?.lease && OPEN_STATES.has(view.lease.state) ? view.lease : null;
  const earlier = (view?.attempts ?? []).filter((row) => row.lease_id !== lease?.lease_id);
  const failure = control.error ?? answer.error;
  return <section className="oc-m5-lease" aria-label="Agent 执行">
    <header><span>AGENT 执行</span><strong>{lease ? leaseStateLabel[lease.state] : "未被领取"}</strong></header>
    {query.isPending ? <p>正在读取执行记录…</p> : (query.isError && query.data === undefined) ? <p role="alert">{query.error instanceof Error ? query.error.message : "执行记录不可达"}</p> : <>
      {lease ? <>
        <dl className="oc-m5-lease-facts">
          <div><dt>持有者</dt><dd>{lease.holder.machine
            ? `${lease.holder.agent} · 自动驾驶 · ${lease.holder.machine_label ?? lease.holder.machine}`
            : lease.holder.label || lease.holder.agent}</dd></div>
          <div><dt>第几次领取</dt><dd>{lease.attempt_no}</dd></div>
          <div><dt>租约到期</dt><dd>{instantLabel(lease.expires_at)}</dd></div>
        </dl>
        <p className="oc-m5-lease-progress">{lease.last_progress
          ? <>{lease.last_progress.summary}{typeof lease.last_progress.percent === "number" ? `（${lease.last_progress.percent}%）` : ""}<small>{instantLabel(lease.last_progress.at)}</small></>
          : <>还没有进展汇报<small>领取于 {instantLabel(lease.created_at)}</small></>}</p>
        {lease.control.desired === "pause" ? <p className="oc-m5-lease-note">已要求暂停{lease.control.pause_reason ? `：${lease.control.pause_reason}` : ""}</p> : null}
        {lease.control.note ? <p className="oc-m5-lease-note">当前方向：{lease.control.note}</p> : null}
        {lease.control.revision > 0 ? <small>{lease.control_delivered ? "Agent 已收到最新指令。" : lease.holder.machine
          ? "自动驾驶几秒内会把最新指令交给会话。" : "最新指令会在 Agent 下一次调用 OC 时送达。"}</small> : null}
        {lease.holder.machine ? <small>自动驾驶：叫停几秒内生效；一轮结束未提交会自动续下一轮，卡住会自动重开会话，这些都会出现在下面的时间线里。</small> : null}
        {lease.state === "waiting_human"
          ? <QuestionBox key={lease.question?.id ?? "none"} lease={lease} busy={busy} onAnswer={(text, questionId) => answer.mutate({ text, questionId })} />
          : null}
        <LeaseControls lease={lease} busy={busy} onControl={(action, note) => control.mutate({ action, ...(note ? { note } : {}) })} />
      </> : <p className="oc-m5-lease-empty">尚未被任何 Agent 领取。{task.execution.mode === "automatic"
        ? (task.status === "done" || task.status === "archived" ? ""
          : task.execution.unattended ? "Task 就绪后，在线的自动驾驶机器会在几秒内领走并开工。"
          : task.project ? "Task 就绪后，服务这个项目的 Agent 会来领取。" : "Task 就绪后，已接入的 Agent 会来领取。")
        : `在你的 Agent 里说“去做 OC 的 Task #${task.id}”，它就会领取这个 Task。`}</p>}
      {failure ? <p role="alert">{failure instanceof Error ? failure.message : "操作未完成"}</p> : null}
      {view?.timeline.length ? <details className="oc-m5-lease-timeline" open={Boolean(lease)}><summary>进展时间线 · {view.timeline.length} 条</summary>
        <ol>{view.timeline.map((event) => <li key={event.event_id} data-kind={event.kind}><span>{eventLabel[event.kind] ?? event.kind}</span><p>{event.summary}</p><small>{instantLabel(event.created_at)}{event.actor ? ` · ${event.actor}` : ""}</small></li>)}</ol>
      </details> : null}
      {earlier.length ? <details className="oc-m5-lease-attempts"><summary>之前的领取 · {earlier.length} 次</summary>
        <ul>{earlier.map((row) => <li key={row.lease_id}><strong>第 {row.attempt_no} 次 · {row.holder.label || row.holder.agent}</strong><small>{closeLabel(row)} · {instantLabel(row.close?.at ?? row.updated_at)}</small></li>)}</ul>
      </details> : null}
    </>}
  </section>;
}
