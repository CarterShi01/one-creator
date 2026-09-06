import { useEffect } from "react";
import { ArrowRight, Check, Clock, PenLine, Terminal } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityTag } from "./SeverityStripe";
import { toHandBrief } from "../command";
import { copyText } from "../refs";
import { SEVERITY_COLOR } from "../severity";
import { useToast } from "../toast";
import { useRefAction } from "../useRefAction";
import type { MessageItem } from "../types";
import { MessageOriginLink } from "./MessageOriginLink";

export function DecisionQueue({
  items, index, onIndexChange, onDone, onSnooze, onNote,
  enterEnabled, generatedAt, clearedHint,
}: {
  items: MessageItem[];
  index: number;
  onIndexChange: (next: number) => void;
  onDone: (item: MessageItem) => void | undefined;
  onSnooze: (item: MessageItem) => void;
  onNote?: (item: MessageItem) => void;
  enterEnabled: boolean;
  generatedAt: string;
  clearedHint: string;
}) {
  const current = items[index];
  if (!current) {
    return <div className="oc-queue-empty">
      <Check size={22} aria-hidden style={{ color: "var(--ok)" }} />
      <p className="m-0 font-medium">{clearedHint}</p>
      <p className="m-0 text-xs" style={{ color: "var(--muted)" }}>新消息会在下一次查询后出现</p>
    </div>;
  }
  const total = items.length;
  const tone = SEVERITY_COLOR[current.severity];
  return <div className="oc-queue">
    <div className="oc-queue-progress" aria-hidden>
      <span style={{ width: `${(index / total) * 100}%`, background: tone.fg }} />
    </div>
    <div className="oc-queue-meta">
      <SeverityTag severity={current.severity} />
      <span className="mono">第 {index + 1} / {total} 条</span>
      {current.origin && <MessageOriginLink origin={current.origin} />}
    </div>
    <h2 className="oc-queue-title">{current.summary}</h2>
    {current.guide && <p className="oc-queue-guide">{current.guide}</p>}
    <div className="oc-queue-refs">
      <RefLink refItem={current.evidence_ref} />
      {current.action_ref && <RefLink refItem={current.action_ref} />}
    </div>
    <QueueActions
      item={current} enterEnabled={enterEnabled} generatedAt={generatedAt}
      onDone={current.resolution === "source" ? undefined : () => onDone(current)}
      onSnooze={() => onSnooze(current)}
      onNote={onNote && current.origin?.kind === "project" ? () => onNote(current) : undefined}
      onSkip={index + 1 < total ? () => onIndexChange(index + 1) : undefined}
    />
  </div>;
}
function QueueActions({ item, enterEnabled, generatedAt, onDone, onSnooze, onNote, onSkip }: {
  item: MessageItem; enterEnabled: boolean; generatedAt: string;
  onDone?: () => void; onSnooze: () => void; onNote?: () => void; onSkip?: () => void;
}) {
  const target = item.action_ref ?? item.evidence_ref;
  const { internal, navigable, go } = useRefAction(target);
  const toast = useToast();

  useEffect(() => {
    if (!enterEnabled) return;
    function onKey(event: KeyboardEvent) {
      if (event.key !== "Enter" || event.metaKey || event.ctrlKey || event.altKey) return;
      const el = event.target as HTMLElement | null;
      if (el && (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "BUTTON" || el.tagName === "A" || el.isContentEditable)) return;
      event.preventDefault();
      go();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [enterEnabled, go]);

  return <div className="oc-queue-actions">
    <button type="button" onClick={go} className="oc-queue-primary action-primary">
      {internal ? "去现场" : navigable ? "去处理" : "取引用"}<kbd className="oc-kbd">↵</kbd>
    </button>
    {onDone ? <button type="button" onClick={onDone} className="oc-btn gap-1.5"><Check size={13} />收起</button>
      : <span className="text-xs" style={{ color: "var(--muted)" }}>在源端解决</span>}
    <button type="button" onClick={onSnooze} className="oc-btn gap-1.5"><Clock size={13} />稍后</button>
    <button type="button" className="oc-btn gap-1.5"
      onClick={() => void copyText(toHandBrief(item, generatedAt)).then((ok) =>
        toast(ok ? { message: "已备好指令", tone: "ok" } : { message: "复制失败", tone: "warn" }))}>
      <Terminal size={13} />备好指令
    </button>
    {onNote && <button type="button" onClick={onNote} className="oc-btn gap-1.5"><PenLine size={13} />记一条</button>}
    {onSkip && <button type="button" onClick={onSkip} className="oc-btn ml-auto gap-1.5">
      下一条<ArrowRight size={13} />
    </button>}
  </div>;
}
