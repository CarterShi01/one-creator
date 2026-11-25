import { useState } from "react";
import type { Answerable } from "@oc/contract/automation";
import { hubApi, invalidateAfterReceipt, queryKeys } from "@/query";
import { useOperationMutation as useMutation } from "@/query/operation-mutation";

/** A tool kind as an Agent Client Protocol tool call reports it, in a verb a person reads. */
const TOOL_VERB: Readonly<Record<string, string>> = {
  execute: "运行", edit: "修改", delete: "删除", move: "移动", read: "读取", search: "搜索",
  fetch: "访问", think: "思考", other: "做",
};

/** "Codex 想运行" — who asks, and what kind of thing it wants to do. */
export function permissionAsk(answer: Extract<Answerable, { kind: "question" | "permission" }>): string {
  const who = answer.holder || answer.agent || "Agent";
  if (answer.kind === "question") return `${who} 问`;
  return `${who} 想${TOOL_VERB[answer.tool?.kind ?? "other"] ?? TOOL_VERB.other}`;
}

/**
 * Answer a waiting thing in one click, right where it is listed: an Agent's
 * permission request (允许一次 / 这个任务里始终允许 / 拒绝), its question (its
 * options, or a written answer), or a due "ask me first" schedule (现在做 /
 * 这次跳过). Nothing here shows the Agent's session.
 */
export function AnswerButtons({ answer, compact = false }: { readonly answer: Answerable; readonly compact?: boolean }) {
  const [writing, setWriting] = useState(false);
  const [text, setText] = useState("");
  const refresh = () => invalidateAfterReceipt([queryKeys.hub.all, queryKeys.agent.all, queryKeys.message.all]);
  const send = useMutation({
    mutationFn: async (choice: string) => {
      if (answer.kind === "schedule") return hubApi.answerSchedule(answer.schedule_id, answer.slot, choice === "run");
      return hubApi.answerQuestion(answer.task_id, choice, answer.question_id, answer.project);
    },
    onSuccess: async () => { setWriting(false); setText(""); await refresh(); },
  });
  const busy = send.isPending;
  const stop = (event: { stopPropagation: () => void }) => event.stopPropagation();
  return <div className="oc-hub-answer" data-kind={answer.kind} data-compact={compact || undefined} onClick={stop} onKeyDown={stop}>
    {answer.kind === "permission" && answer.tool ? <p className="oc-hub-answer__tool"><span>{permissionAsk(answer)}</span><code>{answer.tool.title}</code></p> : null}
    <div className="oc-hub-answer__buttons">
      {answer.options.map((option, index) => <button key={option.id} type="button" disabled={busy}
        data-variant={index === 0 ? "primary" : option.id === "reject" ? "danger" : undefined}
        onClick={() => send.mutate(option.id)}>{option.label}</button>)}
      {answer.kind === "question" && !writing ? <button type="button" disabled={busy} onClick={() => setWriting(true)}>写回答…</button> : null}
    </div>
    {writing ? <form className="oc-hub-answer__write" onSubmit={(event) => { event.preventDefault(); if (text.trim()) send.mutate(text.trim()); }}>
      <input aria-label="你的回答" value={text} maxLength={4000} autoFocus onChange={(event) => setText(event.target.value)} />
      <button type="submit" data-variant="primary" disabled={busy || !text.trim()}>{busy ? "正在发送…" : "发送"}</button>
      <button type="button" data-variant="quiet" onClick={() => setWriting(false)}>取消</button>
    </form> : null}
    {send.isError ? <p role="alert">没有送达，请再试一次。</p> : null}
  </div>;
}
