import { useQuery } from "@tanstack/react-query";
import type { MessageItem } from "@oc/contract/cockpit";
import { todayQueries } from "@/query";
import { useMobileContext } from "./mobile-context";
import { prepareCompatibilityReturn } from "./mobile-compat";

function actionable(message: MessageItem): boolean {
  return message.mode === "action_required" || message.blocking === true || message.severity === "critical" || message.severity === "high" || Boolean(message.action_ref);
}

function messageRef(message: MessageItem): string {
  return `message://founder-signal/${message.id.replace(/[^A-Za-z0-9_.:-]/g, "-").slice(0, 128)}`;
}

export function MobileMessagesSurface({ onChat }: { readonly onChat: () => void }) {
  const overview = useQuery(todayQueries.overview());
  const { setPending, scope } = useMobileContext();
  if (overview.isPending) return <section className="oc-mobile-next__state" aria-busy="true"><span>MESSAGES</span><h1>正在恢复消息</h1></section>;
  if (overview.isError) return <section className="oc-mobile-next__state" role="alert"><span>SOURCE</span><h1>消息暂时不可达</h1><button type="button" onClick={() => void overview.refetch()}>重新读取</button></section>;
  const unavailable = Object.entries(overview.data.sources).filter(([, source]) => !source.ok).map(([name]) => name);
  const messages = overview.data.messages.filter(actionable).sort((left, right) => {
    const priority = { critical: 0, high: 1, info: 2, ok: 3 } as const;
    return priority[left.severity] - priority[right.severity];
  });
  return <section className="oc-mobile-next__surface" aria-label="消息">
    <header className="oc-mobile-next__heading"><span>INBOX / NOW</span><h1>消息</h1><p>只留下现在值得你开口处理的事。</p></header>
    {unavailable.length ? <p className="oc-mobile-next__warning" role="status">{unavailable.join("、")}暂时不可达；没有把缺失信号显示为“没有消息”。</p> : null}
    {!messages.length ? <div className="oc-mobile-next__empty"><strong>当前没有需要你处理的消息</strong><p>新的阻塞、重要事项和需要判断的消息会出现在这里。</p></div> : <div className="oc-mobile-next__message-list">{messages.map((message) => <article key={message.id} data-severity={message.severity}>
      <header><span>{message.severity.toUpperCase()}</span><small>{message.origin?.label ?? message.group}</small></header>
      <h2>{message.summary}</h2>
      <p>{message.guide ?? "带着这条消息问 OC 下一步该怎么处理。"}</p>
      <footer><button type="button" onClick={() => { setPending({ ref: messageRef(message), kind: "message", label: message.summary, ...(message.action_ref ? { legacyHref: message.action_ref.href } : {}) }); onChat(); }}>处理这条消息</button>
        {message.action_ref ? <a href={message.action_ref.href} onClick={(event) => { const context = { ref: messageRef(message), kind: "message" as const, label: message.summary, legacyHref: message.action_ref!.href }; setPending(context); const href = prepareCompatibilityReturn(scope, context, message.action_ref!.href, "/m"); if (!href) event.preventDefault(); }}>查看完整页面</a> : null}</footer>
    </article>)}</div>}
  </section>;
}
