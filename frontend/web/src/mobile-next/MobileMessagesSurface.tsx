import { useMutation, useQuery } from "@tanstack/react-query";
import type { MessagePriority, MessageView } from "@oc/contract/message";
import { invalidateAfterReceipt, messageApi, messageQueries, queryKeys } from "@/query";
import { NotificationSetup } from "@/surfaces/today/notification-setup";
import { messageTaskLink } from "@/surfaces/today/message-task";
import { relativeTime } from "./mobile-time";

function actionable(view: MessageView): boolean { return view.message.kind === "action_required"; }

const priorityLabel: Readonly<Record<MessagePriority, string>> = { urgent: "紧急", high: "重要", normal: "待处理", low: "不急" };
const priorityRank: Readonly<Record<MessagePriority, number>> = { urgent: 0, high: 1, normal: 2, low: 3 };

type Operation = "read" | "snooze" | "acknowledge";

export function MobileMessagesSurface() {
  const inbox = useQuery(messageQueries.list("open"));
  const mutation = useMutation({
    mutationFn: ({ view, operation }: { readonly view: MessageView; readonly operation: Operation }) => {
      const revision = view.disposition?.revision ?? 0;
      if (operation === "read") return messageApi.read(view.message.message_id, revision);
      if (operation === "acknowledge") return messageApi.acknowledge(view.message.message_id, revision);
      return messageApi.snooze(view.message.message_id, revision, new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString());
    },
    onSuccess: () => invalidateAfterReceipt([queryKeys.message.all]),
  });
  if (inbox.isPending) return <section className="oc-mobile-next__state" aria-busy="true"><h1>正在读取消息…</h1></section>;
  if (inbox.isError) return <section className="oc-mobile-next__state" role="alert"><h1>消息暂时读取不到</h1><p>检查网络后重试。</p><button type="button" onClick={() => void inbox.refetch()}>重新读取</button></section>;
  const messages = inbox.data.messages.filter(actionable)
    .sort((left, right) => priorityRank[left.message.priority] - priorityRank[right.message.priority]);
  return <section className="oc-mobile-next__surface" aria-label="消息">
    <header className="oc-mobile-next__heading"><h1>消息</h1><p>{messages.length ? `${messages.length} 件事需要你处理` : "只留下需要你处理的事。"}</p></header>
    {!messages.length ? <div className="oc-mobile-next__empty">
      <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="m8 12.5 2.8 2.8L16.2 9.5" /></svg>
      <strong>现在没有需要你处理的事</strong><p>有阻塞、重要事项或需要你判断的问题时，会出现在这里。</p>
    </div> : <div className="oc-mobile-next__list">{messages.map((view) => {
      const { message } = view;
      const taskLink = messageTaskLink(message);
      const canAcknowledge = message.completion_policy === "acknowledge";
      const unread = view.effective_disposition === "unread";
      const act = (operation: Operation) => mutation.mutate({ view, operation });
      return <article key={message.message_id} data-priority={message.priority} data-unread={unread || undefined}>
        <header><span>{priorityLabel[message.priority]}</span><time dateTime={message.received_at}>{relativeTime(message.received_at)}</time></header>
        <h2>{message.summary}</h2>
        {message.instruction ? <p>{message.instruction}</p> : null}
        <footer>
          {taskLink ? <a className="oc-mobile-next__primary" href={taskLink.href}>{taskLink.label === "查看 Task" ? "查看任务" : taskLink.label}</a>
            : canAcknowledge ? <button type="button" className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => act("acknowledge")}>确认完成</button>
            : unread ? <button type="button" className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => act("read")}>标记已读</button> : null}
          {taskLink && canAcknowledge ? <button type="button" disabled={mutation.isPending} onClick={() => act("acknowledge")}>确认完成</button> : null}
          {(taskLink || canAcknowledge) && unread ? <button type="button" disabled={mutation.isPending} onClick={() => act("read")}>标记已读</button> : null}
          <button type="button" disabled={mutation.isPending} onClick={() => act("snooze")}>两小时后提醒</button>
        </footer>
      </article>;
    })}</div>}
    {mutation.isError ? <p className="oc-mobile-next__warning" role="alert">消息状态没有更新，请重试。</p> : null}
    <NotificationSetup targetPath="/m" />
  </section>;
}
