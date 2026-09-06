import { ArrowRight, Check, Clock, Copy, ExternalLink, PenLine } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import { useRefAction } from "../useRefAction";
import type { MessageItem } from "../types";
import { MessageOriginLink } from "./MessageOriginLink";

export function MessageCard({
  item, elementId, selected, onDone, onSnooze, onNote,
}: {
  item: MessageItem;
  elementId?: string;
  selected?: boolean;
  onDone?: () => void;
  onSnooze: () => void;
  onNote?: () => void;
}) {
  const target = item.action_ref ?? item.evidence_ref;
  const { internal, navigable, hint, go } = useRefAction(target);

  return (
    <article id={elementId} className="oc-card gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
      data-selected={selected ? "true" : undefined}
      style={{ borderColor: selected ? "var(--accent-dim)" : "var(--line)",
               background: "var(--panel2)" }}>
      <SeverityStripe severity={item.severity} />
      <div className="min-w-0">
        <SeverityTag severity={item.severity} />
        <div className="my-[3px] font-semibold">{item.summary}</div>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs" style={{ color: "var(--muted)" }}>
          <RefLink refItem={item.evidence_ref} />
          {item.action_ref && <RefLink refItem={item.action_ref} />}
          {item.origin && <MessageOriginLink origin={item.origin} />}
        </div>
        {item.guide && <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>{item.guide}</div>}
      </div>
      <div className="oc-card-actions">
        <button type="button" onClick={go}
          title={navigable ? `打开 ${target.href}` : `复制 ${target.href}${hint ? ` —— ${hint}` : ""}`}
          className="oc-action-primary-btn action-primary">
          {internal ? <ArrowRight size={13} aria-hidden />
            : navigable ? <ExternalLink size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
          {internal ? "去现场" : navigable ? "去处理" : "取引用"}
        </button>
        <div className="oc-card-secondary">
          {onDone ? <button type="button" onClick={onDone} className="oc-btn gap-1.5">
            <Check size={13} aria-hidden />收起
          </button> : <span className="text-xs" style={{ color: "var(--muted)" }}>在源端解决</span>}
          <button type="button" onClick={onSnooze} className="oc-icon-btn" aria-label="稍后再看">
            <Clock size={13} aria-hidden />
          </button>
          {onNote && <button type="button" onClick={onNote} className="oc-icon-btn" aria-label="记到项目记忆">
            <PenLine size={13} aria-hidden />
          </button>}
        </div>
      </div>
    </article>
  );
}
