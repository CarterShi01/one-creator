import { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import type { RouteSnapshot } from "@cockpit/frontend-core";
import type { MessageItem, MessageGroup } from "@oc/contract/cockpit";
import { F1AttentionWorklist } from "@/floorplans";
import { EvidenceFooter, IdentityJudgementBand } from "@/ui";
import { invalidateAfterReceipt, queryKeys, todayApi, todayQueries } from "@/query";
import "./today-surface.css";

const groupLabel: Record<MessageGroup, string> = { decision: "判断", digest: "摘要", workflow: "工作", infra: "基础设施", cost: "成本" };
const severityLabel = { critical: "紧急", high: "重要", info: "信息", ok: "正常" } as const;

function todayHref(route: RouteSnapshot, patch: Record<string, string>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(route.params)) if (value && ["f", "act", "mode", "msg"].includes(key)) params.set(key, value);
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
    <div className="oc-m6-message-actions">{message.action_ref ? <a href={message.action_ref.href}>进入行动位置</a> : null}
      {marked ? <button type="button" disabled={busy} onClick={() => mark("restore")}>撤销{marked === "done" ? "完成" : "稍后"}</button> : <><button type="button" disabled={busy} onClick={() => mark("done")}>完成判断</button><button type="button" disabled={busy} onClick={() => mark("snoozed")}>稍后处理</button></>}</div>
  </aside>;
}

export function M6TodaySurface({ route, onNavigate }: { readonly route: RouteSnapshot; readonly onNavigate: (href: string) => void }) {
  const overview = useQuery(todayQueries.overview()); const triage = useQuery(todayQueries.triage());
  const [showClosed, setShowClosed] = useState(false);
  const mutation = useMutation({ mutationFn: ({ id, state }: { id: string; state: "done" | "snoozed" | "restore" }) => state === "restore" ? todayApi.restore(id) : todayApi.mark(id, state),
    onSuccess: () => invalidateAfterReceipt([queryKeys.today.triage(), queryKeys.today.overview()]) });
  if (overview.isPending || triage.isPending) return <Loading />;
  if (overview.isError || triage.isError) return <Failure error={overview.error ?? triage.error} retry={() => { void overview.refetch(); void triage.refetch(); }} />;
  const group = route.params.f ?? "all"; const actionableOnly = route.params.act === "actionable";
  const rows = overview.data.messages.filter((message) => (group === "all" || message.group === group)
    && (!actionableOnly || Boolean(message.action_ref)) && (showClosed || !triage.data.marks[message.id]));
  const selected = overview.data.messages.find((message) => message.id === route.params.msg) ?? rows[0];
  const marked = selected ? triage.data.marks[selected.id]?.state : undefined;
  const unhealthySources = Object.values(overview.data.sources).filter((source) => !source.ok).length;
  const detail = <MessageDetail message={selected} marked={marked} busy={mutation.isPending} mark={(state) => selected && mutation.mutate({ id: selected.id, state })} />;
  return <F1AttentionWorklist label="今日注意力" state={unhealthySources ? "partial" : "normal"} route={{ canonicalHref: todayHref(route, {}), detailParam: "msg", restorationKey: "today-title" }}
    identity={<IdentityJudgementBand eyebrow="Today · Attention" title={overview.data.focus.mainline || "今天先决定什么"}
      meta={<span>本周 {overview.data.focus.weekly.length} 个落点 · 明确不做 {overview.data.focus.notdoing.length} 项</span>}
      judgement={<><strong>{rows.length ? `${rows.length} 条事项等待判断` : "当前队列已清"}</strong><p>{unhealthySources ? `${unhealthySources} 个来源不可用；可见事实仍可继续处理。` : "来源组合完整。"}</p></>} />}
    toolbar={<div className="oc-m6-today-toolbar"><label>类型<select value={group} onChange={(event) => onNavigate(todayHref(route, { f: event.target.value }))}><option value="all">全部</option>{Object.entries(groupLabel).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
      <label><input type="checkbox" checked={actionableOnly} onChange={(event) => onNavigate(todayHref(route, { act: event.target.checked ? "actionable" : "" }))} />仅可行动</label>
      <label><input type="checkbox" checked={showClosed} onChange={(event) => setShowClosed(event.target.checked)} />显示已处理</label><button type="button" onClick={() => void overview.refetch()}>刷新</button></div>}
    primary={<div className="oc-m6-attention-list" id="today-title" tabIndex={-1}>{!rows.length ? <p className="oc-m6-today-empty">当前筛选下没有待处理事项。</p> : rows.map((message, index) => <button key={message.id} type="button" data-severity={message.severity} aria-current={selected?.id === message.id || undefined} onClick={() => onNavigate(todayHref(route, { msg: message.id }))}>
      <span>{String(index + 1).padStart(2, "0")}</span><div><small>{severityLabel[message.severity]} · {groupLabel[message.group]}</small><strong>{message.summary}</strong><p>{message.guide ?? message.origin?.label ?? "打开查看证据与下一步"}</p></div><em>{triage.data.marks[message.id]?.state ?? (message.action_ref ? "ACTION" : "READ")}</em></button>)}<div className="oc-m6-mobile-message">{detail}</div></div>}
    detail={detail}
    evidence={<EvidenceFooter observedAt={overview.data.assembled_at} items={[{ label: "Triage revision", value: triage.data.revision }, { label: "Sources", value: `${Object.keys(overview.data.sources).length - unhealthySources}/${Object.keys(overview.data.sources).length} available` }]} />} />;
}
