import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { Answerable, AutomationOverview, HubMessage, WaitingOn } from "@oc/contract/automation";
import { F1AttentionWorklist } from "@/floorplans";
import { EvidenceFooter, IdentityBand, Skeleton } from "@/ui";
import { ComboBox, VirtualList } from "@/ui/primitives";
import { hubApi, hubQueries, instantLabel, invalidateAfterReceipt, messageTarget, queryKeys, taskDetailHref, taskProjectLabel, useAfterPrimary } from "@/query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { messageDispositionMutation } from "@/query/message.mutations";
import { ModuleActions } from "../actions";
import { NotificationSetup } from "./notification-setup";
import { AnswerButtons, permissionAsk } from "./answer-buttons";
import { schedulesHref } from "./start-strip";
import { agoLabel, decisionSentence, priorityLabel, waitingLabel } from "./hub-labels";
import "./hub-surface.css";

const FILTERS: readonly { readonly value: string; readonly label: string }[] = [
  { value: "you", label: "等你" }, { value: "router", label: "等中控" },
  { value: "work", label: "在做" }, { value: "done", label: "已结束" }, { value: "all", label: "全部" },
];

export function messagesHref(patch: { readonly f?: string; readonly kind?: string; readonly msg?: string }): string {
  const params = new URLSearchParams({ v: "automation", automation_view: "messages" });
  if (patch.f && patch.f !== "you") params.set("f", patch.f);
  if (patch.kind) params.set("tag", patch.kind);
  if (patch.msg) params.set("msg", patch.msg);
  return `/cockpit?${params}`;
}

/** 来自定时「…」→ 任务「…」→ 这个问题: where a waiting thing came from, each part a link. */
function Chain({ answer, onNavigate }: { readonly answer: Answerable | undefined; readonly onNavigate: (href: string) => void }) {
  const schedules = useQuery({ ...hubQueries.schedules(), enabled: answer?.kind === "schedule" });
  if (!answer) return null;
  const go = (href: string) => (event: { preventDefault: () => void }) => { event.preventDefault(); onNavigate(href); };
  const parts: ReactNode[] = [];
  if (answer.kind === "schedule") {
    const schedule = schedules.data?.schedules.find((row) => row.schedule_id === answer.schedule_id);
    const href = schedulesHref({ sel: answer.schedule_id });
    parts.push(<a key="schedule" href={href} onClick={go(href)}>来自定时「{schedule?.name ?? answer.schedule_id}」</a>);
  } else {
    const href = taskDetailHref(answer.task_id);
    parts.push(<a key="task" href={href} onClick={go(href)}>{taskProjectLabel(answer.project)} · 任务 #{answer.task_id}</a>);
  }
  parts.push(<span key="this">这个{answer.kind === "schedule" ? "提醒" : "问题"}</span>);
  return <p className="oc-hub-chain">{parts.flatMap((part, index) => index ? [<i key={`arrow-${index}`} aria-hidden="true">→</i>, part] : [part])}</p>;
}

function Detail({ item, onNavigate }: { readonly item: HubMessage | undefined; readonly onNavigate: (href: string) => void }) {
  const full = useQuery(hubQueries.message(item?.message.ref ?? ""));
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all, queryKeys.message.all]);
  const disposition = useMutation({ ...messageDispositionMutation(), onSuccess: refresh });
  const confirm = useMutation({
    mutationFn: ({ decisionId, approve }: { readonly decisionId: string; readonly approve: boolean }) => hubApi.confirmWork(decisionId, approve),
    onSuccess: refresh,
  });
  if (!item) return <aside className="oc-m6-message-detail"><h2>选一条消息</h2><p>这里会显示发生了什么、该做什么，以及它被怎样处理过。</p></aside>;
  const view = full.data ?? item;
  const message = view.message;
  const answer = view.answer ?? item.answer;
  const go = (href: string) => (event: { preventDefault: () => void }) => { event.preventDefault(); onNavigate(href); };
  if (answer?.kind === "permission") {
    // A permission shows only who asks, on which task, and what it wants to do: never the session.
    const taskHref = taskDetailHref(answer.task_id);
    return <aside className="oc-m6-message-detail" data-severity={message.priority}>
      <span>权限确认 · {waitingLabel[view.waiting_on]}</span>
      <h2>{permissionAsk(answer)}{answer.tool ? ` ${answer.tool.title}` : ""}</h2>
      <dl>
        <div><dt>Agent</dt><dd>{answer.holder || answer.agent}</dd></div>
        <div><dt>任务</dt><dd><a href={taskHref} onClick={go(taskHref)}>{taskProjectLabel(answer.project)} · 任务 #{answer.task_id}</a></dd></div>
        {answer.tool ? <div><dt>想做什么</dt><dd>{answer.tool.kind} · <code>{answer.tool.title}</code></dd></div> : null}
      </dl>
      <AnswerButtons answer={answer} />
    </aside>;
  }
  const target = messageTarget(message);
  const decisions = view.decisions ?? (view.decision ? [view.decision] : []);
  const pending = decisions.find((decision) => decision.confirm === "pending");
  const busy = disposition.isPending || confirm.isPending;
  const act = (operation: "read" | "snooze" | "acknowledge") => disposition.mutate({ view, operation });
  return <aside className="oc-m6-message-detail" data-severity={message.priority}>
    <span>{view.type.name} · {waitingLabel[view.waiting_on]}</span>
    <h2>{message.summary}</h2>
    <Chain answer={answer} onNavigate={onNavigate} />
    {answer ? <AnswerButtons answer={answer} /> : null}
    {message.instruction ? <section><strong>该做什么</strong><p>{message.instruction}</p></section> : null}
    {message.completion_policy === "source" && view.waiting_on !== "done"
      ? <p>这件事要在它所在的地方办完才算结束。标记已读不会让它消失。</p> : null}
    {pending ? <section className="oc-hub-confirm"><strong>等你确认</strong>
      <p>这个任务源自外部内容，所以先停在这里。你确认后才会交给 Agent。</p>
      <div className="oc-m6-message-actions">
        <button type="button" disabled={busy} onClick={() => confirm.mutate({ decisionId: pending.decision_id, approve: true })}>确认，交给 Agent</button>
        <button type="button" disabled={busy} onClick={() => confirm.mutate({ decisionId: pending.decision_id, approve: false })}>不做</button>
      </div></section> : null}
    <section><strong>处理经过</strong>
      {decisions.length ? <ol className="oc-hub-decisions">{decisions.map((decision) => <li key={decision.decision_id}>
        <p>{decisionSentence(decision)}</p>
        {decision.quote ? <blockquote>{decision.quote}</blockquote> : null}
        <small>{instantLabel(decision.created_at)}</small>
      </li>)}</ol> : <p>{view.waiting_on === "router" ? "中控还没处理。超过十分钟没处理，它会直接来找你。" : "还没有人处理过。"}</p>}
    </section>
    <div className="oc-m6-message-actions">
      {target ? <a href={target.href} onClick={(event) => { event.preventDefault(); onNavigate(target.href); }}>{target.label}</a> : null}
      {view.effective_disposition === "unread" ? <button type="button" disabled={busy} onClick={() => act("read")}>标记已读</button> : null}
      {message.completion_policy === "acknowledge" && message.state === "open" ? <button type="button" disabled={busy} onClick={() => act("acknowledge")}>确认完成</button> : null}
      {message.state === "open" ? <button type="button" disabled={busy} onClick={() => act("snooze")}>两小时后提醒</button> : null}
    </div>
    {disposition.isError || confirm.isError ? <p role="alert">没有保存成功，请再试一次。</p> : null}
  </aside>;
}

/** The empty list says what is true right now, including where the router stands. */
function emptyState(filter: string, overview: AutomationOverview | undefined): { readonly title: string; readonly detail: string } {
  if (filter !== "you") return { title: "这里没有消息", detail: "换一个筛选条件看看。" };
  const health = overview?.health;
  const detail = !overview ? "Agent 需要你决定或回答时，会出现在这里。"
    : health === "on" || health === "slow" ? (overview.counts.router ? `中控正在值守，另有 ${overview.counts.router} 件在它那里。` : "中控正在值守。")
      : health === "paused" ? "值守已暂停：所有事都会直接出现在这里。"
        : health === "none" ? "没有中控：所有事都会直接出现在这里。"
          : "中控现在没有在值守：所有事都会直接出现在这里。";
  return { title: "现在没有等你的事。", detail };
}

/** 自动化 › 消息: everything that arrived, and for each one who it is waiting for. */
export function MessagesSurface({ route, navigation, onNavigate, showBrowserPushSetup }: {
  readonly route: RouteSnapshot;
  readonly navigation: ReactNode;
  readonly onNavigate: (href: string) => void;
  readonly showBrowserPushSetup: boolean;
}) {
  const filter = route.params.f ?? "you";
  const kind = route.params.tag ?? "";
  const page = useQuery(hubQueries.messages(filter, kind));
  // The totals and the type list only label the page: read them after the messages.
  const labelsReady = useAfterPrimary(!page.isPending);
  const overview = useQuery({ ...hubQueries.overview(), enabled: labelsReady });
  if (page.isPending) return <section className="oc-m6-today-state">{navigation}<Skeleton label="正在读取消息" rows={6} /></section>;
  if (page.isError && page.data === undefined) return <section className="oc-m6-today-state" role="alert"><h1>消息暂时读取不到</h1><p>{page.error instanceof Error ? page.error.message : "连接失败"}</p><button type="button" onClick={() => void page.refetch()}>重新读取</button></section>;
  const rows = page.data.messages;
  const selected = route.params.msg ? rows.find((item) => item.message.message_id === route.params.msg) : undefined;
  const types = overview.data?.definition.types ?? [];
  const totals = overview.data?.counts;
  const row = (item: HubMessage) => <div key={item.message.message_id} className="oc-message-item" data-answerable={item.answer ? item.answer.kind : undefined}>
    <button type="button" className="oc-message-row"
      data-severity={item.message.priority} data-waiting={item.waiting_on}
      aria-current={selected?.message.message_id === item.message.message_id || undefined}
      onClick={() => onNavigate(messagesHref({ f: filter, kind, msg: item.message.message_id }))}>
      <i aria-hidden="true" data-unread={item.effective_disposition === "unread" || undefined} />
      <div><small>{item.type.name} · {priorityLabel[item.message.priority]} · {agoLabel(item.message.received_at)}</small><strong>{item.message.summary}</strong>
        {item.answer ? null : <p>{item.decision ? decisionSentence(item.decision) : item.message.instruction}</p>}</div>
      <em data-waiting={item.waiting_on}>{waitingLabel[item.waiting_on as WaitingOn]}</em>
    </button>
    {item.answer ? <AnswerButtons answer={item.answer} compact /> : null}
  </div>;
  const empty = emptyState(filter, overview.data);
  return <F1AttentionWorklist label="消息" state="normal"
    route={{ canonicalHref: messagesHref({ f: filter, kind }), detailParam: "msg", selectionActive: Boolean(route.params.msg), restorationKey: "hub-messages-title" }}
    identity={<IdentityBand title="消息"
      meta={<span>{totals ? `${totals.you} 件等你 · ${totals.router} 件等中控 · ${totals.work} 件在做` : "每条消息都写明在等谁"}</span>} />}
    tertiaryNavigation={navigation}
    toolbar={<div className="oc-m6-today-toolbar">
      <ModuleActions module="automation" inline />
      <span className="oc-toolbar-spacer" />
      <label>在等谁<ComboBox label="在等谁" value={filter} options={FILTERS} onChange={(value) => onNavigate(messagesHref({ f: value, kind }))} /></label>
      <label>类型<ComboBox label="类型" value={kind || "all"} options={[{ value: "all", label: "全部类型" }, ...types.map((type) => ({ value: type.id, label: type.name }))]}
        onChange={(value) => onNavigate(messagesHref({ f: filter, kind: value === "all" ? "" : value }))} /></label>
      <button type="button" disabled={page.isFetching} onClick={() => void page.refetch()}>{page.isFetching ? "正在刷新…" : "刷新"}</button>
    </div>}
    primary={<div className="oc-m6-attention-list" id="hub-messages-title" tabIndex={-1}>
      {filter === "you" && showBrowserPushSetup ? <NotificationSetup /> : null}
      {!rows.length ? <div className="oc-empty"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 13.5 6.5 5.5h11l2.5 8v4a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z" /><path d="M4 13.5h4.5l1 2.5h5l1-2.5H20" /></svg><strong>{empty.title}</strong><p className="oc-m6-today-empty">{empty.detail}</p></div>
        : rows.length > 100 ? <VirtualList items={rows} itemKey={(item) => item.message.message_id} label="消息" estimateSize={112} restorationKey="hub:messages">{row}</VirtualList>
          : rows.map(row)}
      {page.data.truncated ? <p className="oc-m6-source-warning" role="status">消息太多，只显示了前 {rows.length} 条。用上面的筛选缩小范围。</p> : null}
    </div>}
    detail={<Detail item={selected} onNavigate={onNavigate} />}
    evidence={<EvidenceFooter observedAt={page.data.observed_at} items={[{ label: "显示", value: String(rows.length) }]} />} />;
}
