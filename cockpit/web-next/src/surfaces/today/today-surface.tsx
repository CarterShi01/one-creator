import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { MessageItem, MessageGroup } from "@oc/contract/cockpit";
import { F1AttentionWorklist } from "@/floorplans";
import { EvidenceFooter, IdentityBand, PageTabs } from "@/ui";
import { invalidateAfterReceipt, queryKeys, todayApi, todayQueries } from "@/query";
import "./today-surface.css";

const groupLabel: Record<MessageGroup, string> = { decision: "判断", digest: "摘要", workflow: "工作", infra: "基础设施", cost: "成本" };
const severityLabel = { critical: "紧急", high: "重要", info: "信息", ok: "正常" } as const;

function todayHref(route: RouteSnapshot, patch: Record<string, string>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(route.params)) if (value && ["today_view", "f", "act", "mode", "msg"].includes(key)) params.set(key, value);
  for (const [key, value] of Object.entries(patch)) {
    if (value) params.set(key, value);
    else params.delete(key);
  }
  const query = params.toString();
  return query ? `/?${query}` : "/";
}

function Loading() { return <section className="oc-m6-today-state" aria-busy="true"><span>TODAY</span><h1>正在恢复今日判断</h1><p>先读取方向、消息和分诊状态。</p></section>; }
function Failure({ error, retry }: { readonly error: unknown; readonly retry: () => void }) { return <section className="oc-m6-today-state" role="alert"><span>SOURCE FAILURE</span><h1>今日事实没有到达</h1><p>{error instanceof Error ? error.message : "连接失败"}</p><button type="button" onClick={retry}>重新读取</button></section>; }

function MessageDetail({ message, mark, busy, marked }: { readonly message: MessageItem | undefined; readonly mark: (state: "done" | "snoozed" | "restore") => void; readonly busy: boolean; readonly marked: "done" | "snoozed" | undefined }) {
  if (!message) return <aside className="oc-m6-message-detail"><span>ATTENTION OBJECT</span><h2>选择一条需要判断的事项</h2><p>这里显示原因、证据、行动入口与完成标准。</p></aside>;
  return <aside className="oc-m6-message-detail" data-severity={message.severity}><span>{severityLabel[message.severity]} · {groupLabel[message.group]}</span><h2>{message.summary}</h2>
    {message.guide ? <section><strong>到了做什么</strong><p>{message.guide}</p></section> : null}
    <dl><div><dt>来源</dt><dd>{message.origin?.label ?? message.origin?.slug ?? "跨域组合"}</dd></div><div><dt>证据</dt><dd><a href={message.evidence_ref.href}>{message.evidence_ref.label}</a></dd></div></dl>
    {message.resolution === "source" ? <p>这项工作必须在原位置解决；事实恢复后会自动从这里消失。</p> : null}
    <div className="oc-m6-message-actions">{message.action_ref ? <a href={message.action_ref.href}>进入行动位置</a> : null}
      {marked ? <button type="button" disabled={busy} onClick={() => mark("restore")}>撤销{marked === "done" ? "完成" : "稍后"}</button> : <>{message.resolution !== "source" ? <button type="button" disabled={busy} onClick={() => mark("done")}>完成判断</button> : null}<button type="button" disabled={busy} onClick={() => mark("snoozed")}>稍后处理</button></>}</div>
  </aside>;
}

export function M6TodaySurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const overview = useQuery(todayQueries.overview()); const triage = useQuery(todayQueries.triage());
  const [showClosed, setShowClosed] = useState(false);
  const mutation = useMutation({ mutationFn: ({ id, state }: { id: string; state: "done" | "snoozed" | "restore" }) => state === "restore" ? todayApi.restore(id) : todayApi.mark(id, state),
    onSuccess: () => invalidateAfterReceipt([queryKeys.today.triage(), queryKeys.today.overview()]) });
  if (overview.isPending || triage.isPending) return <Loading />;
  if (overview.isError || triage.isError) return <Failure error={overview.error ?? triage.error} retry={() => { void overview.refetch(); void triage.refetch(); }} />;
  const view = route.params.today_view ?? "attention";
  const group = route.params.f ?? "all"; const actionableOnly = route.params.act === "actionable";
  const viewMessages = overview.data.messages.filter((message) => view === "updates"
    ? message.group !== "decision" && !message.action_ref
    : Boolean(message.action_ref) || message.group === "decision" || message.severity === "critical" || message.severity === "high");
  const rows = viewMessages.filter((message) => { const mark = triage.data.marks[message.id]; const closed = Boolean(mark && !(message.resolution === "source" && mark.state === "done")); return (group === "all" || message.group === group)
    && (!actionableOnly || Boolean(message.action_ref)) && (showClosed || !closed); });
  const selected = route.params.msg
    ? overview.data.messages.find((message) => message.id === route.params.msg)
    : undefined;
  const selectedMark = selected ? triage.data.marks[selected.id]?.state : undefined;
  const marked = selected?.resolution === "source" && selectedMark === "done" ? undefined : selectedMark;
  const unhealthySources = Object.values(overview.data.sources).filter((source) => !source.ok).length;
  const unavailableLabels = Object.entries(overview.data.sources)
    .filter(([, source]) => !source.ok)
    .map(([name]) => name === "automation" ? "自动执行" : name === "tasks" ? "Task 看板" : name);
  const detail = <MessageDetail message={selected} marked={marked} busy={mutation.isPending} mark={(state) => selected && mutation.mutate({ id: selected.id, state })} />;
  const tabs = <PageTabs label="今日工作视角" current={view} onNavigate={onNavigate} items={[
    { id: "attention", label: "待我处理", href: todayHref(route, { today_view: "", f: "", act: "", msg: "" }) },
    { id: "updates", label: "状态更新", href: todayHref(route, { today_view: "updates", f: "", act: "", msg: "" }) },
    { id: "direction", label: "今日方向", href: todayHref(route, { today_view: "direction", f: "", act: "", msg: "" }) },
  ]} />;
  if (view === "direction") return <F1AttentionWorklist label="今日方向" state={unhealthySources ? "partial" : "normal"} route={{ canonicalHref: todayHref(route, {}), restorationKey: "today-title" }}
    identity={<IdentityBand eyebrow="Today · Direction" title="今日方向" meta={<span>从长期领域落到本周，再收敛到今天</span>} />}
    tertiaryNavigation={tabs}
    primary={<article className="oc-m6-direction" id="today-title" tabIndex={-1}><section className="oc-m6-direction__mainline"><span>MAINLINE / 今日主线</span><h2>{overview.data.focus.mainline || "权威中尚未声明今日主线"}</h2><p>今天新增的行动应能解释它如何推进这条主线。</p></section><div className="oc-m6-direction__columns"><section><span>WEEKLY LANDINGS</span><h3>本周落点</h3>{overview.data.focus.weekly.length ? <ol>{overview.data.focus.weekly.map((item) => <li key={item}>{item}</li>)}</ol> : <p>本周落点尚未声明。</p>}</section><section data-tone="boundary"><span>NOT DOING</span><h3>明确不做</h3>{overview.data.focus.notdoing.length ? <ul>{overview.data.focus.notdoing.map((item) => <li key={item}>{item}</li>)}</ul> : <p>尚未声明停止边界。</p>}</section></div></article>}
    detail={<aside className="oc-m6-direction-trace"><span>DIRECTION TRACE</span><h2>方向来源</h2><dl><div><dt>主线</dt><dd>{overview.data.focus.mainline_ref ?? "Focus authority"}</dd></div><div><dt>本周目标</dt><dd>{overview.data.focus.weekly_refs?.length ?? overview.data.focus.weekly.length}</dd></div><div><dt>来源完整度</dt><dd>{Object.keys(overview.data.sources).length - unhealthySources}/{Object.keys(overview.data.sources).length}</dd></div></dl></aside>}
    evidence={<EvidenceFooter observedAt={overview.data.assembled_at} items={[{ label: "Truth", value: "Focus authority" }, { label: "Boundary", value: `${overview.data.focus.notdoing.length} explicit` }]} />} />;
  return <F1AttentionWorklist label="今日注意力" state={unhealthySources ? "partial" : "normal"} route={{ canonicalHref: todayHref(route, {}), detailParam: "msg", selectionActive: Boolean(route.params.msg), restorationKey: "today-title" }}
    identity={<IdentityBand eyebrow={view === "updates" ? "Today · Updates" : "Today · Attention"} title={view === "updates" ? "状态更新" : "待我处理"}
      meta={<span>{view === "updates" ? "只读变化与事实摘要" : `本周 ${overview.data.focus.weekly.length} 个落点 · 明确不做 ${overview.data.focus.notdoing.length} 项`}</span>} />}
    tertiaryNavigation={tabs}
    toolbar={<div className="oc-m6-today-toolbar"><label>类型<select value={group} onChange={(event) => onNavigate(todayHref(route, { f: event.target.value }))}><option value="all">全部</option>{Object.entries(groupLabel).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      {view === "attention" ? <label><input type="checkbox" checked={actionableOnly} onChange={(event) => onNavigate(todayHref(route, { act: event.target.checked ? "actionable" : "" }))} />仅可行动</label> : null}
      <label><input type="checkbox" checked={showClosed} onChange={(event) => setShowClosed(event.target.checked)} />显示已处理</label><button type="button" onClick={() => void overview.refetch()}>刷新</button></div>}
    primary={<div className="oc-m6-attention-list" id="today-title" tabIndex={-1}>{unavailableLabels.length ? <p className="oc-m6-source-warning" role="status">{unavailableLabels.join("、")}来源当前不可达；相关待办数量未知，不会显示为“没有待办”。</p> : null}{!rows.length ? <p className="oc-m6-today-empty">当前筛选下没有待处理事项。</p> : rows.map((message, index) => <button key={message.id} type="button" data-severity={message.severity} aria-current={selected?.id === message.id || undefined} onClick={() => onNavigate(todayHref(route, { msg: message.id }))}>
      <span>{String(index + 1).padStart(2, "0")}</span><div><small>{severityLabel[message.severity]} · {groupLabel[message.group]}</small><strong>{message.summary}</strong><p>{message.guide ?? message.origin?.label ?? "打开查看证据与下一步"}</p></div><em>{triage.data.marks[message.id]?.state ?? (message.action_ref ? "ACTION" : "READ")}</em></button>)}</div>}
    detail={detail}
    evidence={<EvidenceFooter observedAt={overview.data.assembled_at} items={[{ label: "Triage revision", value: triage.data.revision }, { label: "Sources", value: `${Object.keys(overview.data.sources).length - unhealthySources}/${Object.keys(overview.data.sources).length} available` }]} />} />;
}
