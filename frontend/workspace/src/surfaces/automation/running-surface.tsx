import type { ReactNode } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import type { DispatchOverview, DispatchProject, Lease } from "@oc/contract/work-dispatch";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand, Skeleton } from "@/ui";
import { agentApi, agentQueries, queryKeys, taskDetailHref, taskFromRef, taskProjectLabel } from "@/query";
import { agoLabel } from "./hub-labels";
import { MachinesSection } from "./machines";
import { messagesHref } from "./messages-surface";
import "../agent/agent-surface.css";
import "./running-surface.css";

function TaskLink({ taskId, children, onNavigate }: { readonly taskId: string; readonly children: ReactNode; readonly onNavigate: (href: string) => void }) {
  const href = taskDetailHref(taskId);
  return <a href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{children}</a>;
}

function holderLabel(lease: Lease): string {
  const who = lease.holder.label || lease.holder.agent;
  return lease.holder.machine ? `${lease.holder.agent} · ${lease.holder.machine_label ?? lease.holder.machine}` : who;
}

/** One held Task in one line; attempt, expiry and controls live in the Task's own detail. */
function TaskRow({ lease, onNavigate }: { readonly lease: Lease; readonly onNavigate: (href: string) => void }) {
  const waiting = lease.state === "waiting_human";
  const question = lease.question;
  const asks = question?.kind === "permission" && question.tool ? `想${question.tool.kind === "execute" ? "运行" : "做"} ${question.tool.title}` : question?.text;
  return <li className="oc-running-row" data-state={lease.state}>
    <span><TaskLink taskId={lease.task_id} onNavigate={onNavigate}>{taskProjectLabel(lease.project)} · 任务 #{lease.task_id}</TaskLink>
      <small>{holderLabel(lease)}</small></span>
    <span>{waiting ? asks ?? "有问题等你回答"
      : lease.control.desired === "pause" ? "已要求暂停"
        : lease.last_progress ? `${lease.last_progress.summary} · ${agoLabel(lease.last_progress.at)}` : `刚领取 · ${agoLabel(lease.created_at)}`}</span>
    {waiting ? <a className="oc-running-go" href={messagesHref({ f: "you" })} onClick={(event) => { event.preventDefault(); onNavigate(messagesHref({ f: "you" })); }}>去回答 →</a> : <span />}
  </li>;
}

function QueueRow({ row, busy, onPause, onNavigate }: { readonly row: DispatchProject; readonly busy: boolean; readonly onPause: (row: DispatchProject) => void; readonly onNavigate: (href: string) => void }) {
  const oldest = taskFromRef(row.oldest_waiting_task);
  return <li className="oc-running-row" data-paused={row.paused || undefined}>
    <span><strong>{taskProjectLabel(row.project)}</strong><small>{row.paused ? "本项目已暂停派发" : row.accepting ? "等着被领" : "暂不派发（全部已暂停）"}</small></span>
    <span>{row.waiting} 个任务{oldest ? <> · 最早 <TaskLink taskId={oldest.taskId} onNavigate={onNavigate}>任务 #{oldest.taskId}</TaskLink></> : null}</span>
    {row.project !== null
      ? <button type="button" data-variant="quiet" disabled={busy} onClick={() => onPause(row)}>{row.paused ? "恢复本项目" : "暂停本项目"}</button>
      : <span />}
  </li>;
}

export function runningHref(project = ""): string {
  return `/cockpit?${new URLSearchParams({ v: "automation", automation_view: "running", ...(project ? { project } : {}) })}`;
}

/**
 * 自动化 › 执行: who is doing the work. The computers that host Agents, then
 * every Task in one of three groups — 等你, 在做, 排队. It shows Tasks, never
 * an Agent's sessions.
 */
export function RunningSurface({ project, navigation, onNavigate }: {
  /** "" for everything, "none" for Tasks without a Project, or a slug. */
  readonly project: string;
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const all = useQuery({ ...agentQueries.dispatch(), enabled: !project });
  const filtered = useQuery({ ...agentQueries.projectDispatch(project), enabled: Boolean(project) });
  const dispatch = project ? filtered : all;
  const pause = useMutation({
    mutationFn: agentApi.pause,
    onSuccess: async () => { await client.invalidateQueries({ queryKey: queryKeys.agent.all }); },
  });
  if (dispatch.isPending) return <section className="oc-agent-state"><Skeleton label="正在读取执行情况" rows={5} /></section>;
  if (dispatch.isError && dispatch.data === undefined) return <section className="oc-agent-state" role="alert"><h1>执行情况暂时读取不到</h1><p>{dispatch.error instanceof Error ? dispatch.error.message : "读取失败"}</p><button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></section>;
  const page: DispatchOverview = dispatch.data;
  const queued = page.projects.reduce((total, row) => total + row.waiting, 0);
  const byRecency = (left: Lease, right: Lease) => (right.last_progress?.at ?? right.updated_at).localeCompare(left.last_progress?.at ?? left.updated_at);
  const needsYou = page.held.filter((lease) => lease.state === "waiting_human").sort(byRecency);
  const working = page.held.filter((lease) => lease.state !== "waiting_human").sort(byRecency);
  const queueRows = page.projects.filter((row) => row.waiting > 0 || row.paused);
  return <F5DenseOperations label="执行" state="normal" route={{ canonicalHref: runningHref(project), restorationKey: "hub-running-title" }}
    identity={<IdentityBand title="执行" meta={<span>{needsYou.length} 个等你 · {working.length} 个在做 · {queued} 个排队{project ? ` · 只看${taskProjectLabel(project === "none" ? null : project)}` : ""}</span>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>任务由托管的电脑领取，或由你让某个 Agent 去领。</p>
      {project ? <a href={runningHref()} onClick={(event) => { event.preventDefault(); onNavigate(runningHref()); }}>看全部</a> : null}
      <button type="button" disabled={dispatch.isFetching} onClick={() => void dispatch.refetch()}>{dispatch.isFetching ? "正在刷新…" : "刷新"}</button></div>}
    primary={<main className="oc-dispatch" id="hub-running-title" tabIndex={-1}>
      {!project ? <MachinesSection onNavigate={onNavigate} /> : null}
      {page.paused ? <aside className="oc-agent-warning" role="status"><strong>派发已全部暂停</strong><p>不会有新的任务被领走，已经在做的继续做。{page.control.note ? `说明：${page.control.note}` : ""}</p></aside> : null}
      {pause.isError ? <p className="oc-dispatch-error" role="alert">{pause.error instanceof Error ? pause.error.message : "暂停状态未能更新"}</p> : null}
      <section className="oc-dispatch-group" aria-labelledby="running-you-title">
        <header><h2 id="running-you-title">等你 {needsYou.length}</h2></header>
        {needsYou.length ? <ul className="oc-running-list">{needsYou.map((lease) => <TaskRow key={lease.lease_id} lease={lease} onNavigate={onNavigate} />)}</ul>
          : <p>没有任务在等你。</p>}
      </section>
      <section className="oc-dispatch-group" aria-labelledby="running-work-title">
        <header><h2 id="running-work-title">在做 {working.length}</h2></header>
        {working.length ? <ul className="oc-running-list">{working.map((lease) => <TaskRow key={lease.lease_id} lease={lease} onNavigate={onNavigate} />)}</ul>
          : <p>现在没有 Agent 在做任务。</p>}
      </section>
      <section className="oc-dispatch-group" aria-labelledby="running-queue-title">
        <header><h2 id="running-queue-title">排队 {queued}</h2>
          <button type="button" disabled={pause.isPending} onClick={() => pause.mutate({ paused: !page.paused })}>{page.paused ? "恢复全部派发" : "暂停全部派发"}</button></header>
        {queueRows.length ? <ul className="oc-running-list">{queueRows.map((row) => <QueueRow key={row.project ?? "none"} row={row} busy={pause.isPending} onNavigate={onNavigate} onPause={(item) => { if (item.project) pause.mutate({ paused: !item.paused, project: item.project }); }} />)}</ul>
          : <p>没有任务在排队。</p>}
      </section>
    </main>}
    detail={null}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[{ label: "托管的电脑", value: String(page.machines.filter((machine) => machine.online).length) }]} />} />;
}
