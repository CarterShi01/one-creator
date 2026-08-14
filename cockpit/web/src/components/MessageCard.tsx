import { useState } from "react";
import { Check, Clock, Copy, ExternalLink, ListChecks, PenLine } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import { useRefAction } from "../useRefAction";
import { applyBoardAction } from "../api";
import type { BoardActionRequest } from "../../../contract/board";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施", notebook: "Notebook Authority" } as const;

/**
 * A message card carries: summary (why look now), evidence_ref (where the
 * evidence is), action_ref (where to act), guide (what to do once there and
 * what to write back on completion), and origin (where it came from).
 *
 * Why the action area is shaped this way: the primary buttons are
 * "handle," "handled," and "later." `actions` splits on whether it can
 * actually accomplish something: with a payload, it is a real button that
 * posts to the board-action endpoint — today the only source of that is a
 * pending human-input item, which carries its own closed set of options and
 * hits the same backend tool the CLI does. Without a payload, it remains
 * only descriptive text about what can be done at the control surface. A
 * fake button that does nothing when clicked is the most trust-damaging
 * kind of failure, so the criterion is whether a payload exists, not
 * whether something merely looks like an action.
 *
 * Two points corrected since an earlier version of this comment, in case
 * anyone still reasons from the old text: an earlier decision that once
 * blocked board actions from public writability has since been reversed —
 * the seven board actions are now in the public allowlist, and the
 * blanket-501 fallback that used to answer every unmatched POST with "board
 * actions only execute on the private control surface" has been removed.
 * And the claim that `MessageItem.actions` was never populated and the
 * render branch below was dead code is also no longer true: pending items
 * populate it now, with a payload; `action_ref` remains the entry point for
 * every other message, and the two coexist.
 */
export function MessageCard({
  item,
  selected,
  onDone,
  onSnooze,
  onNote,
  workItem,
  onOpenWorkItem,
}: {
  item: MessageItem;
  selected?: boolean;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
  /** The landing target: which piece of work this message is about, a
  derived pointer. */
  workItem?: { id: string; title: string };
  onOpenWorkItem?: (taskId: string) => void;
}) {
  // action_ref takes priority; without an action surface, fall back to
  // evidence, at least reaching the scene
  const target = item.action_ref ?? item.evidence_ref;
  const { navigable, hint, go } = useRefAction(target);

  // the criterion is whether a payload exists, not whether it merely looks
  // like an action — see the module docstring
  const decidable = (item.actions ?? []).filter((a) => a.payload != null);
  const advisory = (item.actions ?? []).filter((a) => a.payload == null);
  const needsText = decidable.some((a) => a.needsText);
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function respond(action: (typeof decidable)[number]) {
    setBusy(true);
    setError(null);
    try {
      const body = {
        ...(action.payload as Record<string, unknown>),
        ...(action.needsText ? { text: answer.trim() } : {}),
      } as unknown as BoardActionRequest;
      const out = await applyBoardAction(body);
      if (out.ok === false) {
        // stale means this was already answered from another surface — not an
        // error, a normal outcome of two equal surfaces, but it must be said
        // plainly or a person would assume their click failed and retry
        setError(out.note ?? "这条已经被处理过了,刷新后再看。");
        return;
      }
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : "答复没送出去");
    } finally {
      setBusy(false);
    }
  }

  return (
    <article
      className="oc-card gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
      data-selected={selected ? "true" : undefined}
      style={{
        borderColor: selected ? "var(--accent-dim)" : "var(--line)",
        background: "var(--panel2)",
        boxShadow: selected ? "0 0 0 1px var(--accent-dim)" : undefined,
      }}
    >
      <SeverityStripe severity={item.severity} />

      <div className="min-w-0">
        <SeverityTag severity={item.severity} />
        <div className="my-[3px] font-semibold" style={{ color: "var(--ink)" }}>
          {item.summary}
        </div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: "var(--muted)" }}>
          <RefLink refItem={item.evidence_ref} />
          {item.action_ref && <RefLink refItem={item.action_ref} />}
          {/* used to spell out an internal design-doc term here; on the
              product surface this is simply an ownership tag, written as
              the tag itself. */}
          {item.origin && (
            <span className="oc-tag" style={{ borderColor: "var(--line2)" }} title={`归属${ORIGIN_KIND_LABEL[item.origin.kind]}`}>
              {item.origin.label}
            </span>
          )}
          {/* origin is ownership (which project/team/infra), workItem is the
              landing target (what this is about) — two different things,
              each its own tag */}
          {workItem && (
            <span className="oc-tag" style={{ borderColor: "var(--accent-dim)", color: "var(--ink-dim)" }} title="这条消息落在这个工作项上">
              <ListChecks size={11} aria-hidden />
              {workItem.title}
            </span>
          )}
        </div>
        {item.guide && (
          <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>
            {item.guide}
          </div>
        )}
        {decidable.length > 0 && (
          /* a real button: a pending item carries its own closed set of
          actions, and clicking genuinely posts — see the module docstring's criterion. */
          <div className="oc-hitl-actions">
            {needsText && (
              <input
                type="text"
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                placeholder="你的答复"
                aria-label="你的答复"
                className="oc-hitl-input"
                disabled={busy}
              />
            )}
            {decidable.map((a) => (
              <button
                key={a.label}
                type="button"
                disabled={busy || (a.needsText && !answer.trim())}
                onClick={() => respond(a)}
                className={a.primary ? "oc-action-primary-btn" : "oc-action-btn"}
                title={a.needsText ? "先写一句答复" : a.label}
              >
                {a.label}
              </button>
            ))}
            {error && (
              /* a failure must be surfaced — a silent one would make a person
              think it was already answered. */
              <span className="oc-hitl-error" role="alert">{error}</span>
            )}
          </div>
        )}
        {advisory.length > 0 && (
          /*
           * not a button: descriptive text for what can be done at the
           * control surface. Execution happens on the private side; the
           * public side only points the way. This used to be the weakest,
           * grayest text on the card, despite being the single highest-value
           * sentence on it — telling a person where to go next. It now gets
           * a bordered callout, weighted between body text and a footnote.
           */
          <p className="oc-controlplane" title="这些动作在私域控制面执行,公网面只指路">
            <span className="oc-eyebrow flex-none">控制面</span>
            <span className="min-w-0">{advisory.map((a) => a.label).join(" / ")}</span>
          </p>
        )}
      </div>

      <div className="oc-card-actions">
        {/*
          there is exactly one primary action. Four buttons used to sit in a
          row, so seven cards on screen meant 28 buttons at once — enough
          action density that a person could not tell which to press and
          pressed none. The other three are demoted to secondary: invisible
          at rest, appearing only on hover, keyboard selection, or focus, the
          same convention used by inline row actions elsewhere. Touch has no
          hover, so they stay always visible there via CSS.
        */}
        <button
          type="button"
          onClick={go}
          title={
            navigable
              ? `打开 ${target.href}`
              : `复制 ${target.href}${hint ? ` —— ${hint}` : ""}`
          }
          className="oc-action-primary-btn action-primary"
        >
          {navigable ? <ExternalLink size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
          {navigable ? "去处理" : "取引用"}
        </button>

        <div className="oc-card-secondary">
          <button type="button" onClick={onDone} className="oc-btn gap-1.5" title="从甲板收起(仅本机阅读状态,不改真相)· 快捷键 E">
            <Check size={13} aria-hidden />
            收起
          </button>
          <button
            type="button"
            onClick={onSnooze}
            className="oc-icon-btn grid place-items-center"
            title="压后 2 小时 · 快捷键 S"
            aria-label="稍后再看"
          >
            <Clock size={13} aria-hidden />
          </button>
          {onNote && (
            <button
              type="button"
              onClick={onNote}
              className="oc-icon-btn grid place-items-center"
              title="把结论写进这个项目的记忆(意图流)"
              aria-label="记一条到项目记忆"
            >
              <PenLine size={13} aria-hidden />
            </button>
          )}
          {/*
            "continue": return to the work item that produced this message.
            This was in the closed set long before it had anywhere to land —
            there used to be no pointer at all between a message and its
            work item. It does not change triage state: jumping to it is not
            the same as dismissing it.
          */}
          {workItem && onOpenWorkItem && (
            <button
              type="button"
              onClick={() => onOpenWorkItem(workItem.id)}
              className="oc-icon-btn grid place-items-center"
              title={`回到工作项继续处理:${workItem.title}`}
              aria-label={`回到工作项:${workItem.title}`}
            >
              <ListChecks size={13} aria-hidden />
            </button>
          )}
        </div>
      </div>
    </article>
  );
}
