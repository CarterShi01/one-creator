import { useMutation, useQuery } from "@tanstack/react-query";
import type { MessageView } from "@oc/contract/message";
import { invalidateAfterReceipt, messageApi, messageQueries, queryKeys } from "@/query";
import { NotificationSetup } from "@/surfaces/today/notification-setup";
import { messageExecutionHref } from "@/surfaces/today/message-execution";
import { useMobileContext } from "./mobile-context";

function actionable(view: MessageView): boolean { return view.message.kind === "action_required"; }

export function MobileMessagesSurface({ onChat }: { readonly onChat: () => void }) {
  const inbox = useQuery(messageQueries.list("open"));
  const mutation = useMutation({
    mutationFn: ({ view, operation }: { readonly view: MessageView; readonly operation: "read" | "snooze" | "acknowledge" }) => {
      const revision = view.disposition?.revision ?? 0;
      if (operation === "read") return messageApi.read(view.message.message_id, revision);
      if (operation === "acknowledge") return messageApi.acknowledge(view.message.message_id, revision);
      return messageApi.snooze(view.message.message_id, revision, new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString());
    },
    onSuccess: () => invalidateAfterReceipt([queryKeys.message.all]),
  });
  const { setPending } = useMobileContext();
  if (inbox.isPending) return <section className="oc-mobile-next__state" aria-busy="true"><span>MESSAGES</span><h1>正在恢复消息</h1></section>;
  if (inbox.isError) return <section className="oc-mobile-next__state" role="alert"><span>SOURCE</span><h1>消息暂时不可达</h1><button type="button" onClick={() => void inbox.refetch()}>重新读取</button></section>;
  const messages = inbox.data.messages.filter(actionable);
  return <section className="oc-mobile-next__surface" aria-label="消息">
    <header className="oc-mobile-next__heading"><span>INBOX / NOW</span><h1>消息</h1><p>只留下现在值得你开口处理的事。</p></header>
    <NotificationSetup targetPath="/m" />
    {!messages.length ? <div className="oc-mobile-next__empty"><strong>当前没有需要你处理的消息</strong><p>新的阻塞、重要事项和需要判断的消息会出现在这里。</p></div> : <div className="oc-mobile-next__message-list">{messages.map((view) => { const { message } = view; const executionHref = messageExecutionHref(message); return <article key={message.message_id} data-severity={message.priority}>
      <header><span>{message.priority.toUpperCase()}</span><small>{message.producer_id}</small></header>
      <h2>{message.summary}</h2>
      <p>{message.instruction || "带着这条消息问 OC 下一步该怎么处理。"}</p>
      <footer>{executionHref ? <a href={executionHref}>进入执行现场</a> : null}<button type="button" onClick={() => { setPending({ ref: message.ref, kind: "message", label: message.summary }); onChat(); }}>去聊天</button>
        {view.effective_disposition === "unread" ? <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate({ view, operation: "read" })}>标记已读</button> : null}
        {message.completion_policy === "acknowledge" ? <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate({ view, operation: "acknowledge" })}>确认完成</button> : null}
        <button type="button" disabled={mutation.isPending} onClick={() => mutation.mutate({ view, operation: "snooze" })}>两小时后提醒</button></footer>
    </article>; })}</div>}
    {mutation.isError ? <p role="alert">消息状态未更新，请重试。</p> : null}
  </section>;
}
