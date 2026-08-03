import { useEffect, useRef } from "react";
import type { AuditStatus } from "../../../contract/receipt";
import type { BotRunView } from "../../../contract/bot-run";
import { AnswerProvenance } from "./AnswerProvenance";
import { AuditStatusView } from "./AuditStatus";

/**
 * `authorization: "utterance"` 的页面效果**自动执行,不出确认按钮**(S0-4)。
 *
 * 为什么:`ui.navigate` / `ui.select-object` / `ui.apply-filter` / `ui.reveal-evidence`
 * 四个全是 `utterance` + `effect: "navigate"|"read"` —— 它们就是「带我去 X」。
 * 而此前**所有** effect 都要人点一下「帮我操作」,于是产品里最高频的意图
 * (页面导航)走的是最长的路:一次模型往返 + 一次确认点击。导航本来就可撤销
 * (浏览器后退),给它加确认门是纯摩擦。
 *
 * ⚠️ 只对 `utterance` 成立。`preview` / `authority` 仍然必须人点 ——
 * 那两档的语义就是「模型补了未明确的副作用,冻结这个精确调用交人确认」。
 *
 * 用 ref 记已跑过的 `call_id`:父组件重渲染会让本 effect 再次进入,
 * 重复 observe 等于把同一个 call 回灌两次。
 */
function useAutoRunUtteranceEffect(run: BotRunView | null, execute: () => void): void {
  const done = useRef<Set<string>>(new Set());
  const latest = useRef(execute);
  latest.current = execute;
  useEffect(() => {
    const pending = run?.pending;
    if (!pending || pending.kind !== "effect" || pending.authorization !== "utterance") return;
    const key = pending.call.call_id;
    if (done.current.has(key)) return;
    done.current.add(key);
    latest.current();
  }, [run]);
}

/**
 * 一轮 BotRun 的呈现 —— 浮窗(`ChatRail`)与行动面(`ActionConversation`)共用。
 *
 * 抽出来的理由不是省行数,是**防止两个面对同一个状态机长出两套解释**:
 * `pending.kind === "decision"` 在浮窗里是"确认执行",在行动面里也必须是同一个语义、
 * 同一个按钮闭集。各写一份,迟早一边先漏掉 `canceled`,或者一边把 `receipt` 忘了渲染。
 *
 * 本组件**只渲染,不驱动** —— 驱动(createBotRun / observe / decide)留在各自的面里,
 * 因为两个面的 `surface` 不同(`rail` 零写权限 vs `act` 有出口),那是它们真正的差别。
 */
export function BotTurnBody({
  run,
  error,
  busy,
  onExecuteEffect,
  onDecide,
  onReceiptAudit,
  onAnswerAudit,
}: {
  run: BotRunView | null;
  error?: string;
  busy: boolean;
  onExecuteEffect: () => void;
  onDecide: (decision: "approve" | "reject") => void;
  onReceiptAudit?: (audit: AuditStatus) => void;
  onAnswerAudit?: (audit: AuditStatus) => void;
}) {
  useAutoRunUtteranceEffect(run, onExecuteEffect);
  const autoEffect =
    run?.pending?.kind === "effect" && run.pending.authorization === "utterance";
  return (
    <>
      {!run && !error && (
        <p className="m-0" style={{ color: "var(--muted)" }}>
          正在编译上下文与 Function…
        </p>
      )}
      {error && (
        <p className="m-0" style={{ color: "var(--warn)" }}>
          {error}
        </p>
      )}

      {run?.state === "running" && (
        <p className="m-0" style={{ color: "var(--muted)" }}>
          正在执行 BotRun…
        </p>
      )}
      {run?.state === "failed" && (
        <p className="m-0" style={{ color: "var(--warn)" }}>
          {run.error ?? "BotRun 失败"}
        </p>
      )}
      {run?.state === "canceled" && (
        <p className="m-0" style={{ color: "var(--muted)" }}>
          已取消
        </p>
      )}

      {run?.pending?.kind === "effect" && (
        <div className="grid gap-2">
          <p className="m-0 text-[12px]" style={{ color: "var(--ink-dim)" }}>
            {run.pending.description}
          </p>
          {/*
            `utterance`(导航/筛选/展开证据)自动跑,只报告不发问;
            `preview`/`authority` 仍然必须人点 —— 见 useAutoRunUtteranceEffect。
          */}
          {autoEffect ? (
            <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
              正在为你操作页面…
            </p>
          ) : (
            <button type="button" className="oc-btn w-fit" disabled={busy} onClick={onExecuteEffect}>
              帮我操作
            </button>
          )}
        </div>
      )}

      {/*
        落点确认(action-plane §3.2③)。行动面的出口就走这里 —— 复用既有 `awaiting_decision`,
        **不造第二个状态机**。参数原样摊开:人要确认的是"到底往哪写了什么",不是一句摘要。
      */}
      {run?.pending?.kind === "decision" && (
        <div className="grid gap-2 rounded-[6px] border p-2" style={{ borderColor: "var(--line2)" }}>
          <strong className="text-[12px]">{run.pending.title}</strong>
          <p className="m-0 text-[11px]" style={{ color: "var(--muted)" }}>
            {run.pending.description}
          </p>
          <pre className="m-0 overflow-auto text-[11px]">
            {JSON.stringify(run.pending.call.arguments, null, 2)}
          </pre>
          <div className="flex gap-2">
            <button type="button" className="oc-btn" disabled={busy} onClick={() => onDecide("approve")}>
              确认执行
            </button>
            <button type="button" className="oc-btn" disabled={busy} onClick={() => onDecide("reject")}>
              取消
            </button>
          </div>
        </div>
      )}

      {run?.answer && (
        <>
          <div className="oc-chat-a">{run.answer.text}</div>
          {run.answer.jumps.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1.5">
              {run.answer.jumps.map((jump) => (
                <a
                  key={jump.href}
                  href={jump.href}
                  className="rounded-[5px] border px-2 py-1 text-[11px]"
                  style={{ borderColor: "var(--line2)", color: "var(--accent)" }}
                >
                  {jump.label}
                </a>
              ))}
            </div>
          )}
          <AnswerProvenance result={run.answer} />
          {(run.answer.semantic_refs.length > 0 || run.answer.tool_refs.length > 0) && (
            <details className="mt-1 text-[11px]" style={{ color: "var(--muted)" }}>
              <summary className="cursor-pointer">本条依据</summary>
              {run.answer.semantic_refs.map((ref) => (
                <div key={ref.id}>
                  <span className="mono" style={{ color: "var(--accent)" }}>
                    {ref.id}
                  </span>{" "}
                  · {ref.title}
                </div>
              ))}
              {run.answer.tool_refs.map((ref) => (
                <div key={ref} className="mono">
                  {ref}
                </div>
              ))}
            </details>
          )}
          {onAnswerAudit && <AuditStatusView audit={run.answer.audit} onChange={onAnswerAudit} />}
        </>
      )}

      {/* 出口真的落了什么 —— 这是「没有落点的行动不许存在」那条铁律的可见证据。 */}
      {run?.receipt != null && (
        <div className="mt-2">
          <details className="text-[11px]" open>
            <summary className="cursor-pointer font-bold">执行回执</summary>
            <pre className="overflow-auto whitespace-pre-wrap">
              {JSON.stringify(run.receipt, null, 2)}
            </pre>
          </details>
          {onReceiptAudit && (
            <AuditStatusView audit={auditFromReceipt(run.receipt)} onChange={onReceiptAudit} />
          )}
        </div>
      )}

      {run && run.steps.length > 0 && (
        <details className="mt-1 text-[11px]" style={{ color: "var(--muted)" }}>
          <summary className="cursor-pointer">运行步骤 {run.steps.length}</summary>
          {run.steps.map((step) => (
            <div key={step.sequence}>
              {step.sequence}. {step.summary}
            </div>
          ))}
        </details>
      )}
    </>
  );
}

export function auditFromReceipt(receipt: unknown): AuditStatus | undefined {
  if (receipt == null || typeof receipt !== "object" || Array.isArray(receipt)) return undefined;
  const audit = (receipt as Record<string, unknown>).audit;
  if (audit == null || typeof audit !== "object" || Array.isArray(audit)) return undefined;
  const state = (audit as Record<string, unknown>).state;
  return state === "recorded" || state === "pending" ? (audit as AuditStatus) : undefined;
}

export function terminalRun(run: BotRunView): boolean {
  return run.state === "succeeded" || run.state === "failed" || run.state === "canceled";
}
