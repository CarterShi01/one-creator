import { useEffect, useRef, useState } from "react";
import { MessageSquare, PanelRightClose, X } from "lucide-react";
import {
  ApiError,
  cancelBotRun,
  createBotRun,
  decideBotRun,
  fetchBotRun,
  observeBotRun,
} from "../api";
import type { NavKey } from "../nav";
import type { AuditStatus } from "../../../contract/receipt";
import type { BotRunIntent, BotRunView } from "../../../contract/bot-run";
import type { UiActionCall, UiActionResult } from "../../../contract/ui-action";
import { parseUiActionCall } from "../../../contract/ui-action";
import { AnswerProvenance } from "./AnswerProvenance";
import { AuditStatusView } from "./AuditStatus";
import { InteractionModeSwitch, type InteractionMode } from "./InteractionMode";

const STORE_KEY = "oc-cockpit:intent-rail:v3";
const MAX_TURNS = 20;
const MAX_BYTES = 64 * 1024;
const MAX_QUESTION_CHARS = 500;

interface Turn {
  q: string;
  run: BotRunView | null;
  error?: string;
  at: { view: NavKey; selection?: string };
  intent: BotRunIntent;
}

function messageFor(error: unknown): string {
  if (!(error instanceof ApiError))
    return error instanceof Error ? error.message : String(error);
  const detail = typeof error.detail === "string" ? error.detail : null;
  if (error.status === 429)
    return `${detail ?? "问得太频繁"} —— 面板只读部分不受影响`;
  if (error.status === 400) return detail ?? "这个请求服务端没收下";
  if (error.status === 502) return detail ?? "BotRun 暂时不可用";
  return detail ?? error.message;
}

function loadTurns(): Turn[] {
  try {
    const raw = sessionStorage.getItem(STORE_KEY);
    const value = raw ? (JSON.parse(raw) as unknown) : null;
    return Array.isArray(value) ? (value as Turn[]) : [];
  } catch {
    return [];
  }
}

function saveTurns(turns: Turn[]): Turn[] {
  let kept = turns.slice(-MAX_TURNS);
  while (kept.length > 1 && JSON.stringify(kept).length > MAX_BYTES)
    kept = kept.slice(1);
  try {
    sessionStorage.setItem(STORE_KEY, JSON.stringify(kept));
  } catch {
    // 会话历史是便利，不阻断当前操作。
  }
  return kept;
}

function terminal(run: BotRunView): boolean {
  return (
    run.state === "succeeded" ||
    run.state === "failed" ||
    run.state === "canceled"
  );
}

function auditFromReceipt(receipt: unknown): AuditStatus | undefined {
  if (receipt == null || typeof receipt !== "object" || Array.isArray(receipt))
    return undefined;
  const audit = (receipt as Record<string, unknown>).audit;
  if (audit == null || typeof audit !== "object" || Array.isArray(audit))
    return undefined;
  const state = (audit as Record<string, unknown>).state;
  return state === "recorded" || state === "pending"
    ? (audit as AuditStatus)
    : undefined;
}

export function ChatRail({
  open,
  onOpenChange,
  view,
  selection,
  focusToken,
  onRecordWritten,
  onUiAction,
  onEscalate,
  readOnly = false,
}: {
  open: boolean;
  onOpenChange: (value: boolean) => void;
  view: NavKey;
  selection?: string;
  focusToken: number;
  onRecordWritten?: () => void;
  onUiAction: (call: UiActionCall) => Promise<UiActionResult>;
  /**
   * 升舱(action-plane §6)—— 浮窗与行动面之间**唯一**的耦合点。
   *
   * 浮窗是零写权限的一次性问答面。当这句话其实需要"做点什么"时,正确处理不是在窄栏里
   * 硬做(没有 canvas 放草稿、也没有写工具),而是把它**原样送进行动面并预填** ——
   * 人不用重打一遍,上下文也不用重说一遍。
   */
  onEscalate?: (question: string) => void;
  readOnly?: boolean;
}) {
  const [turns, setTurns] = useState<Turn[]>(loadTurns);
  const [question, setQuestion] = useState("");
  const [intent, setIntent] = useState<InteractionMode>("ask");
  const [busy, setBusy] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const logRef = useRef<HTMLDivElement>(null);

  function replaceRun(index: number, run: BotRunView): void {
    const audit = run.answer?.audit ?? auditFromReceipt(run.receipt);
    if (audit?.state === "recorded") onRecordWritten?.();
    setTurns((current) =>
      saveTurns(
        current.map((turn, turnIndex) =>
          turnIndex === index ? { ...turn, run } : turn,
        ),
      ),
    );
  }

  function updateReceiptAudit(index: number, audit: AuditStatus): void {
    setTurns((current) =>
      saveTurns(
        current.map((turn, turnIndex) => {
          if (
            turnIndex !== index ||
            !turn.run ||
            turn.run.receipt == null ||
            typeof turn.run.receipt !== "object" ||
            Array.isArray(turn.run.receipt)
          )
            return turn;
          return {
            ...turn,
            run: {
              ...turn.run,
              receipt: {
                ...(turn.run.receipt as Record<string, unknown>),
                audit,
              },
            },
          };
        }),
      ),
    );
    if (audit.state === "recorded") onRecordWritten?.();
  }

  function updateAnswerAudit(index: number, audit: AuditStatus): void {
    setTurns((current) =>
      saveTurns(
        current.map((turn, turnIndex) => {
          if (turnIndex !== index || !turn.run?.answer) return turn;
          return {
            ...turn,
            run: { ...turn.run, answer: { ...turn.run.answer, audit } },
          };
        }),
      ),
    );
    if (audit.state === "recorded") onRecordWritten?.();
  }

  useEffect(() => {
    if (focusToken === 0) return;
    onOpenChange(true);
    const timer = window.setTimeout(() => inputRef.current?.focus(), 0);
    return () => window.clearTimeout(timer);
  }, [focusToken, onOpenChange]);

  useEffect(() => {
    if (logRef.current) logRef.current.scrollTop = logRef.current.scrollHeight;
  }, [turns.length]);

  useEffect(() => {
    if (readOnly) setIntent("ask");
  }, [readOnly]);

  useEffect(() => {
    const pending = turns
      .map((turn, index) => ({ turn, index }))
      .filter(({ turn }) => turn.run && !terminal(turn.run));
    for (const { turn, index } of pending) {
      void fetchBotRun(turn.run!.id)
        .then((run) => replaceRun(index, run))
        .catch(() => undefined);
    }
    // 只在首次挂载恢复服务端 run；后续状态由每次 API 响应更新。
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!open) {
    return (
      <aside className="oc-chat" data-state="collapsed">
        <button
          type="button"
          onClick={() => onOpenChange(true)}
          className="oc-icon-btn"
          aria-label="展开 OC 助手(⌘K)"
          title="问系统或调用 Function —— ⌘K / Ctrl+K"
        >
          <MessageSquare size={16} aria-hidden />
        </button>
      </aside>
    );
  }

  async function submit(event: React.FormEvent): Promise<void> {
    event.preventDefault();
    const q = question.trim();
    if (!q || busy) return;
    const at = selection ? { view, selection } : { view };
    const runIntent: BotRunIntent = readOnly ? "ask" : intent;
    setQuestion("");
    setBusy(true);
    const index = turns.length;
    setTurns((current) =>
      saveTurns([...current, { q, run: null, at, intent: runIntent }]),
    );
    try {
      const run = await createBotRun({
        question: q,
        context: at,
        intent: runIntent,
        // 浮窗**零写权限**(action-plane §6)。前端声明来源只是让 panel 知道该收窄到哪一档;
        // 真正的闸在 panel 的 manifest 编译里(构造式剔掉整类写工具),不指望前端老实。
        surface: "rail",
      });
      replaceRun(index, run);
    } catch (error) {
      setTurns((current) =>
        saveTurns(
          current.map((turn, turnIndex) =>
            turnIndex === index ? { ...turn, error: messageFor(error) } : turn,
          ),
        ),
      );
    } finally {
      setBusy(false);
    }
  }

  async function executeEffect(index: number, run: BotRunView): Promise<void> {
    const pending = run.pending;
    if (!pending || pending.kind !== "effect") return;
    setBusy(true);
    try {
      const call = parseUiActionCall({
        id: pending.call.id,
        params: pending.call.arguments,
      });
      const result = call
        ? await onUiAction(call)
        : {
            state: "failed" as const,
            action_id: "unknown" as const,
            observation: "页面动作协议非法",
          };
      replaceRun(
        index,
        await observeBotRun(run.id, {
          call_id: pending.call.call_id,
          state: result.state,
          observation: result.observation,
        }),
      );
    } catch (error) {
      setTurns((current) =>
        saveTurns(
          current.map((turn, turnIndex) =>
            turnIndex === index ? { ...turn, error: messageFor(error) } : turn,
          ),
        ),
      );
    } finally {
      setBusy(false);
    }
  }

  async function decide(
    index: number,
    run: BotRunView,
    decision: "approve" | "reject",
  ): Promise<void> {
    if (!run.pending || run.pending.kind !== "decision") return;
    setBusy(true);
    try {
      replaceRun(
        index,
        await decideBotRun(run.id, {
          call_id: run.pending.call.call_id,
          decision,
        }),
      );
    } catch (error) {
      setTurns((current) =>
        saveTurns(
          current.map((turn, turnIndex) =>
            turnIndex === index ? { ...turn, error: messageFor(error) } : turn,
          ),
        ),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <aside className="oc-chat" data-state="expanded" aria-label="对话栏">
      <header
        className="flex flex-none items-center gap-2 border-b px-3 py-2"
        style={{ borderColor: "var(--line)" }}
      >
        <span
          className="h-[7px] w-[7px] flex-none rounded-full"
          style={{
            background: "var(--accent)",
            boxShadow: "0 0 0 4px var(--accent-ghost)",
          }}
          aria-hidden
        />
        <span
          className="min-w-0 flex-1 truncate text-[12px]"
          style={{ color: "var(--ink-dim)" }}
        >
          OC 助手
          <span
            className="mono ml-1.5 text-[11px]"
            style={{ color: "var(--muted)" }}
          >
            {selection ? `${view}/${selection}` : view}
          </span>
        </span>
        {turns.length > 0 && (
          <button
            type="button"
            onClick={() => {
              for (const turn of turns)
                if (turn.run && !terminal(turn.run))
                  void cancelBotRun(turn.run.id).catch(() => undefined);
              setTurns([]);
              try {
                sessionStorage.removeItem(STORE_KEY);
              } catch {
                /* ignore */
              }
            }}
            className="oc-icon-btn"
            aria-label="清空这段对话"
            title="清空"
          >
            <X size={14} aria-hidden />
          </button>
        )}
        <button
          type="button"
          onClick={() => onOpenChange(false)}
          className="oc-icon-btn"
          aria-label="收起对话栏"
          title="收起"
        >
          <PanelRightClose size={15} aria-hidden />
        </button>
      </header>

      {!readOnly && (
        <InteractionModeSwitch
          value={intent}
          onChange={setIntent}
          disabled={busy}
        />
      )}
      {readOnly && (
        <div
          className="px-3 py-2 text-[11px]"
          style={{ color: "var(--muted)" }}
        >
          共享范围 · Scoped Functions
        </div>
      )}

      <div className="oc-chat-log" ref={logRef}>
        {turns.length === 0 && (
          <p className="m-0 text-[12px]" style={{ color: "var(--muted)" }}>
            暂无对话
          </p>
        )}

        {turns.map((turn, index) => (
          <article key={turn.run?.id ?? index} className="oc-chat-turn">
            <div className="oc-chat-q">{turn.q}</div>
            {/*
              升舱(action-plane §6)。浮窗是**零写权限**的一次性面 —— 它答得了"是什么",
              做不了"去做它"。与其让人重打一遍,不如把这句话原样送进行动面。
              恒显而不是等失败才出现:失败之后才给出路,人早就已经自己去翻左栏了。
            */}
            {onEscalate && !readOnly && (
              <button
                type="button"
                className="oc-chat-escalate"
                onClick={() => onEscalate(turn.q)}
                title="浮窗不写任何东西;要动手就到行动面(会把这句话带过去)"
              >
                继续到行动 →
              </button>
            )}
            {!turn.run && !turn.error && (
              <p className="m-0" style={{ color: "var(--muted)" }}>
                正在编译上下文与 Function…
              </p>
            )}
            {turn.error && (
              <p className="m-0" style={{ color: "var(--warn)" }}>
                {turn.error}
              </p>
            )}

            {turn.run?.state === "running" && (
              <p className="m-0" style={{ color: "var(--muted)" }}>
                正在执行 BotRun…
              </p>
            )}
            {turn.run?.state === "failed" && (
              <p className="m-0" style={{ color: "var(--warn)" }}>
                {turn.run.error ?? "BotRun 失败"}
              </p>
            )}
            {turn.run?.state === "canceled" && (
              <p className="m-0" style={{ color: "var(--muted)" }}>
                已取消
              </p>
            )}

            {turn.run?.pending?.kind === "effect" && (
              <div className="grid gap-2">
                <p
                  className="m-0 text-[12px]"
                  style={{ color: "var(--ink-dim)" }}
                >
                  {turn.run.pending.description}
                </p>
                <button
                  type="button"
                  className="oc-btn w-fit"
                  disabled={busy}
                  onClick={() => void executeEffect(index, turn.run!)}
                >
                  帮我操作
                </button>
              </div>
            )}

            {turn.run?.pending?.kind === "decision" && (
              <div
                className="grid gap-2 rounded-[6px] border p-2"
                style={{ borderColor: "var(--line2)" }}
              >
                <strong className="text-[12px]">
                  {turn.run.pending.title}
                </strong>
                <p
                  className="m-0 text-[11px]"
                  style={{ color: "var(--muted)" }}
                >
                  {turn.run.pending.description}
                </p>
                <pre className="m-0 overflow-auto text-[11px]">
                  {JSON.stringify(turn.run.pending.call.arguments, null, 2)}
                </pre>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="oc-btn"
                    disabled={busy}
                    onClick={() => void decide(index, turn.run!, "approve")}
                  >
                    确认执行
                  </button>
                  <button
                    type="button"
                    className="oc-btn"
                    disabled={busy}
                    onClick={() => void decide(index, turn.run!, "reject")}
                  >
                    取消
                  </button>
                </div>
              </div>
            )}

            {turn.run?.answer && (
              <>
                <div className="oc-chat-a">{turn.run.answer.text}</div>
                {turn.run.answer.jumps.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {turn.run.answer.jumps.map((jump) => (
                      <a
                        key={jump.href}
                        href={jump.href}
                        className="rounded-[5px] border px-2 py-1 text-[11px]"
                        style={{
                          borderColor: "var(--line2)",
                          color: "var(--accent)",
                        }}
                      >
                        {jump.label}
                      </a>
                    ))}
                  </div>
                )}
                <AnswerProvenance result={turn.run.answer} />
                {(turn.run.answer.semantic_refs.length > 0 ||
                  turn.run.answer.tool_refs.length > 0) && (
                  <details
                    className="mt-1 text-[11px]"
                    style={{ color: "var(--muted)" }}
                  >
                    <summary className="cursor-pointer">本条依据</summary>
                    {turn.run.answer.semantic_refs.map((ref) => (
                      <div key={ref.id}>
                        <span
                          className="mono"
                          style={{ color: "var(--accent)" }}
                        >
                          {ref.id}
                        </span>{" "}
                        · {ref.title}
                      </div>
                    ))}
                    {turn.run.answer.tool_refs.map((ref) => (
                      <div key={ref} className="mono">
                        {ref}
                      </div>
                    ))}
                  </details>
                )}
                <AuditStatusView
                  audit={turn.run.answer.audit}
                  onChange={(audit) => updateAnswerAudit(index, audit)}
                />
              </>
            )}

            {turn.run?.receipt != null && (
              <div className="mt-2">
                <details className="text-[11px]" open>
                  <summary className="cursor-pointer font-bold">
                    执行回执
                  </summary>
                  <pre className="overflow-auto whitespace-pre-wrap">
                    {JSON.stringify(turn.run.receipt, null, 2)}
                  </pre>
                </details>
                <AuditStatusView
                  audit={auditFromReceipt(turn.run.receipt)}
                  onChange={(audit) => updateReceiptAudit(index, audit)}
                />
              </div>
            )}

            {turn.run && turn.run.steps.length > 0 && (
              <details
                className="mt-1 text-[11px]"
                style={{ color: "var(--muted)" }}
              >
                <summary className="cursor-pointer">
                  运行步骤 {turn.run.steps.length}
                </summary>
                {turn.run.steps.map((step) => (
                  <div key={step.sequence}>
                    {step.sequence}. {step.summary}
                  </div>
                ))}
              </details>
            )}
          </article>
        ))}
      </div>

      <form
        onSubmit={(event) => void submit(event)}
        className="flex flex-none items-center gap-2 border-t px-3 py-2.5"
        style={{ borderColor: "var(--line)" }}
      >
        <input
          ref={inputRef}
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          maxLength={MAX_QUESTION_CHARS}
          placeholder={
            intent === "ask"
              ? "问这个频道的事…"
              : intent === "change"
                ? "描述你要修改什么…"
                : intent === "manage-infra"
                  ? "描述要管理的基础设施…"
                  : "描述要创建的工作项…"
          }
          aria-label={
            intent === "ask"
              ? "问系统"
              : intent === "change"
                ? "修改系统"
                : intent === "manage-infra"
                  ? "管理基建"
                  : "创建工作项"
          }
          className="w-full border-0 bg-transparent outline-none text-[13px]"
          style={{ color: "var(--ink)" }}
        />
        <button
          type="submit"
          disabled={busy || !question.trim()}
          className="oc-btn flex-none"
        >
          {busy ? "…" : "问"}
        </button>
      </form>
    </aside>
  );
}
