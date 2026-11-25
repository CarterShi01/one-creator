import { useState, type FormEvent, type ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { Schedule, ScheduleDraft, SchedulePage, ScheduleRun, ScheduleTrigger } from "@oc/contract/automation";
import type { ResidentAutomationSummary, ResidentProvider, ResidentRun } from "@oc/contract/resident";
import { F5DenseOperations } from "@/floorplans";
import { EvidenceFooter, IdentityBand, Skeleton } from "@/ui";
import {
  agentQueries, automationQueries, hubApi, hubQueries, invalidateAfterReceipt, queryKeys, taskDetailHref, taskFromRef, taskProjectLabel, useAfterPrimary,
} from "@/query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { runningHref } from "./running-surface";
import { schedulesHref } from "./start-strip";
import "./schedules-surface.css";

// ---- words -------------------------------------------------------------------------

const WEEKDAYS = "一二三四五六日";

function localTimeZone(): string {
  try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"; } catch { return "UTC"; }
}

function clock(date: Date): string {
  return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
}

/** 今天 09:00 · 明天 09:00 · 周五 18:00 · 12月1日 10:00 — a due time as the person reads it. */
export function dueLabel(value: string | null | undefined, now = new Date()): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.valueOf())) return value;
  const day = (moment: Date) => new Date(moment.getFullYear(), moment.getMonth(), moment.getDate()).valueOf();
  const days = Math.round((day(date) - day(now)) / 86_400_000);
  if (days === 0) return `今天 ${clock(date)}`;
  if (days === 1) return `明天 ${clock(date)}`;
  if (days === -1) return `昨天 ${clock(date)}`;
  if (days > 1 && days < 7) return `周${WEEKDAYS[(date.getDay() + 6) % 7]} ${clock(date)}`;
  return `${date.getMonth() + 1}月${date.getDate()}日 ${clock(date)}`;
}

/** One run in one line: which task it made, or why nothing happened. */
export function runLabel(run: ScheduleRun): string {
  const when = dueLabel(run.settled_at);
  if (run.outcome === "task") return `✓ ${when}`;
  if (run.outcome === "asked") return `问过你 · ${when}`;
  if (run.outcome === "missed") return `错过：当时没有人来取 · ${when}`;
  return run.settled_by === "person" ? `你跳过了 · ${when}` : `跳过 · ${when}`;
}

// ---- the form ----------------------------------------------------------------------

type Kind = ScheduleTrigger["kind"];
const KINDS: readonly { readonly value: Kind; readonly label: string }[] = [
  { value: "daily", label: "每天" }, { value: "weekly", label: "每周" },
  { value: "interval", label: "每隔" }, { value: "once", label: "一次" },
];
const INTERVALS: readonly { readonly minutes: number; readonly label: string }[] = [
  { minutes: 15, label: "15 分钟" }, { minutes: 30, label: "30 分钟" }, { minutes: 60, label: "1 小时" },
  { minutes: 120, label: "2 小时" }, { minutes: 240, label: "4 小时" }, { minutes: 720, label: "12 小时" },
];

interface Draft {
  readonly kind: Kind; readonly at: string; readonly days: readonly number[]; readonly minutes: number; readonly once: string;
  readonly what: string; readonly project: string; readonly mode: "run" | "ask";
  readonly acceptance: string; readonly agent: string; readonly machine: string;
}

const EMPTY: Draft = { kind: "daily", at: "09:00", days: [0], minutes: 60, once: "", what: "", project: "", mode: "run", acceptance: "", agent: "", machine: "" };

/** Three examples for an empty page; picking one fills the form. */
export const SCHEDULE_EXAMPLES: readonly { readonly label: string; readonly draft: Partial<Draft> }[] = [
  { label: "每天早上整理昨天的会话", draft: { kind: "daily", at: "09:00", what: "整理昨天的会话，把要记下的写进项目资料。" } },
  { label: "每周五写本周进展", draft: { kind: "weekly", days: [4], at: "18:00", what: "写本周进展：做完了什么、卡在哪里、下周打算做什么。", mode: "ask" } },
  { label: "每小时检查一次线上告警", draft: { kind: "interval", minutes: 60, what: "检查一次线上告警，有新的就告诉我。" } },
];

function draftOf(schedule: Schedule): Draft {
  const trigger = schedule.trigger;
  return {
    ...EMPTY, kind: trigger.kind,
    at: trigger.kind === "daily" || trigger.kind === "weekly" ? trigger.at : EMPTY.at,
    days: trigger.kind === "weekly" ? trigger.days : EMPTY.days,
    minutes: trigger.kind === "interval" ? trigger.minutes : EMPTY.minutes,
    once: trigger.kind === "once" ? trigger.at : "",
    what: schedule.what, project: schedule.project, mode: schedule.mode,
    acceptance: schedule.acceptance.join("\n"), agent: schedule.agent, machine: schedule.machine,
  };
}

function triggerOf(draft: Draft): ScheduleTrigger {
  if (draft.kind === "weekly") return { kind: "weekly", days: [...draft.days].sort(), at: draft.at };
  if (draft.kind === "interval") return { kind: "interval", minutes: draft.minutes };
  if (draft.kind === "once") return { kind: "once", at: draft.once };
  return { kind: "daily", at: draft.at };
}

function ScheduleForm({ initial, schedule, onDone }: {
  readonly initial: Partial<Draft>; readonly schedule?: Schedule; readonly onDone: (saved: Schedule | null) => void;
}) {
  // A different example remounts the form (see its `key`), so the draft starts from it.
  const [draft, setDraft] = useState<Draft>(() => ({ ...EMPTY, ...initial }));
  const dispatch = useQuery(agentQueries.dispatch());
  const hosting = useQuery(agentQueries.hostingSetup());
  const projects = (dispatch.data?.projects ?? []).flatMap((row) => row.project ? [row.project] : []);
  const machines = dispatch.data?.machines ?? [];
  const set = (change: Partial<Draft>) => setDraft((current) => ({ ...current, ...change }));
  const save = useMutation({
    mutationFn: () => {
      const body: ScheduleDraft & { expected_revision?: number } = {
        ...(schedule ? { schedule_id: schedule.schedule_id, expected_revision: schedule.revision } : {}),
        what: draft.what.trim(), trigger: triggerOf(draft), timezone: localTimeZone(), mode: draft.mode, project: draft.project,
        agent: draft.agent, machine: draft.machine,
        acceptance: draft.acceptance.split("\n").map((line) => line.trim()).filter(Boolean),
      };
      return hubApi.saveSchedule(body);
    },
    onSuccess: async (result) => { await invalidateAfterReceipt([queryKeys.hub.all]); onDone(result.schedule); },
  });
  const ready = draft.what.trim() && (draft.kind !== "weekly" || draft.days.length) && (draft.kind !== "once" || draft.once);
  return <form className="oc-schedule-form" aria-label={schedule ? "修改定时" : "新建定时"}
    onSubmit={(event: FormEvent) => { event.preventDefault(); if (ready) save.mutate(); }}>
    <div className="oc-schedule-form__row"><span>什么时候</span>
      <div className="oc-schedule-form__when">
        <select aria-label="多久一次" value={draft.kind} onChange={(event) => set({ kind: event.target.value as Kind })}>
          {KINDS.map((kind) => <option key={kind.value} value={kind.value}>{kind.label}</option>)}</select>
        {draft.kind === "weekly" ? <span className="oc-schedule-form__days" role="group" aria-label="星期几">
          {[...WEEKDAYS].map((name, day) => <label key={name}><input type="checkbox" checked={draft.days.includes(day)}
            onChange={(event) => set({ days: event.target.checked ? [...draft.days, day] : draft.days.filter((item) => item !== day) })} />周{name}</label>)}
        </span> : null}
        {draft.kind === "daily" || draft.kind === "weekly" ? <input type="time" aria-label="几点" required value={draft.at} onChange={(event) => set({ at: event.target.value })} /> : null}
        {draft.kind === "interval" ? <select aria-label="间隔" value={draft.minutes} onChange={(event) => set({ minutes: Number(event.target.value) })}>
          {INTERVALS.map((item) => <option key={item.minutes} value={item.minutes}>{item.label}</option>)}</select> : null}
        {draft.kind === "once" ? <input type="datetime-local" aria-label="哪一天几点" required value={draft.once} onChange={(event) => set({ once: event.target.value })} /> : null}
      </div></div>
    <label className="oc-schedule-form__row"><span>做什么</span>
      <textarea rows={3} required maxLength={4000} value={draft.what} placeholder="一句话或一段话，会原样交给 Agent" onChange={(event) => set({ what: event.target.value })} /></label>
    <label className="oc-schedule-form__row"><span>在哪个项目</span>
      <select value={draft.project} onChange={(event) => set({ project: event.target.value })}>
        <option value="">无项目</option>
        {projects.map((slug) => <option key={slug} value={slug}>{slug}</option>)}
      </select></label>
    <fieldset className="oc-schedule-form__row"><legend>到点后</legend>
      <span className="oc-schedule-form__modes">
        <label><input type="radio" name="schedule-mode" checked={draft.mode === "run"} onChange={() => set({ mode: "run" })} />直接做</label>
        <label><input type="radio" name="schedule-mode" checked={draft.mode === "ask"} onChange={() => set({ mode: "ask" })} />先问我</label>
      </span></fieldset>
    <details className="oc-schedule-form__more">
      <summary>更多选项</summary>
      <label className="oc-schedule-form__row"><span>做完的样子</span>
        <textarea rows={3} value={draft.acceptance} placeholder="每行一条；不写时，Agent 交回它做了什么、结果在哪" onChange={(event) => set({ acceptance: event.target.value })} /></label>
      <label className="oc-schedule-form__row"><span>指定 Agent</span>
        <select value={draft.agent} onChange={(event) => set({ agent: event.target.value })}>
          <option value="">任意就绪的 Agent</option>
          {(hosting.data?.agents ?? []).map((agent) => <option key={agent.id} value={agent.id}>{agent.label}</option>)}
        </select></label>
      <label className="oc-schedule-form__row"><span>指定电脑</span>
        <select value={draft.machine} onChange={(event) => set({ machine: event.target.value })}>
          <option value="">任意托管的电脑</option>
          {machines.map((machine) => <option key={machine.machine} value={machine.machine}>{machine.label}</option>)}
        </select></label>
    </details>
    <small>按这台电脑的时区（{localTimeZone()}）计时。</small>
    {save.isError ? <p role="alert">{save.error instanceof Error && save.error.message ? `没有保存：${save.error.message}` : "没有保存成功，请再试一次。"}</p> : null}
    <div className="oc-schedule-form__actions">
      <button type="button" data-variant="quiet" onClick={() => onDone(null)}>取消</button>
      <button type="submit" data-variant="primary" disabled={!ready || save.isPending}>{save.isPending ? "正在保存…" : "保存"}</button>
    </div>
  </form>;
}

// ---- one schedule ------------------------------------------------------------------

function ScheduleDetail({ id, onNavigate }: { readonly id: string; readonly onNavigate: (href: string) => void }) {
  const detail = useQuery(hubQueries.schedule(id));
  const [editing, setEditing] = useState(false);
  const [removing, setRemoving] = useState(false);
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all, queryKeys.agent.all]);
  const runNow = useMutation({ mutationFn: () => hubApi.runScheduleNow(id), onSuccess: refresh });
  const toggle = useMutation({ mutationFn: (state: "on" | "paused") => hubApi.setScheduleState(id, state), onSuccess: refresh });
  const remove = useMutation({ mutationFn: () => hubApi.removeSchedule(id), onSuccess: async () => { await refresh(); onNavigate(schedulesHref()); } });
  if (detail.isPending) return <aside className="oc-schedule-detail"><p>正在读取…</p></aside>;
  if (detail.isError || !detail.data) return <aside className="oc-schedule-detail" role="alert"><p>这条定时不存在或暂时读不到。</p>
    <button type="button" onClick={() => onNavigate(schedulesHref())}>回到列表</button></aside>;
  const { schedule, runs } = detail.data;
  const busy = runNow.isPending || toggle.isPending || remove.isPending;
  const go = (href: string) => (event: { preventDefault: () => void }) => { event.preventDefault(); onNavigate(href); };
  if (editing) return <aside className="oc-schedule-detail"><h2>修改定时</h2>
    <ScheduleForm initial={draftOf(schedule)} schedule={schedule} onDone={() => setEditing(false)} /></aside>;
  return <aside className="oc-schedule-detail" aria-labelledby="schedule-detail-title">
    <span>{schedule.when}{schedule.mode === "ask" ? " · 先问我" : ""}{schedule.state === "paused" ? " · 已暂停" : ""}</span>
    <h2 id="schedule-detail-title">{schedule.name}</h2>
    <dl>
      <div><dt>下次</dt><dd>{schedule.state === "paused" ? "已暂停" : dueLabel(schedule.next_due_at)}</dd></div>
      <div><dt>项目</dt><dd>{taskProjectLabel(schedule.project || null)}</dd></div>
      <div><dt>谁建的</dt><dd>{schedule.created_by.kind === "router" ? `中控（${schedule.created_by.label}）按你的话` : "你"}</dd></div>
    </dl>
    <p className="oc-schedule-detail__what">{schedule.what}</p>
    <div className="oc-schedule-detail__actions">
      <button type="button" data-variant="primary" disabled={busy} onClick={() => runNow.mutate()}>{runNow.isPending ? "正在建任务…" : "立即做一次"}</button>
      <button type="button" disabled={busy} onClick={() => toggle.mutate(schedule.state === "paused" ? "on" : "paused")}>{schedule.state === "paused" ? "恢复" : "暂停"}</button>
      <button type="button" disabled={busy} onClick={() => setEditing(true)}>修改</button>
      {removing ? <><button type="button" data-variant="danger" disabled={busy} onClick={() => remove.mutate()}>确认删除</button>
        <button type="button" data-variant="quiet" onClick={() => setRemoving(false)}>算了</button></>
        : <button type="button" data-variant="danger" disabled={busy} onClick={() => setRemoving(true)}>删除</button>}
    </div>
    {runNow.isSuccess ? <p role="status">已建好一个任务{runNow.data.run.task_ref ? "，" : "。"}{(() => {
      const task = taskFromRef(runNow.data.run.task_ref);
      return task ? <a href={taskDetailHref(task.taskId)} onClick={go(taskDetailHref(task.taskId))}>去看任务 #{task.taskId}</a> : null;
    })()}</p> : null}
    {runNow.isError || toggle.isError || remove.isError ? <p role="alert">没有成功，请再试一次。</p> : null}
    <section><h3>最近 {runs.length} 次</h3>
      {runs.length ? <ol className="oc-schedule-runs">{runs.map((run) => {
        const task = taskFromRef(run.task_ref);
        return <li key={run.slot} data-outcome={run.outcome}>
          <span>{runLabel(run)}</span>
          {task ? <a href={taskDetailHref(task.taskId)} onClick={go(taskDetailHref(task.taskId))}>任务 #{task.taskId}</a> : null}
        </li>;
      })}</ol> : <p>还没到过点。</p>}
    </section>
  </aside>;
}

// ---- Agent-side schedules (records only) ---------------------------------------------

function providerName(providers: readonly ResidentProvider[], ref: string): string {
  return providers.find((provider) => provider.ref === ref)?.display_name ?? ref.replace(/^resident-provider:\/\//, "");
}

function instant(value: string | number | null | undefined): string {
  if (value == null || value === "") return "—";
  const date = typeof value === "number" ? new Date(value * 1_000) : new Date(value);
  return Number.isNaN(date.valueOf()) ? String(value) : date.toLocaleString("zh-CN", { hour12: false });
}

function runStatus(value: string | null): string {
  if (value === "completed" || value === "succeeded") return "已完成";
  if (value === "running") return "运行中";
  if (value === "error" || value === "failed") return "失败";
  return value || "还没运行";
}

function AgentJobDetail({ jobRef, providers, onNavigate }: { readonly jobRef: string; readonly providers: readonly ResidentProvider[]; readonly onNavigate: (href: string) => void }) {
  const detail = useQuery(automationQueries.job(jobRef));
  const runs = useQuery(automationQueries.runs(jobRef));
  if (detail.isPending) return <aside className="oc-schedule-detail"><p>正在读取…</p></aside>;
  const job = detail.data;
  if (detail.isError || !job) return <aside className="oc-schedule-detail" role="alert"><p>这条记录不存在或暂时读不到。</p>
    <button type="button" onClick={() => onNavigate(schedulesHref())}>回到列表</button></aside>;
  return <aside className="oc-schedule-detail" aria-labelledby="agent-job-title">
    <span>Agent 那边的定时 · {providerName(providers, job.provider_ref)}</span>
    <h2 id="agent-job-title">{job.name}</h2>
    <p>它跑在 Agent 自己那边。要修改、暂停或立即运行，请在那个 Agent 里操作；OC 只显示它报上来的内容。</p>
    <dl>
      <div><dt>何时</dt><dd>{job.trigger.display ?? job.trigger.expression ?? job.trigger.type}</dd></div>
      <div><dt>下次</dt><dd>{job.enabled ? instant(job.next_run_at) : "已暂停"}</dd></div>
      <div><dt>上次</dt><dd>{instant(job.last_run_at)} · {runStatus(job.last_status)}</dd></div>
    </dl>
    {job.last_error ? <p role="alert">最近一次出错：{job.last_error}</p> : null}
    {job.instruction ? <details><summary>它要做的事</summary><pre>{job.instruction}</pre></details> : null}
    <section><h3>运行记录</h3>
      {runs.isPending ? <p>正在读取…</p> : !runs.data?.runs.length ? <p>还没有运行记录。</p>
        : <ol className="oc-schedule-runs">{runs.data.runs.slice(0, 10).map((run: ResidentRun) => <li key={run.ref}>
          <span>{instant(run.observed_at)} · {runStatus(run.state)}</span>{run.summary ? <small>{run.summary}</small> : null}</li>)}</ol>}
    </section>
  </aside>;
}

// ---- the page ----------------------------------------------------------------------

/** One notice at the top, only when it is true (5.6). */
function Notice({ page, onNavigate }: { readonly page: SchedulePage; readonly onNavigate: (href: string) => void }) {
  if (!page.schedules.length) return null;
  const go = (event: { preventDefault: () => void }) => { event.preventDefault(); onNavigate(runningHref()); };
  if (!page.hosting_online && page.router === "none") return <p className="oc-schedule-notice" role="status">
    现在没有电脑在托管，也没有中控：定时要等你打开 OC 才会排上任务。<a href={runningHref()} onClick={go}>去开启托管 →</a></p>;
  if (!page.hosting_online) return <p className="oc-schedule-notice" role="status">没有托管的电脑：到点的任务会排队，等你让某个 Agent 去领。</p>;
  if (page.missed_last_day) return <p className="oc-schedule-notice" role="status">过去 24 小时错过了 {page.missed_last_day} 次：当时没有人来取。</p>;
  return null;
}

function ScheduleRow({ schedule, selected, onOpen }: { readonly schedule: Schedule; readonly selected: boolean; readonly onOpen: () => void }) {
  return <li><button type="button" className="oc-schedule-row" aria-current={selected || undefined} data-state={schedule.state} onClick={onOpen}>
    <span className="oc-schedule-row__when">{schedule.when}</span>
    <strong>{schedule.name}{schedule.mode === "ask" ? <small>（先问我）</small> : null}</strong>
    <span>{taskProjectLabel(schedule.project || null)}</span>
    <span>{schedule.state === "paused" ? "已暂停" : `下次 ${dueLabel(schedule.next_due_at)}`}</span>
    <span>{schedule.last_run ? `上次 ${runLabel(schedule.last_run)}` : "还没到过点"}</span>
  </button></li>;
}

const noJobs: readonly ResidentAutomationSummary[] = [];
const noProviders: readonly ResidentProvider[] = [];

/**
 * 自动化 › 定时: when things are done. The person's own schedules live in OC
 * and are settled whenever someone comes to ask (a hosting computer, the
 * router, or the person); OC keeps no timer. Schedules Agents run on their own
 * side are listed below them, read-only.
 */
export function SchedulesSurface({ route, navigation, onNavigate }: {
  readonly route: RouteSnapshot;
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
}) {
  const page = useQuery(hubQueries.schedules());
  // The Agent-side list is its own section below: read it after OC's own schedules.
  const agentSideReady = useAfterPrimary(!page.isPending);
  const agentSide = useQuery({ ...automationQueries.page(), enabled: agentSideReady });
  const scheduleId = route.params.sel ?? "";
  const jobRef = route.params.job ?? "";
  const creating = route.params.act === "new";
  const [example, setExample] = useState<Partial<Draft> | null>(null);
  if (page.isPending) return <section className="oc-m6-today-state">{navigation}<Skeleton label="正在读取定时" rows={5} /></section>;
  // OC's own schedules unreadable: say so, and still show what the Agents reported.
  const unreadable = page.isError && page.data === undefined;
  const data: SchedulePage = page.data ?? { ok: true, schema: "oc.automation-schedules/1", schedules: [], missed_last_day: 0,
    hosting_online: true, router: "none", observed_at: new Date().toISOString() };
  const jobs = agentSide.data?.automations ?? noJobs;
  const providers = agentSide.data?.providers ?? noProviders;
  const formOpen = creating || example !== null;
  const openForm = (draft: Partial<Draft> = {}) => { setExample(draft); if (!creating) onNavigate(schedulesHref({ act: "new" })); };
  const closeForm = (saved: Schedule | null) => {
    setExample(null);
    onNavigate(saved ? schedulesHref({ sel: saved.schedule_id }) : schedulesHref());
  };
  const detail = scheduleId ? <ScheduleDetail id={scheduleId} onNavigate={onNavigate} />
    : jobRef ? <AgentJobDetail jobRef={jobRef} providers={providers} onNavigate={onNavigate} /> : null;
  return <F5DenseOperations label="定时" state="normal"
    route={{ canonicalHref: schedulesHref(), detailParam: scheduleId ? "sel" : "job", selectionActive: Boolean(scheduleId || jobRef), restorationKey: "schedules-title" }}
    identity={<IdentityBand title="定时"
      meta={<span>{data.schedules.length ? `${data.schedules.length} 条定时` : "到点要做的事"}</span>} />}
    tertiaryNavigation={navigation}
    toolbar={<button type="button" data-variant="primary" onClick={() => openForm()}>＋ 新建定时</button>}
    primary={<main className="oc-schedules" id="schedules-title" tabIndex={-1}>
      <Notice page={data} onNavigate={onNavigate} />
      {formOpen ? <section className="oc-schedules__new" aria-labelledby="schedule-new-title"><h2 id="schedule-new-title">新建定时</h2>
        <ScheduleForm key={JSON.stringify(example ?? {})} initial={example ?? {}} onDone={closeForm} /></section> : null}
      <section className="oc-schedules__group" aria-labelledby="schedules-oc-title">
        <header><h2 id="schedules-oc-title">OC 里的定时</h2></header>
        {unreadable ? <p role="alert">OC 里的定时暂时读不到。<button type="button" data-variant="quiet" onClick={() => void page.refetch()}>重新读取</button></p>
          : data.schedules.length ? <ul className="oc-schedule-list">{data.schedules.map((schedule) => <ScheduleRow key={schedule.schedule_id}
          schedule={schedule} selected={schedule.schedule_id === scheduleId}
          onOpen={() => onNavigate(schedulesHref({ sel: schedule.schedule_id }))} />)}</ul>
          : !formOpen ? <div className="oc-schedules__empty">
            <p>还没有定时。设一条，到点时 OC 会建一个任务，交给托管的电脑去做。比如：</p>
            <div>{SCHEDULE_EXAMPLES.map((item) => <button key={item.label} type="button" onClick={() => openForm(item.draft)}>{item.label}</button>)}</div>
            {data.router !== "none" ? <small>也可以直接对中控说"每天早上九点……"，它会替你建。</small> : null}
          </div> : null}
      </section>
      <section className="oc-schedules__group" aria-labelledby="schedules-agent-title">
        <header><h2 id="schedules-agent-title">Agent 那边的定时</h2><small>跑在 Agent 自己那边，OC 只显示</small></header>
        {agentSide.isPending ? <p>正在读取…</p>
          : agentSide.isError && !agentSide.data ? <p role="alert">暂时读不到 Agent 报上来的定时。</p>
            : jobs.length ? <ul className="oc-schedule-list" data-readonly="true">{jobs.map((job) => <li key={job.ref}>
              <button type="button" className="oc-schedule-row" aria-current={job.ref === jobRef || undefined} data-state={job.enabled ? "on" : "paused"}
                onClick={() => onNavigate(schedulesHref({ job: job.ref }))}>
                <span className="oc-schedule-row__when">{job.trigger.display ?? job.trigger.expression ?? job.trigger.type}</span>
                <strong>{job.name}</strong>
                <span>{providerName(providers, job.provider_ref)}</span>
                <span>{job.enabled ? `下次 ${instant(job.next_run_at)}` : "已暂停"}</span>
                <span>{runStatus(job.last_status)}</span>
              </button></li>)}</ul>
              : <p>没有 Agent 报上来的定时。</p>}
      </section>
    </main>}
    detail={detail}
    evidence={<EvidenceFooter observedAt={data.observed_at} items={[{ label: "时区", value: localTimeZone() }]} />} />;
}
