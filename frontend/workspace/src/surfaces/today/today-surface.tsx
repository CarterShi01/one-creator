import { useState } from "react";
import type { ReactNode } from "react";
import { useQuery } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { messageDispositionMutation } from "@/query/message.mutations";
import type { RouteSnapshot } from "@frontend/frontend-core";
import type { MessageKind, MessagePriority, MessageView } from "@oc/contract/message";
import type { InformationEvent, InformationStage } from "@oc/contract/information";
import { F1AttentionWorklist } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { ComboBox, VirtualList } from "@/ui/primitives";
import { informationApi, informationQueries, invalidateAfterReceipt, messageQueries, queryKeys, todayQueries } from "@/query";
import "./today-surface.css";
import { NotificationSetup } from "./notification-setup";
import { ModuleActions } from "../actions";
import { messageTaskLink } from "./message-task";
import { providerObservationHref } from "../agent/provider-observation-surface";

const kindLabel: Record<MessageKind, string> = { action_required: "需要行动", update: "状态更新" };
const dispositionLabel: Readonly<Record<string, string>> = { unread: "未读", read: "已读", snoozed: "稍后提醒", acknowledged: "已处理" };
const priorityLabel: Record<MessagePriority, string> = { urgent: "紧急", high: "重要", normal: "普通", low: "低" };

function todayHref(route: RouteSnapshot, patch: Record<string, string>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(route.params)) if (value && ["today_view", "f", "act", "mode", "msg", "capability"].includes(key)) params.set(key, value);
  for (const [key, value] of Object.entries(patch)) {
    if (value) params.set(key, value);
    else params.delete(key);
  }
  const query = params.toString();
  return query ? `/cockpit?${query}` : "/";
}

function Loading() { return <section className="oc-m6-today-state" aria-busy="true"><h1>正在恢复消息</h1><p>先读取内部事项、外部消息和分诊状态。</p></section>; }
function Failure({ error, retry }: { readonly error: unknown; readonly retry: () => void }) { return <section className="oc-m6-today-state" role="alert"><h1>消息事实没有到达</h1><p>{error instanceof Error ? error.message : "连接失败"}</p><button type="button" onClick={retry}>重新读取</button></section>; }

const informationStages: readonly [InformationStage, string, string][] = [
  ["received", "收取", "连接器写入规范事件"],
  ["enriched", "富化", "ContentIngress 提取材料"],
  ["triaged", "判断", "Officer 给出优先级与去向"],
  ["actioned", "行动", "调用 OC App 能力或排队回复"],
  ["delivered", "送达", "Information Outbox 留下送达结果"],
];
const informationStageLabel = Object.fromEntries(informationStages.map(([stage, label]) => [stage, label])) as Record<InformationStage, string>;

function eventSummary(event: InformationEvent): string {
  if (event.triage?.summary) return event.triage.summary;
  for (const key of ["text", "title", "subject", "url"]) {
    const value = event.payload[key];
    if (typeof value === "string" && value.trim()) return value.trim().slice(0, 160);
  }
  return `${event.source} · ${event.kind}`;
}

function InformationDetail({ event, process, busy }: { readonly event: InformationEvent | undefined; readonly process: () => void; readonly busy: boolean }) {
  if (!event) return <aside className="oc-m6-information-state"><h2>选择一条外部信息</h2><p>这里显示来源、Officer 判断和跨域行动引用。外部会话正文不进入产品。</p><dl><div><dt>决策 Profile</dt><dd>InfoInteractionOfficer</dd></div><div><dt>入站</dt><dd>Information enrichment</dd></div><div><dt>出站</dt><dd>Information Outbox</dd></div></dl></aside>;
  const deliveryState = typeof event.delivery?.state === "string" ? event.delivery.state : "";
  const deliveryRef = typeof event.delivery?.receipt_ref === "string" ? event.delivery.receipt_ref : "";
  return <aside className="oc-m6-information-state"><span>{event.priority.toUpperCase()} · {informationStageLabel[event.stage]}</span><h2>{eventSummary(event)}</h2>
    <p>{event.enrichment?.source_text ?? "尚未生成富化正文。"}</p><dl><div><dt>来源</dt><dd>{event.source}</dd></div><div><dt>类型</dt><dd>{event.kind}</dd></div><div><dt>判断</dt><dd>{event.triage?.decision ?? "待 Officer"}</dd></div><div><dt>更新时间</dt><dd>{new Date(event.updated_at).toLocaleString("zh-CN")}</dd></div></dl>
    {event.delivery ? <dl aria-label="送达证据"><div><dt>送达状态</dt><dd>{deliveryState || "等待回执"}</dd></div><div><dt>送达凭证</dt><dd>{deliveryRef || "尚未返回"}</dd></div></dl> : null}
    <div className="oc-m6-message-actions">{!(["delivered", "archived"] as InformationStage[]).includes(event.stage) ? <button type="button" disabled={busy} onClick={process}>{busy ? "正在交给 Officer" : event.stage === "failed" ? "重新处理" : "交给 Officer 处理"}</button> : null}{event.triage?.action_ref ? <a href={event.triage.action_ref}>进入行动位置</a> : null}</div></aside>;
}

function InformationMessages({ tabs, route, onNavigate }: { readonly tabs: ReactNode; readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const information = useQuery(informationQueries.overview());
  const process = useMutation({
    mutationFn: informationApi.process,
    onSuccess: () => invalidateAfterReceipt([queryKeys.information.overview()]),
  });
  if (information.isPending) return <Loading />;
  if ((information.isError && information.data === undefined)) return <Failure error={information.error} retry={() => { void information.refetch(); }} />;
  const events = information.data.events;
  const selected = route.params.msg ? events.find((event) => event.event_id === route.params.msg) : undefined;
  const acceptedRun = selected && process.data?.event_id === selected.event_id
    ? String(process.data.run.run_id ?? "") : "";
  const ready = information.data.source.ok && information.data.processor.status === "configured";
  return <F1AttentionWorklist label="外部消息" state={ready ? "normal" : "partial"} route={{ canonicalHref: "/cockpit?today_view=external", detailParam: "msg", detailPresentation: "split", selectionActive: Boolean(selected), restorationKey: "information-title" }}
    identity={<IdentityBand eyebrow="Information · Officer" title="外部消息" meta={<span>{information.data.provider ?? "尚未连接处理 Agent"} · InfoInteractionOfficer</span>} />}
    tertiaryNavigation={tabs}
    primary={<article className="oc-m6-information" id="information-title" tabIndex={-1}>
      <header><h2>外界信息由一个 Officer 连续处理</h2><p>{events.length ? `${events.length} 条事件处于当前视图。` : "还没有连接器写入事件；空队列不会伪装成故障。"} {information.data.processor.detail}</p></header>
      <ol className="oc-m6-information__pipeline">{informationStages.map(([stage, title, detail], index) => <li key={stage}><span>{String(index + 1).padStart(2, "0")}</span><div><strong>{title}<em>{information.data.counts[stage]}</em></strong><p>{detail}</p></div></li>)}</ol>
      {events.length ? <div className="oc-m6-information__events">{events.map((event) => <button key={event.event_id} type="button" aria-current={selected?.event_id === event.event_id || undefined} onClick={() => onNavigate(todayHref(route, { msg: event.event_id }))}><span>{event.priority.toUpperCase()}</span><div><small>{event.source} · {informationStageLabel[event.stage]}</small><strong>{eventSummary(event)}</strong><p>{new Date(event.updated_at).toLocaleString("zh-CN")}</p></div></button>)}</div> : null}
    </article>}
    detail={<><InformationDetail event={selected} busy={process.isPending || !ready} process={() => selected && ready && process.mutate(selected.event_id)} />
      {acceptedRun ? <p className="oc-m6-information-receipt" role="status">Officer 已接收 · <code>{acceptedRun}</code></p> : null}
      {process.isError ? <p role="alert">{process.error instanceof Error ? process.error.message : "Officer 暂时无法接收这条信息。"}</p> : null}</>}
    evidence={<EvidenceFooter observedAt={information.data.observed_at} items={[{ label: "Owner", value: "Information" }, { label: "Decision", value: "InfoInteractionOfficer" }]} />} />;
}

function MessageDetail({ view, mutate, busy, onChat, onNavigate }: { readonly view: MessageView | undefined; readonly mutate: (operation: "read" | "snooze" | "acknowledge") => void; readonly busy: boolean; readonly onChat: () => void; readonly onNavigate: (href: string) => void }) {
  if (!view) return <aside className="oc-m6-message-detail"><h2>选择一条需要判断的事项</h2><p>这里显示原因、来源引用与完成标准。</p></aside>;
  const message = view.message;
  const taskLink = messageTaskLink(message);
  return <aside className="oc-m6-message-detail" data-severity={message.priority}><span>{priorityLabel[message.priority]} · {kindLabel[message.kind]}</span><h2>{message.summary}</h2>
    {message.instruction ? <section><strong>到了做什么</strong><p>{message.instruction}</p></section> : null}
    <dl><div><dt>来源</dt><dd>{message.producer_id}</dd></div><div><dt>证据</dt><dd>{message.evidence_refs[0] ? <code>{message.evidence_refs[0]}</code> : "未附证据引用"}</dd></div></dl>
    {message.completion_policy === "source" ? <p>这项工作必须在原事实中解决；已读或聊天不会把它标成完成。</p> : null}
    <div className="oc-m6-message-actions">{taskLink ? <a href={taskLink.href} onClick={(event) => { event.preventDefault(); onNavigate(taskLink.href); }}>{taskLink.label}</a> : null}<button type="button" onClick={onChat}>去聊天</button>
      {view.effective_disposition === "unread" ? <button type="button" disabled={busy} onClick={() => mutate("read")}>标记已读</button> : null}
      {message.completion_policy === "acknowledge" ? <button type="button" disabled={busy} onClick={() => mutate("acknowledge")}>确认完成</button> : null}
      <button type="button" disabled={busy} onClick={() => mutate("snooze")}>两小时后提醒</button></div>
  </aside>;
}

function messageTabs(route: RouteSnapshot, onNavigate: (href: string) => void, current: string) {
  return <PageTabs label="消息视角" current={current} onNavigate={onNavigate} items={[
    { id: "attention", label: "待我处理", href: todayHref(route, { today_view: "", f: "", act: "", msg: "", capability: "" }) },
    { id: "external", label: "外部消息", href: todayHref(route, { today_view: "external", f: "", act: "", msg: "", capability: "" }) },
    { id: "updates", label: "状态更新", href: todayHref(route, { today_view: "updates", f: "", act: "", msg: "", capability: "" }) },
    { id: "direction", label: "今日方向", href: todayHref(route, { today_view: "direction", f: "", act: "", msg: "", capability: "" }) },
  ]} />;
}

function MessageViews({ route, onNavigate, showBrowserPushSetup }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; readonly showBrowserPushSetup: boolean }) {
  const [showClosed, setShowClosed] = useState(false);
  const overview = useQuery(todayQueries.overview());
  const inbox = useQuery(messageQueries.list(showClosed ? "all" : "open"));
  const mutation = useMutation(messageDispositionMutation());
  if (overview.isPending || inbox.isPending) return <Loading />;
  if ((overview.isError && overview.data === undefined) || (inbox.isError && inbox.data === undefined)) return <Failure error={overview.error ?? inbox.error} retry={() => { void overview.refetch(); void inbox.refetch(); }} />;
  const view = route.params.today_view ?? "attention";
  const kind = route.params.f ?? "all"; const actionableOnly = route.params.act === "actionable";
  const viewMessages = inbox.data.messages.filter(({ message }) => view === "updates"
    ? message.kind === "update" : message.kind === "action_required");
  const rows = viewMessages.filter(({ message }) => (kind === "all" || message.kind === kind)
    && (!actionableOnly || message.kind === "action_required"));
  const selected = route.params.msg
    ? inbox.data.messages.find(({ message }) => message.message_id === route.params.msg)
    : undefined;
  const unhealthySources = Object.values(overview.data.sources).filter((source) => !source.ok).length;
  const unavailableLabels = Object.entries(overview.data.sources)
    .filter(([, source]) => !source.ok)
    .map(([name]) => name);
  const detail = <MessageDetail view={selected} busy={mutation.isPending} mutate={(operation) => selected && mutation.mutate({ view: selected, operation })} onChat={() => selected && onNavigate(providerObservationHref(selected.message.ref))} onNavigate={onNavigate} />;
  const tabs = messageTabs(route, onNavigate, view);
  const messageRow = (item: MessageView) => <button key={item.message.message_id} type="button" className="oc-message-row"
    data-severity={item.message.priority} aria-current={selected?.message.message_id === item.message.message_id || undefined}
    onClick={() => onNavigate(todayHref(route, { msg: item.message.message_id }))}>
    <i aria-hidden="true" data-unread={item.effective_disposition === "unread" || undefined} />
    <div><small>{priorityLabel[item.message.priority]} · {kindLabel[item.message.kind]}</small><strong>{item.message.summary}</strong>
      <p>{item.message.instruction || item.message.producer_id}</p></div><em>{dispositionLabel[item.effective_disposition]}</em>
  </button>;
  if (view === "external") return <InformationMessages tabs={tabs} route={route} onNavigate={onNavigate} />;
  if (view === "direction") return <F1AttentionWorklist label="今日方向" state={unhealthySources ? "partial" : "normal"} route={{ canonicalHref: todayHref(route, {}), restorationKey: "today-title" }}
    identity={<IdentityBand eyebrow="Today · Direction" title="今日方向" meta={<span>从长期领域落到本周，再收敛到今天</span>} />}
    tertiaryNavigation={tabs}
    primary={<article className="oc-m6-direction" id="today-title" tabIndex={-1}><section className="oc-m6-direction__mainline"><span>MAINLINE / 今日主线</span><h2>{overview.data.focus.mainline || "权威中尚未声明今日主线"}</h2><p>今天新增的行动应能解释它如何推进这条主线。</p></section><div className="oc-m6-direction__columns"><section><h3>本周落点</h3>{overview.data.focus.weekly.length ? <ol>{overview.data.focus.weekly.map((item) => <li key={item}>{item}</li>)}</ol> : <p>本周落点尚未声明。</p>}</section><section data-tone="boundary"><h3>明确不做</h3>{overview.data.focus.notdoing.length ? <ul>{overview.data.focus.notdoing.map((item) => <li key={item}>{item}</li>)}</ul> : <p>尚未声明停止边界。</p>}</section></div></article>}
    detail={<aside className="oc-m6-direction-trace"><h2>方向来源</h2><dl><div><dt>主线</dt><dd>{overview.data.focus.mainline_ref ?? "Focus authority"}</dd></div><div><dt>本周目标</dt><dd>{overview.data.focus.weekly_refs?.length ?? overview.data.focus.weekly.length}</dd></div><div><dt>来源完整度</dt><dd>{Object.keys(overview.data.sources).length - unhealthySources}/{Object.keys(overview.data.sources).length}</dd></div></dl></aside>}
    evidence={<EvidenceFooter observedAt={overview.data.assembled_at} items={[{ label: "Truth", value: "Focus authority" }, { label: "Boundary", value: `${overview.data.focus.notdoing.length} explicit` }]} />} />;
  return <F1AttentionWorklist label="今日注意力" state={unhealthySources ? "partial" : "normal"} route={{ canonicalHref: todayHref(route, {}), detailParam: "msg", selectionActive: Boolean(route.params.msg), restorationKey: "today-title" }}
    identity={<IdentityBand eyebrow={view === "updates" ? "Today · Updates" : "Today · Attention"} title={view === "updates" ? "状态更新" : "待我处理"}
      meta={<span>{view === "updates" ? "只读变化与事实摘要" : `本周 ${overview.data.focus.weekly.length} 个落点 · 明确不做 ${overview.data.focus.notdoing.length} 项`}</span>}
      actions={<ModuleActions module="message" />} />}
    tertiaryNavigation={tabs}
    toolbar={<div className="oc-m6-today-toolbar"><label>类型<ComboBox label="类型" value={kind} onChange={(value) => onNavigate(todayHref(route, { f: value }))}
      options={[{ value: "all", label: "全部" }, ...Object.entries(kindLabel).map(([value, label]) => ({ value, label }))]} /></label>
      {view === "attention" ? <label><input type="checkbox" checked={actionableOnly} onChange={(event) => onNavigate(todayHref(route, { act: event.target.checked ? "actionable" : "" }))} />仅可行动</label> : null}
      <label><input type="checkbox" checked={showClosed} onChange={(event) => setShowClosed(event.target.checked)} />显示已处理</label><button type="button" onClick={() => { void overview.refetch(); void inbox.refetch(); }}>刷新</button></div>}
    primary={<div className="oc-m6-attention-list" id="today-title" tabIndex={-1}>{view === "attention" && showBrowserPushSetup ? <NotificationSetup /> : null}{unavailableLabels.length ? <p className="oc-m6-source-warning" role="status">{unavailableLabels.join("、")}来源当前不可达。</p> : null}{!rows.length ? <div className="oc-empty"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 13.5 6.5 5.5h11l2.5 8v4a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5Z" /><path d="M4 13.5h4.5l1 2.5h5l1-2.5H20" /></svg><strong>现在没有需要你处理的事</strong><p className="oc-m6-today-empty">当前筛选下没有待处理事项。Agent 需要你决定或回答时，会出现在这里。</p></div>
      : rows.length > 100 ? <VirtualList items={rows} itemKey={(item) => item.message.message_id} label="消息" estimateSize={112} restorationKey="message:inbox">{messageRow}</VirtualList>
        : rows.map(messageRow)}</div>}
    detail={detail}
    evidence={<EvidenceFooter observedAt={inbox.data.messages[0]?.observed_at ?? overview.data.assembled_at} items={[{ label: "Authority", value: "Message" }, { label: "Count", value: inbox.data.messages.length }]} />} />;
}

export function M6TodaySurface({ route, onNavigate, showBrowserPushSetup = true }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void; readonly showBrowserPushSetup?: boolean }) {
  return <MessageViews route={route} onNavigate={onNavigate} showBrowserPushSetup={showBrowserPushSetup} />;
}
