import { useEffect, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import type { LeaseControlAction } from "@oc/contract/work-dispatch";
import { useOperationMutation } from "@/query/operation-mutation";
import { invalidateAfterReceipt, instantLabel, leaseStateLabel, taskProjectLabel, workApi, workQueries } from "@/query";
import { mobileHref, navigateMobileHref } from "./mobile-router";
import { fallbackPoll } from "@/query/resource-changes";
import { MobileProjectContext } from "./MobileProjectContext";

type Action = { readonly kind: "answer"; readonly text: string; readonly question: string }
  | { readonly kind: "control"; readonly action: LeaseControlAction; readonly note: string; readonly revision: number }
  | { readonly kind: "complete"; readonly revision: string };
const statusNames: Readonly<Record<string, string>> = { todo: "待办", ready: "就绪", running: "进行中", blocked: "阻塞", done: "完成", archived: "归档" };
const documents: Readonly<Record<string, string>> = { "spec.md": "事项说明", "brief.md": "任务约定", "inherited.md": "上游交接", "notes.md": "续做笔记", "findings.md": "执行发现", "acceptance.md": "验收证据" };
const events: Readonly<Record<string, string>> = { claimed: "领取", progress: "进展", asked: "提问", answered: "回答", control: "指令", control_acked: "已收到指令", rejected: "提交退回", submitted: "提交", released: "交还", expired: "过期", revoked: "停止" };

export function MobileTaskDetail({ id }: { readonly id: string }) {
  const task = useQuery(workQueries.task(id)), execution = useQuery({ ...workQueries.lease(id),
    refetchInterval: (query) => query.state.data?.lease && ["active", "waiting_human"].includes(query.state.data.lease.state) ? fallbackPoll(10_000) : false,
  }), context = useQuery(workQueries.context(id));
  const [answer, setAnswer] = useState(""), [note, setNote] = useState(""), [steering, setSteering] = useState(false);
  const [confirmStop, setConfirmStop] = useState(false), [receipt, setReceipt] = useState("");
  const lease = execution.data?.lease;
  const current = lease && ["active", "waiting_human"].includes(lease.state) ? lease : null;
  useEffect(() => { setAnswer(""); }, [current?.question?.id]);
  const mutation = useOperationMutation({
    mutationFn: (action: Action) => action.kind === "answer" ? workApi.answerLease(id, action.text, action.question)
      : action.kind === "complete" ? workApi.mutate({ action: "move", task_id: id, status: "done", expected_revision: action.revision })
        : workApi.controlLease(id, action.action, action.note, action.revision),
    onSuccess: async (_value, action) => {
      setReceipt(action.kind === "answer" ? "回答已保存，等待 Agent 继续。" : action.kind === "complete" ? "已收到任务状态回执。" : "控制指令已保存，执行情况以最新进展为准。");
      setAnswer(""); setNote(""); setSteering(false); setConfirmStop(false);
      await invalidateAfterReceipt([["work"], ["mobile-next"], ["message"], ["today"]]);
    },
  });
  const control = (action: LeaseControlAction) => {
    if (current) mutation.mutate({ kind: "control", action, note: action === "steer" ? note.trim() : "", revision: current.control.revision });
  };
  return <section className="oc-mobile-next__surface" aria-label="任务详情">
    <button type="button" onClick={() => navigateMobileHref(mobileHref("work"))}>← 返回工作</button>
    {task.isPending ? <p role="status">正在读取任务…</p> : task.isError && !task.data
      ? <p role="alert">任务暂时无法读取。<button type="button" onClick={() => void task.refetch()}>重新读取</button></p>
      : task.data ? <>
        <header className="oc-mobile-next__heading"><h1>{task.data.title}</h1><p>{statusNames[task.data.status] ?? "状态待确认"} · {taskProjectLabel(task.data.project)}</p></header>
        <p>{task.data.description || "没有补充说明。"}</p>
        {task.data.project ? <MobileProjectContext key={task.data.project} project={task.data.project} /> : null}
        {task.data.execution.mode === "manual" && task.data.status !== "done" && task.data.status !== "archived"
          ? <button className="oc-mobile-next__primary" disabled={mutation.isPending} onClick={() => mutation.mutate({ kind: "complete", revision: task.data!.revision })}>标记完成</button>
          : task.data.execution.mode === "automatic" ? <p>这项任务由 Agent 提交执行发现并通过验收后完成，不由手机代为确认。</p> : null}
      </> : null}
    <section className="oc-mobile-next__group" aria-label="执行进展"><h2>执行进展</h2>
      {execution.isPending ? <p role="status">正在读取执行进展…</p> : execution.isError && !execution.data
        ? <p role="alert">执行进展暂时无法读取。<button type="button" onClick={() => void execution.refetch()}>重新读取</button></p>
        : current ? <>
          <p>{leaseStateLabel[current.state]} · {current.holder.label || current.holder.agent}</p>
          <p>{current.last_progress?.summary ?? "还没有进展汇报。"}</p>
          {typeof current.last_progress?.percent === "number" ? <progress aria-label="执行进度" value={current.last_progress.percent} max={100} /> : null}
          {current.question ? <form aria-label="回答 Agent 的问题" onSubmit={(event) => {
            event.preventDefault();
            if (answer.trim()) mutation.mutate({ kind: "answer", text: answer.trim(), question: current.question!.id });
          }}>
            <h3>Agent 在等你回答</h3><p>{current.question.text}</p>
            <div className="oc-mobile-next__actions">{current.question.options.map((option) => <button key={option} type="button" disabled={mutation.isPending} onClick={() => setAnswer(option)}>{option}</button>)}</div>
            <label>你的回答<textarea rows={4} maxLength={4000} value={answer} disabled={mutation.isPending} onChange={(event) => setAnswer(event.target.value)} /></label>
            <button type="submit" className="oc-mobile-next__primary" disabled={mutation.isPending || !answer.trim()}>{mutation.isPending ? "正在保存…" : "发送回答"}</button>
          </form> : null}
          <div className="oc-mobile-next__actions">
            <button disabled={mutation.isPending} onClick={() => control(current.control.desired === "pause" ? "resume" : "pause")}>{current.control.desired === "pause" ? "继续" : "暂停"}</button>
            <button disabled={mutation.isPending} onClick={() => setSteering((value) => !value)}>改方向</button>
            <button disabled={mutation.isPending} onClick={() => setConfirmStop(true)}>停止</button>
          </div>
          {steering ? <form onSubmit={(event) => { event.preventDefault(); if (note.trim()) control("steer"); }}>
            <label>新的方向<textarea maxLength={1000} rows={3} value={note} onChange={(event) => setNote(event.target.value)} /></label>
            <button disabled={mutation.isPending || !note.trim()}>发送方向</button><button type="button" onClick={() => setSteering(false)}>取消</button>
          </form> : null}
          {confirmStop ? <section aria-label="确认停止执行"><h3>停止这次执行？</h3><p>租约会结束，任务转为阻塞；Agent 按已有控制协议停下。不会删除项目或执行证据。</p>
            <button type="button" disabled={mutation.isPending} onClick={() => control("stop")}>确认停止</button><button type="button" disabled={mutation.isPending} onClick={() => setConfirmStop(false)}>取消</button>
          </section> : null}
        </> : <p>当前没有 Agent 持有这项任务。</p>}
      {execution.data?.timeline.length ? <ol>{execution.data.timeline.slice(-20).map((event) => <li key={event.event_id}>
        <strong>{events[event.kind] ?? "执行记录"}</strong><p>{event.summary}</p><small>{instantLabel(event.created_at)}</small>
      </li>)}</ol> : null}
    </section>
    <section className="oc-mobile-next__group" aria-label="任务材料和证据"><h2>材料和证据</h2>
      {context.isPending ? <p role="status">正在读取材料…</p> : context.isError && !context.data ? <p role="alert">材料暂时无法读取。<button onClick={() => void context.refetch()}>重新读取</button></p>
        : context.data?.documents.filter((document) => document.present).map((document) => <details key={document.name}>
          <summary>{documents[document.name] ?? document.name}</summary><pre>{document.content}</pre>
          {document.truncated ? <p role="status">内容已按读取上限截断。</p> : null}
        </details>)}
    </section>
    {receipt ? <p role="status">{receipt}</p> : null}
    {mutation.isError ? <p className="oc-mobile-next__warning" role="alert">{mutation.error instanceof Error ? mutation.error.message : "操作没有保存，请重试。"}</p> : null}
  </section>;
}
