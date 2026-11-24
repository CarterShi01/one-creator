import { fallbackPoll } from "@/query/resource-changes";
import { useQuery } from "@tanstack/react-query";
import type { ProjectTask } from "@oc/contract/task";
import type { Lease, LeaseEvent, TaskLeaseView } from "@oc/contract/work-dispatch";
import { hubQueries, instantLabel, leaseStateLabel, workQueries } from "@/query";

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

/** Where the Task came from: a schedule, or the router acting on the person's words. */
function TaskOrigin({ taskRef }: { readonly taskRef: string }) {
  const origin = useQuery({ ...hubQueries.taskOrigin(taskRef), retry: false });
  const schedule = origin.data?.schedule;
  if (schedule) return <p className="oc-m5-lease-origin">来自定时「{schedule.name}」· {schedule.when}</p>;
  const made = origin.data?.decisions.find((decision) => decision.outcome === "open_work");
  if (!made) return null;
  const who = made.actor.kind === "router" ? "中控" : made.actor.kind === "person" ? "你" : made.actor.label || "Agent";
  return <p className="oc-m5-lease-origin">{made.actor.kind === "person" ? "你建的" : `${who}按你的话建的`}{made.quote ? `：「${made.quote}」` : ""}</p>;
}

export function LeasePanel({ task }: { readonly task: ProjectTask }) {
  const query = useQuery({
    ...workQueries.lease(task.id),
    enabled: Boolean(task.id),
    refetchInterval: (current) => leaseIsOpen(current.state.data) ? fallbackPoll(10_000) : false,
    refetchIntervalInBackground: false,
  });
  const view = query.data;
  const lease = view?.lease && OPEN_STATES.has(view.lease.state) ? view.lease : null;
  const earlier = (view?.attempts ?? []).filter((row) => row.lease_id !== lease?.lease_id);
  return <section className="oc-m5-lease" aria-label="Agent 执行">
    <header><span>AGENT 执行</span><strong>{lease ? leaseStateLabel[lease.state] : "未被领取"}</strong></header>
    <TaskOrigin taskRef={task.ref} />
    {query.isPending ? <p>正在读取执行记录…</p> : (query.isError && query.data === undefined) ? <p role="alert">{query.error instanceof Error ? query.error.message : "执行记录不可达"}</p> : <>
      {lease ? <>
        <dl className="oc-m5-lease-facts">
          <div><dt>持有者</dt><dd>{lease.holder.machine
            ? `${lease.holder.agent} · 托管 · ${lease.holder.machine_label ?? lease.holder.machine}`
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
          ? "托管电脑几秒内会把最新指令交给会话。" : "最新指令会在 Agent 下一次调用 OC 时送达。"}</small> : null}
        {lease.holder.machine ? <small>托管：叫停几秒内生效；一轮结束未提交会自动续下一轮，卡住会自动重开会话，这些都会出现在下面的时间线里。</small> : null}
        {lease.state === "waiting_human" && lease.question ? <p className="oc-m5-lease-question" role="status">
          <strong>Agent 在等你回答</strong>{lease.question.text}<small>在右侧「等你决定」里回答 · 提问于 {instantLabel(lease.question.asked_at)}</small></p> : null}
      </> : <p className="oc-m5-lease-empty">尚未被任何 Agent 领取。{task.execution.mode === "automatic"
        ? (task.status === "done" || task.status === "archived" ? ""
          : task.execution.unattended ? "Task 可以开始后，托管的电脑会在几秒内领走并开工。"
          : task.project ? "Task 可以开始后，服务这个项目的 Agent 会来领取。" : "Task 可以开始后，已接入的 Agent 会来领取。")
        : `在你的 Agent 里说“去做 OC 的 Task #${task.id}”，它就会领取这个 Task。`}</p>}
      {view?.timeline.length ? <details className="oc-m5-lease-timeline" open={Boolean(lease)}><summary>进展时间线 · {view.timeline.length} 条</summary>
        <ol>{view.timeline.map((event) => <li key={event.event_id} data-kind={event.kind}><span>{eventLabel[event.kind] ?? event.kind}</span><p>{event.summary}</p><small>{instantLabel(event.created_at)}{event.actor ? ` · ${event.actor}` : ""}</small></li>)}</ol>
      </details> : null}
      {earlier.length ? <details className="oc-m5-lease-attempts"><summary>之前的领取 · {earlier.length} 次</summary>
        <ul>{earlier.map((row) => <li key={row.lease_id}><strong>第 {row.attempt_no} 次 · {row.holder.label || row.holder.agent}</strong><small>{closeLabel(row)} · {instantLabel(row.close?.at ?? row.updated_at)}</small></li>)}</ul>
      </details> : null}
    </>}
  </section>;
}
