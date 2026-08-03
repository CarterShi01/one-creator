import { useCallback, useEffect, useRef, useState } from "react";
import { Loader2 } from "lucide-react";
import { ApiError, appendSessionTurn, createBotRun, createSession, decideBotRun, fetchBotRun, observeBotRun } from "../api";
import { parseUiActionCall } from "../../../contract/ui-action";
import type { UiActionCall, UiActionResult } from "../../../contract/ui-action";
import type { ActionFlowDescriptor } from "../../../contract/action-flow";
import type { BotRunIntent, BotRunView } from "../../../contract/bot-run";
import type { NavKey } from "../nav";
import { BotTurnBody, terminalRun } from "./BotTurnBody";

const MAX_QUESTION_CHARS = 500;

interface Turn {
  q: string;
  run: BotRunView | null;
  error?: string;
}

/** 行动决定 intent —— 有出口的走 `change`(要触发确认门),纯引导型只 `ask`。 */
function intentFor(flow: ActionFlowDescriptor): BotRunIntent {
  return flow.commits.length > 0 ? "change" : "ask";
}

function messageFor(error: unknown): string {
  if (!(error instanceof ApiError)) return error instanceof Error ? error.message : String(error);
  const detail = typeof error.detail === "string" ? error.detail : null;
  if (error.status === 429) return `${detail ?? "问得太频繁"} —— 面板只读部分不受影响`;
  return detail ?? error.message;
}

/**
 * 行动面的多轮对话 —— 「① 意图澄清 → ② 草稿 → ③ 落点确认」那三段的载体(action-plane §3.2)。
 *
 * ## 与浮窗的三条差别(其余全部共用)
 *
 * | | 浮窗 `ChatRail` | 这里 |
 * |---|---|---|
 * | `surface` | `rail` —— **零写权限**,构造式剔掉所有 write 工具 | `act` —— 有出口 |
 * | `flow_id` | 无 | **有** —— manifest 再按该行动的 `tools` 收窄一次(§7.1) |
 * | 空间 | 窄栏,放不下 canvas | 宽,草稿摊得开 |
 *
 * **一轮的呈现共用 `BotTurnBody`** —— 两个面对同一个状态机长出两套解释,迟早一边先漏掉
 * `canceled`、或者忘了渲染 `receipt`。
 *
 * ## 为什么这里不自己存历史
 *
 * 正文归 Hermes `SessionDB`(action-plane §5.4),cockpit 只持 `SessionRef` 映射。
 * 本组件只维护**当前这一段活跃窗口**;跨会话的历史由会话列表负责,它要等私域链路接上。
 * 在那之前,刷新页面这段对话就没了 —— **这是诚实的现状,不是用 localStorage 假装有历史**。
 */
export function ActionConversation({
  flow,
  view,
  selection,
  seed,
  onSeedConsumed,
  onUiAction,
  sessionId,
  onSessionStarted,
  onTurnRecorded,
}: {
  flow: ActionFlowDescriptor;
  view: NavKey;
  selection?: string;
  /** 升舱带过来的原话,只作预填。 */
  seed?: string;
  onSeedConsumed?: () => void;
  onUiAction?: (call: UiActionCall) => Promise<UiActionResult>;
  /** 当前会话;`null` = 还没开始,第一轮发出去时自动开一条(同 ChatGPT)。 */
  sessionId: string | null;
  onSessionStarted?: (id: string) => void;
  onTurnRecorded?: () => void;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState(seed ?? "");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const logRef = useRef<HTMLDivElement>(null);

  // 换一个行动 = 换一段对话。不清空会把上一个行动的草稿带进这一个,出口都不一样。
  useEffect(() => {
    setTurns([]);
    setQuestion("");
  }, [flow.id]);

  useEffect(() => {
    inputRef.current?.focus();
  }, [flow.id]);

  useEffect(() => {
    if (seed) onSeedConsumed?.();
  }, [seed, onSeedConsumed]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [turns.length]);

  const patch = useCallback((index: number, next: Partial<Turn>) => {
    setTurns((current) => current.map((t, i) => (i === index ? { ...t, ...next } : t)));
  }, []);

  // 未终结的 run 轮询一次 —— 与浮窗同策略(不挂 SSE,那是 hermes runtime 接上之后的事)。
  useEffect(() => {
    const pending = turns
      .map((turn, index) => ({ turn, index }))
      .filter(({ turn }) => turn.run && !terminalRun(turn.run));
    if (pending.length === 0) return;
    const timer = window.setTimeout(() => {
      for (const { turn, index } of pending) {
        void fetchBotRun(turn.run!.id)
          .then((run) => patch(index, { run }))
          .catch(() => undefined);
      }
    }, 1200);
    return () => window.clearTimeout(timer);
  }, [turns, patch]);

  const submit = useCallback(async () => {
    const q = question.trim();
    if (!q || busy) return;
    setQuestion("");
    setBusy(true);
    const index = turns.length;
    setTurns((current) => [...current, { q, run: null }]);
    try {
      const run = await createBotRun({
        question: q,
        context: selection ? { view, selection } : { view },
        intent: intentFor(flow),
        surface: "act",
        // ★ 让 panel 按这个行动的 tools 收窄 manifest(§7.1)。
        //   前端传它不是为了信任前端 —— panel 会验它在闭集里,不在就 400。
        flow_id: flow.id,
      });
      patch(index, { run });
      // 落进会话历史 —— 没有会话就现开一条(同 ChatGPT:你一发话它就建 chat)。
      // ⚠️ 记的是**问题原文 + run 指针**,不是答案正文:run 有 TTL,会话要活得比它久。
      //    失败**不影响这一轮对话** —— 历史是便利,不是这次交互的成立条件。
      try {
        const target = sessionId ?? (await createSession()).session.id;
        if (!sessionId) onSessionStarted?.(target);
        await appendSessionTurn(target, { question: q, run_id: run.id, flow_id: flow.id });
        onTurnRecorded?.();
      } catch {
        /* 历史写不进去不打断对话 */
      }
    } catch (error) {
      patch(index, { error: messageFor(error) });
    } finally {
      setBusy(false);
    }
  }, [busy, flow, onSessionStarted, onTurnRecorded, patch, question, selection, sessionId, turns.length, view]);

  const executeEffect = useCallback(
    async (index: number, run: BotRunView) => {
      const pending = run.pending;
      if (!pending || pending.kind !== "effect" || !onUiAction) return;
      setBusy(true);
      try {
        const call = parseUiActionCall({ id: pending.call.id, params: pending.call.arguments });
        const result = call
          ? await onUiAction(call)
          : { state: "failed" as const, action_id: "unknown" as const, observation: "页面动作协议非法" };
        patch(index, {
          run: await observeBotRun(run.id, {
            call_id: pending.call.call_id,
            state: result.state,
            observation: result.observation,
          }),
        });
      } catch (error) {
        patch(index, { error: messageFor(error) });
      } finally {
        setBusy(false);
      }
    },
    [onUiAction, patch],
  );

  const decide = useCallback(
    async (index: number, run: BotRunView, decision: "approve" | "reject") => {
      if (!run.pending || run.pending.kind !== "decision") return;
      setBusy(true);
      try {
        patch(index, {
          run: await decideBotRun(run.id, { call_id: run.pending.call.call_id, decision }),
        });
      } catch (error) {
        patch(index, { error: messageFor(error) });
      } finally {
        setBusy(false);
      }
    },
    [patch],
  );

  return (
    <div className="oc-act-card">
      <div className="flex items-baseline justify-between gap-3">
        <strong style={{ color: "var(--ink)" }}>{flow.label}</strong>
        <span className="text-[11px]" style={{ color: "var(--muted)" }}>
          出口:{flow.commits.length > 0 ? flow.commits.join(" / ") : "纯引导(无落点)"}
        </span>
      </div>

      <div className="oc-act-log" ref={logRef}>
        {turns.length === 0 && (
          <p className="m-0 text-[12px]" style={{ color: "var(--muted)" }}>
            {flow.when}
          </p>
        )}
        {turns.map((turn, index) => (
          <article key={turn.run?.id ?? index} className="oc-chat-turn">
            <div className="oc-chat-q">{turn.q}</div>
            <BotTurnBody
              run={turn.run}
              error={turn.error}
              busy={busy}
              onExecuteEffect={() => turn.run && void executeEffect(index, turn.run)}
              onDecide={(decision) => turn.run && void decide(index, turn.run, decision)}
            />
          </article>
        ))}
      </div>

      <div className="grid gap-2">
        <textarea
          ref={inputRef}
          className="oc-act-input"
          rows={3}
          value={question}
          maxLength={MAX_QUESTION_CHARS}
          placeholder="说清楚你想干什么 —— 能从快照推出来的它不会问你。"
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
              e.preventDefault();
              void submit();
            }
          }}
        />
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span className="text-[11px]" style={{ color: "var(--muted)" }}>
            自动带上「{view}
            {selection ? ` · ${selection}` : ""}」作为上下文
          </span>
          <button
            type="button"
            className="oc-btn action-primary"
            disabled={!question.trim() || busy}
            onClick={() => void submit()}
          >
            {busy ? <Loader2 size={13} aria-hidden className="animate-spin" /> : null}
            {busy ? "进行中…" : "发送(⌘/Ctrl+Enter)"}
          </button>
        </div>
      </div>
    </div>
  );
}
