import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";
import { messageDispositionMutation } from "@/query/message.mutations";
import type { MessagePriority } from "@oc/contract/message";
import type { Answerable } from "@oc/contract/automation";
import { hubApi, hubQueries, invalidateAfterReceipt, queryKeys } from "@/query";
import { messageTaskLink } from "@/query/message-navigation";
import { MobileNotifications } from "./MobileNotifications";
import { mobileTaskHref, navigateMobileHref } from "./mobile-router";
import { relativeTime } from "./mobile-time";

const priorityLabel: Readonly<Record<MessagePriority, string>> = { urgent: "紧急", high: "重要", normal: "待处理", low: "不急" };
const priorityRank: Readonly<Record<MessagePriority, number>> = { urgent: 0, high: 1, normal: 2, low: 3 };

type Operation = "read" | "snooze" | "acknowledge";

/** The same one-tap answers as the desktop list: a permission, a question, or a due schedule. */
function MobileAnswer({ answer }: { readonly answer: Answerable }) {
  const [writing, setWriting] = useState(false);
  const [text, setText] = useState("");
  const send = useMutation({
    mutationFn: (choice: string): Promise<unknown> => answer.kind === "schedule"
      ? hubApi.answerSchedule(answer.schedule_id, answer.slot, choice === "run")
      : hubApi.answerQuestion(answer.task_id, choice, answer.question_id, answer.project),
    onSuccess: () => invalidateAfterReceipt([queryKeys.hub.all, queryKeys.agent.all, queryKeys.message.all]),
  });
  return <div className="oc-mobile-next__answer" data-kind={answer.kind}>
    {answer.kind === "permission" && answer.tool ? <p><span>{answer.holder || answer.agent} 想做：</span><code>{answer.tool.title}</code></p> : null}
    <div>
      {answer.options.map((option, index) => <button key={option.id} type="button"
        className={index === 0 ? "oc-mobile-next__primary" : undefined} disabled={send.isPending}
        onClick={() => send.mutate(option.id)}>{option.label}</button>)}
      {answer.kind === "question" && !writing ? <button type="button" disabled={send.isPending} onClick={() => setWriting(true)}>写回答…</button> : null}
    </div>
    {writing ? <form onSubmit={(event) => { event.preventDefault(); if (text.trim()) send.mutate(text.trim()); }}>
      <input aria-label="你的回答" value={text} maxLength={4000} onChange={(event) => setText(event.target.value)} />
      <button type="submit" className="oc-mobile-next__primary" disabled={send.isPending || !text.trim()}>发送</button>
    </form> : null}
    {send.isError ? <p role="alert">没有送达，请再试一次。</p> : null}
  </div>;
}

/**
 * The phone's home: what waits for the person, the same list the desktop bell
 * shows. Things the router or a worker Agent is still handling are not here.
 */
export function MobileMessagesSurface() {
  const inbox = useQuery(hubQueries.attention());
  const mutation = useMutation({
    ...messageDispositionMutation(),
    onSuccess: () => invalidateAfterReceipt([queryKeys.hub.all, queryKeys.message.all]),
  });
  if (inbox.isPending) return <section className="oc-mobile-next__state" aria-busy="true"><h1>正在读取等你处理的事…</h1></section>;
  if ((inbox.isError && inbox.data === undefined)) return <section className="oc-mobile-next__state" role="alert"><h1>暂时读取不到</h1><p>检查网络后重试。</p><button type="button" onClick={() => void inbox.refetch()}>重新读取</button></section>;
  const messages = [...inbox.data.items]
    .sort((left, right) => priorityRank[left.message.priority] - priorityRank[right.message.priority]);
  return <section className="oc-mobile-next__surface" aria-label="等你处理">
    <header className="oc-mobile-next__heading"><h1>等你</h1><p>{inbox.data.waiting ? `${inbox.data.waiting} 件事等你处理` : "这里只留下需要你处理的事。"}</p></header>
    {!messages.length ? <div className="oc-mobile-next__empty">
      <svg aria-hidden="true" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9" /><path d="m8 12.5 2.8 2.8L16.2 9.5" /></svg>
      <strong>现在没有需要你处理的事</strong><p>有阻塞、重要事项或需要你判断的问题时，会出现在这里。</p>
    </div> : <div className="oc-mobile-next__list">{messages.map((view) => {
      const { message } = view;
      const taskLink = messageTaskLink(message, mobileTaskHref);
      const canAcknowledge = message.completion_policy === "acknowledge";
      const unread = view.effective_disposition === "unread";
      const act = (operation: Operation) => mutation.mutate({ view, operation });
      return <article key={message.message_id} data-priority={message.priority} data-unread={unread || undefined}>
        <header><span>{view.type.name} · {priorityLabel[message.priority]}</span><time dateTime={message.received_at}>{relativeTime(message.received_at)}</time></header>
        <h2>{message.summary}</h2>
        {message.instruction && !view.answer ? <p>{message.instruction}</p> : null}
        {view.answer ? <MobileAnswer answer={view.answer} /> : null}
        <footer>
          {taskLink ? <a className="oc-mobile-next__primary" href={taskLink.href} onClick={(event) => {
            if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
            event.preventDefault(); navigateMobileHref(taskLink.href);
          }}>{taskLink.label === "查看 Task" ? "查看任务" : taskLink.label}</a>
            : canAcknowledge ? <button type="button" className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => act("acknowledge")}>确认完成</button>
            : unread ? <button type="button" className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => act("read")}>标记已读</button> : null}
          {taskLink && canAcknowledge ? <button type="button" disabled={mutation.isPending} onClick={() => act("acknowledge")}>确认完成</button> : null}
          {(taskLink || canAcknowledge) && unread ? <button type="button" disabled={mutation.isPending} onClick={() => act("read")}>标记已读</button> : null}
          <button type="button" disabled={mutation.isPending} onClick={() => act("snooze")}>两小时后提醒</button>
        </footer>
      </article>;
    })}</div>}
    {mutation.isError ? <p className="oc-mobile-next__warning" role="alert">消息状态没有更新，请重试。</p> : null}
    <MobileNotifications />
  </section>;
}
