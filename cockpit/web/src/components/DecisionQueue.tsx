import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Check, Clock, ListChecks, PenLine, Terminal } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityTag } from "./SeverityStripe";
import { toHandBrief } from "../command";
import { applyBoardAction } from "../api";
import { copyText, parseCockpitBoardAction } from "../refs";
import { SEVERITY_COLOR } from "../severity";
import { useToast } from "../toast";
import { useRefAction } from "../useRefAction";
import type { MessageWorkItemLinks } from "../message-links";
import type { MessageItem } from "../types";
import type { BoardActionRequest } from "../../../contract/board";

/**
 * The decision queue: the deck's second form, and the one closer to the
 * product's actual mission.
 *
 * Why it exists: the message deck is an inbox model, and an inbox's fate is
 * always the anxiety of clearing it — seven equally-weighted cards laid
 * out, requiring a scan, a comparison, and a ranking before knowing which
 * to act on first, which pushes triage work right back onto the person.
 * The standing principle is compressing to exception-first, decidable at a
 * glance — a compiler should not print its intermediate representation, it
 * should finish compiling and deliver.
 *
 * Queue mode delivers exactly one item at a time: one card, its full
 * context, and two or three actions. Finishing one automatically advances
 * to the next. The cost of a decision drops from "pick one out of seven" to
 * "say yes or no to this one."
 *
 * Why this does not simply replace the list: the list answers "how's today
 * overall" (a glance shows how many hard gates exist), the queue answers
 * "which one right now." Both are real needs — the list is the default
 * overview, and the queue is an explicit focus mode for someone working
 * through decisions one at a time.
 */
export function DecisionQueue({
  items,
  index,
  onIndexChange,
  onDone,
  onSnooze,
  onNote,
  enterEnabled,
  generatedAt,
  clearedHint,
  links,
  onOpenWorkItem,
  onOpenBoardCard,
}: {
  items: MessageItem[];
  index: number;
  onIndexChange: (next: number) => void;
  onDone: (item: MessageItem) => void;
  onSnooze: (item: MessageItem) => void;
  onNote?: (item: MessageItem) => void;
  /** Turned off by the shell whenever an overlay is open, avoiding key
  conflicts with an input field. */
  enterEnabled: boolean;
  /** Written into a hand's briefing header, so the other side knows how
  fresh this context is. */
  generatedAt: string;
  /** The line shown when the queue empties — an empty state is good news,
  not an error. */
  clearedHint: string;
  /** The derived message-to-work-item pointer. */
  links?: MessageWorkItemLinks;
  onOpenWorkItem?: (taskId: string) => void;
  /** Opens a card's drawer, the landing point when action_ref is an
  internal board reference; falls back to the reference display if absent. */
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  const current = items[index];

  if (!current) {
    return (
      <div className="oc-queue-empty">
        <Check size={22} aria-hidden style={{ color: "var(--ok)" }} />
        <p className="m-0 font-medium" style={{ color: "var(--ink)" }}>
          {clearedHint}
        </p>
        <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>
          有新的待决项时这里会在下一次页面查询后亮起来
        </p>
      </div>
    );
  }

  const total = items.length;
  const tone = SEVERITY_COLOR[current.severity];
  const workItem = links?.byMessage.get(current.id);
  const advisory = (current.actions ?? []).filter((action) => action.payload == null);

  return (
    <div className="oc-queue">
      {/* the progress bar is not decoration — without it, queue mode gives
          no sense of "how many are left," and a person cannot tell if
          they're on a sprint or a marathon */}
      <div className="oc-queue-progress" aria-hidden>
        <span style={{ width: `${(index / total) * 100}%`, background: tone.fg }} />
      </div>

      <div className="oc-queue-meta">
        <SeverityTag severity={current.severity} />
        <span className="mono" style={{ color: "var(--muted)" }}>
          第 {index + 1} / {total} 条
        </span>
        {current.origin && (
          <span className="oc-tag" style={{ borderColor: "var(--line2)" }}>
            {current.origin.label}
          </span>
        )}
        {/* origin is ownership, workItem is the landing target — two
            different things, and queue mode showing one item at a time
            makes knowing what it's about matter even more */}
        {workItem && onOpenWorkItem && (
          <button
            type="button"
            className="oc-tag oc-msg-badge"
            onClick={() => onOpenWorkItem(workItem.id)}
            title={`回到工作项继续处理:${workItem.title}`}
            aria-label={`回到工作项:${workItem.title}`}
          >
            <ListChecks size={11} aria-hidden />
            {workItem.title}
          </button>
        )}
      </div>

      <h2 className="oc-queue-title">{current.summary}</h2>

      {current.guide && (
        <p className="oc-queue-guide">{current.guide}</p>
      )}

      <div className="oc-queue-refs">
        <RefLink refItem={current.evidence_ref} />
        {/*
          an internal action reference never appears on this line — this
          line is a key meant to be carried elsewhere, while an internal
          action is not a key, it's a button, already the primary action in
          the queue actions below. Showing it in both places would suggest
          two separate things to do.
        */}
        {current.action_ref && !parseCockpitBoardAction(current.action_ref.href) && (
          <RefLink refItem={current.action_ref} />
        )}
      </div>

      {advisory.length > 0 && (
        <p className="oc-controlplane" title="这些是去目标页执行的动作说明">
          <span className="oc-eyebrow flex-none">到了可做</span>
          <span className="min-w-0">{advisory.map((a) => a.label).join(" / ")}</span>
        </p>
      )}

      <QueueActions
        item={current}
        enterEnabled={enterEnabled}
        generatedAt={generatedAt}
        onDone={() => onDone(current)}
        onSnooze={() => onSnooze(current)}
        onNote={onNote && current.origin?.kind === "project" ? () => onNote(current) : undefined}
        onSkip={index + 1 < total ? () => onIndexChange(index + 1) : undefined}
        onOpenBoardCard={onOpenBoardCard}
      />
    </div>
  );
}

function QueueActions({
  item,
  enterEnabled,
  generatedAt,
  onDone,
  onSnooze,
  onNote,
  onSkip,
  onOpenBoardCard,
}: {
  item: MessageItem;
  enterEnabled: boolean;
  generatedAt: string;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
  onSkip?: () => void;
  onOpenBoardCard?: (board: string, cardId: string) => void;
}) {
  const target = item.action_ref ?? item.evidence_ref;
  const boardAction = item.action_ref ? parseCockpitBoardAction(item.action_ref.href) : null;
  const canAct = Boolean(boardAction && onOpenBoardCard);
  const { navigable, go: goRef } = useRefAction(target);
  const toast = useToast();
  const decidable = (item.actions ?? []).filter((action) => action.payload != null);
  const needsText = decidable.some((action) => action.needsText);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [decisionError, setDecisionError] = useState<string | null>(null);

  useEffect(() => {
    setAnswer("");
    setBusy(false);
    setDecisionError(null);
  }, [item.id]);

  const respond = useCallback(async (action: (typeof decidable)[number]) => {
    setBusy(true);
    setDecisionError(null);
    try {
      const body = {
        ...(action.payload as Record<string, unknown>),
        ...(action.needsText ? { text: answer.trim() } : {}),
      } as unknown as BoardActionRequest;
      const result = await applyBoardAction(body);
      if (result.ok === false) {
        setDecisionError(result.note ?? "这条已经被处理过了，刷新后再看。");
        return;
      }
      onDone();
    } catch (error) {
      setDecisionError(error instanceof Error ? error.message : "答复没送出去");
    } finally {
      setBusy(false);
    }
  }, [answer, onDone]);

  /**
   * An internal action takes priority over the reference fallback. When
   * action_ref names a board action, the primary action is genuinely
   * performing it, not "copy the reference." Landing on the drawer rather
   * than writing the action directly here: the run-id guard,
   * preview-then-confirm, and staleness handling all live in one place, and
   * duplicating that logic in the queue would inevitably drift from it.
   */
  const actionBoard = boardAction?.board;
  const actionCardId = boardAction?.cardId;
  const go = useCallback(() => {
    if (canAct && actionBoard && actionCardId) {
      onOpenBoardCard!(actionBoard, actionCardId);
      return;
    }
    goRef();
  }, [actionBoard, actionCardId, canAct, goRef, onOpenBoardCard]);

  /**
   * Enter is the primary action, and it must go through the exact same
   * handler as the button — keyboard and mouse giving different results is
   * one of the hardest kinds of distrust to debug in a console. Kept here
   * rather than lifted to the parent, since the handler is local, and
   * lifting it would mean recreating it.
   */
  useEffect(() => {
    if (!enterEnabled) return;
    function onKey(e: KeyboardEvent) {
      if (e.key !== "Enter" || e.metaKey || e.ctrlKey || e.altKey) return;
      const el = e.target as HTMLElement | null;
      // never intercepted while focus is in an input or on any button —
      // Enter already has an owner there
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "BUTTON" || el.tagName === "A" || el.isContentEditable)) return;
      e.preventDefault();
      if (decidable.length > 0) {
        const primary = decidable.find((action) => action.primary) ?? decidable[0];
        if (!primary.needsText || answer.trim()) void respond(primary);
        return;
      }
      go();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [answer, decidable, enterEnabled, go, respond]);

  return (
    <div className="oc-queue-actions">
      {decidable.length > 0 ? (
        <div className="oc-hitl-actions min-w-0 flex-1" aria-label="当前决策动作">
          {needsText && (
            <input type="text" value={answer} disabled={busy} className="oc-hitl-input"
              aria-label="你的答复" placeholder="你的答复"
              onChange={(event) => setAnswer(event.target.value)} />
          )}
          {decidable.map((action) => (
            <button key={action.label} type="button"
              className={action.primary ? "oc-queue-primary action-primary" : "oc-btn"}
              disabled={busy || (action.needsText && !answer.trim())}
              onClick={() => void respond(action)}>
              {busy ? "送出中…" : action.label}
              {action.primary && <kbd className="oc-kbd">↵</kbd>}
            </button>
          ))}
          {decisionError && <span role="alert" className="oc-hitl-error">{decisionError}</span>}
        </div>
      ) : (
        <button type="button" onClick={go} className="oc-queue-primary action-primary">
          {canAct ? "放行该卡" : navigable ? "去处理" : "取引用"}
          <kbd className="oc-kbd">↵</kbd>
        </button>
      )}

      <button type="button" onClick={onDone} className="oc-btn gap-1.5">
        <Check size={13} aria-hidden />
        收起
        <kbd className="oc-kbd">E</kbd>
      </button>

      <button type="button" onClick={onSnooze} className="oc-btn gap-1.5">
        <Clock size={13} aria-hidden />
        稍后
        <kbd className="oc-kbd">S</kbd>
      </button>

      {/*
        command-shaped guidance: compresses this item into a briefing that
        can be pasted directly to a hand. The cockpit is read-only on the
        public side, so the biggest contribution it can make is
        pre-compiling what you're about to say.
      */}
      <button
        type="button"
        className="oc-btn gap-1.5"
        title="复制一段含证据与要求的简报,粘给 Claude Code / 另一台机就能开工"
        onClick={() => {
          void copyText(toHandBrief(item, generatedAt)).then((ok) =>
            toast(
              ok
                ? { message: "已备好指令 —— 粘给手即可开工", tone: "ok", key: "brief" }
                : { message: "复制失败 —— 浏览器拒绝了剪贴板", tone: "warn", key: "brief" },
            ),
          );
        }}
      >
        <Terminal size={13} aria-hidden />
        备好指令
      </button>

      {onNote && (
        <button type="button" onClick={onNote} className="oc-btn gap-1.5" title="把结论写进这个项目的记忆">
          <PenLine size={13} aria-hidden />
          记一条
        </button>
      )}

      {/* skip is not the same as dismiss — skip only means "not deciding this
          one right now" and writes no triage state at all */}
      {onSkip && (
        <button type="button" onClick={onSkip} className="oc-btn ml-auto gap-1.5" title="先看下一条,不改这条的状态">
          下一条
          <ArrowRight size={13} aria-hidden />
          <kbd className="oc-kbd">J</kbd>
        </button>
      )}
    </div>
  );
}
