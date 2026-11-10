import type { ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { DispatchMachine, DispatchOverview, DispatchProject, Lease } from "@oc/contract/work-dispatch";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand } from "@/ui";
import {
  agentApi, agentQueries, durationLabel, instantLabel, leaseStateLabel, machineLoadLabel, queryKeys, taskDetailHref,
  taskFromRef,
} from "@/query";

function TaskLink({ project, taskId, children, onNavigate }: { readonly project: string; readonly taskId: string; readonly children: ReactNode; readonly onNavigate: (href: string) => void }) {
  const href = taskDetailHref(project, taskId);
  return <a href={href} onClick={(event) => { event.preventDefault(); onNavigate(href); }}>{children}</a>;
}

function HeldLease({ lease, onNavigate }: { readonly lease: Lease; readonly onNavigate: (href: string) => void }) {
  const waiting = lease.state === "waiting_human" && lease.question;
  return <article className="oc-dispatch-lease" data-state={lease.state}>
    <header>
      <TaskLink project={lease.project} taskId={lease.task_id} onNavigate={onNavigate}><strong>{lease.project} · Task #{lease.task_id}</strong></TaskLink>
      <span className="oc-dispatch-chip" data-state={lease.state}>{leaseStateLabel[lease.state]}</span>
      {waiting ? <span className="oc-dispatch-badge">有问题等你回答</span> : null}
      {lease.control.desired === "pause" ? <span className="oc-dispatch-badge" data-tone="muted">已要求暂停</span> : null}
    </header>
    <dl>
      <div><dt>Agent</dt><dd>{lease.holder.machine
        ? `${lease.holder.agent} · 无人值守 · ${lease.holder.machine_label ?? lease.holder.machine}`
        : lease.holder.label || lease.holder.agent}</dd></div>
      <div><dt>第几次领取</dt><dd>{lease.attempt_no}</dd></div>
      <div><dt>租约到期</dt><dd>{instantLabel(lease.expires_at)}</dd></div>
    </dl>
    <p className="oc-dispatch-progress">{lease.last_progress
      ? <>{lease.last_progress.summary}{typeof lease.last_progress.percent === "number" ? `（${lease.last_progress.percent}%）` : ""}<small>{instantLabel(lease.last_progress.at)}</small></>
      : <>还没有进展汇报<small>领取于 {instantLabel(lease.created_at)}</small></>}</p>
  </article>;
}

/** One OC Sprite machine: online, what it drives, how busy, what it is doing. */
function MachineRow({ machine, onNavigate }: { readonly machine: DispatchMachine; readonly onNavigate: (href: string) => void }) {
  return <article className="oc-dispatch-project" data-paused={!machine.online || undefined}>
    <div><strong>{machine.label}</strong><small>{machine.online ? "随叫随到 · 无人值守" : `离线 · 最后在线 ${instantLabel(machine.last_seen_at)}`}</small></div>
    <span>{machine.agents.join("、") || "—"} · {machineLoadLabel(machine)}</span>
    <span>{machine.projects.length ? `服务：${machine.projects.join("、")}` : "还没有配置项目文件夹"}</span>
    <span>{machine.held.length ? machine.held.map((lease) => <TaskLink key={lease.lease_id} project={lease.project} taskId={lease.task_id} onNavigate={onNavigate}>{lease.project} #{lease.task_id}{lease.last_progress ? `：${lease.last_progress.summary}` : ""}</TaskLink>) : "空闲"}</span>
  </article>;
}

function ProjectRow({ row, busy, onPause, onNavigate }: { readonly row: DispatchProject; readonly busy: boolean; readonly onPause: (row: DispatchProject) => void; readonly onNavigate: (href: string) => void }) {
  const oldest = taskFromRef(row.oldest_waiting_task);
  return <article className="oc-dispatch-project" data-paused={row.paused || undefined}>
    <div><strong>{row.project}</strong><small>{row.paused ? "本项目已暂停派发" : row.accepting ? "正在接受领取" : "暂不派发（全局已暂停）"}</small></div>
    <span><b>{row.waiting}</b> 个 Task 等待领取</span>
    <span>{oldest ? <TaskLink project={oldest.project} taskId={oldest.taskId} onNavigate={onNavigate}>最早等待：Task #{oldest.taskId}</TaskLink> : "没有等待中的 Task"}</span>
    <button type="button" disabled={busy} onClick={() => onPause(row)}>{row.paused ? "恢复本项目派发" : "暂停本项目派发"}</button>
  </article>;
}

export function DispatchSurface({ navigation, onNavigate }: {
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const client = useQueryClient();
  const dispatch = useQuery(agentQueries.dispatch());
  const pause = useMutation({
    mutationFn: agentApi.pause,
    onSuccess: async () => { await client.invalidateQueries({ queryKey: queryKeys.agent.all }); },
  });
  if (dispatch.isPending) return <section className="oc-agent-state" aria-busy="true"><span>DISPATCH</span><h1>正在读取任务派发</h1></section>;
  if (dispatch.isError) return <section className="oc-agent-state" role="alert"><span>SOURCE FAILURE</span><h1>任务派发暂不可达</h1><p>{dispatch.error instanceof Error ? dispatch.error.message : "读取失败"}</p><button type="button" onClick={() => void dispatch.refetch()}>重新读取</button></section>;
  const page: DispatchOverview = dispatch.data;
  const waiting = page.projects.reduce((total, row) => total + row.waiting, 0);
  const questions = page.held.filter((lease) => lease.state === "waiting_human").length;
  const held = [...page.held].sort((left, right) => Number(right.state === "waiting_human") - Number(left.state === "waiting_human")
    || (right.last_progress?.at ?? right.updated_at).localeCompare(left.last_progress?.at ?? left.updated_at));
  return <F5DenseOperations label="Agent Dispatch" state="normal" route={{ canonicalHref: "/cockpit?v=agent", restorationKey: "agent-dispatch-title" }}
    identity={<IdentityBand eyebrow="Agent" title="任务派发" meta={<span>{page.held.length} 个 Task 正在进行 · {waiting} 个等待领取 · {questions} 个问题等你回答</span>}
      actions={<button type="button" disabled={pause.isPending} onClick={() => pause.mutate({ paused: !page.paused })}>{page.paused ? "恢复全部派发" : "暂停全部派发"}</button>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-agent-tools"><p>就绪的自动 Task 由服务该项目的 Agent 自己领取；OC 不调度、不启动 Agent。暂停只影响新的领取，已领取的 Task 继续进行。</p><button type="button" disabled={dispatch.isFetching} onClick={() => void dispatch.refetch()}>{dispatch.isFetching ? "正在刷新…" : "刷新"}</button></div>}
    primary={<main className="oc-dispatch" id="agent-dispatch-title" tabIndex={-1}>
      {page.paused ? <aside className="oc-agent-warning" role="status"><strong>派发已全部暂停</strong><p>Agent 不会领到新的 Task。{page.control.note ? `说明：${page.control.note}` : ""}</p></aside> : null}
      {pause.isError ? <p className="oc-dispatch-error" role="alert">{pause.error instanceof Error ? pause.error.message : "暂停状态未能更新"}</p> : null}
      <section className="oc-dispatch-group" aria-labelledby="dispatch-held-title">
        <header><span>IN PROGRESS</span><h2 id="dispatch-held-title">正在进行</h2><small>{page.held.length} 个 Task</small></header>
        {held.length ? <div className="oc-dispatch-leases">{held.map((lease) => <HeldLease key={lease.lease_id} lease={lease} onNavigate={onNavigate} />)}</div>
          : <p>现在没有 Agent 持有 Task。{waiting ? "等待中的 Task 会在 Agent 下一次查看时被领取。" : ""}</p>}
      </section>
      {page.machines?.length ? <section className="oc-dispatch-group" aria-labelledby="dispatch-machines-title">
        <header><span>MACHINES</span><h2 id="dispatch-machines-title">无人值守的机器</h2><small>{page.machines.filter((row) => row.online).length} 台在线</small></header>
        <div className="oc-dispatch-projects">{page.machines.map((row) => <MachineRow key={row.machine} machine={row} onNavigate={onNavigate} />)}</div>
      </section> : null}
      <section className="oc-dispatch-group" aria-labelledby="dispatch-projects-title">
        <header><span>PROJECTS</span><h2 id="dispatch-projects-title">各项目</h2><small>{page.projects.length} 个项目</small></header>
        {page.projects.length ? <div className="oc-dispatch-projects">{page.projects.map((row) => <ProjectRow key={row.project} row={row} busy={pause.isPending} onNavigate={onNavigate} onPause={(item) => pause.mutate({ paused: !item.paused, project: item.project })} />)}</div>
          : <p>还没有可以派发的项目。</p>}
      </section>
    </main>}
    detail={null}
    evidence={<EvidenceFooter observedAt={page.observed_at} items={[
      { label: "租约", value: durationLabel(page.settings.lease_seconds) },
      { label: "汇报间隔", value: durationLabel(page.settings.report_every_seconds) },
      { label: "无人领取提醒", value: durationLabel(page.settings.unclaimed_after_seconds) },
    ]} />} />;
}
