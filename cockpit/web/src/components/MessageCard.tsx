import { Check, Clock, Copy, ExternalLink, PenLine } from "lucide-react";
import { RefLink } from "./RefLink";
import { SeverityStripe, SeverityTag } from "./SeverityStripe";
import { useRefAction } from "../useRefAction";
import type { MessageItem } from "../types";

const ORIGIN_KIND_LABEL = { project: "项目", team: "团队", infra: "基础设施", notebook: "笔记" } as const;

export function MessageCard({
  item, selected, onDone, onSnooze, onNote,
}: {
  item: MessageItem;
  selected?: boolean;
  onDone: () => void;
  onSnooze: () => void;
  onNote?: () => void;
}) {
  const target = item.action_ref ?? item.evidence_ref;
  const { navigable, hint, go } = useRefAction(target);
  const guidance = (item.actions ?? []).map((action) => action.label);

  return (
    <article className="oc-card gap-x-3 rounded-[10px] border py-[11px] pr-[13px]"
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
          {item.origin && <span className="oc-tag" title={`归属${ORIGIN_KIND_LABEL[item.origin.kind]}`}>{item.origin.label}</span>}
        </div>
        {item.guide && <div className="mt-1 text-xs" style={{ color: "var(--muted)" }}>{item.guide}</div>}
        {guidance.length > 0 && (
          <p className="oc-controlplane"><span className="oc-eyebrow">可做</span> {guidance.join(" / ")}</p>
        )}
      </div>
      <div className="oc-card-actions">
        <button type="button" onClick={go}
          title={navigable ? `打开 ${target.href}` : `复制 ${target.href}${hint ? ` —— ${hint}` : ""}`}
          className="oc-action-primary-btn action-primary">
          {navigable ? <ExternalLink size={13} aria-hidden /> : <Copy size={13} aria-hidden />}
          {navigable ? "去处理" : "取引用"}
        </button>
        <div className="oc-card-secondary">
          <button type="button" onClick={onDone} className="oc-btn gap-1.5">
            <Check size={13} aria-hidden />收起
          </button>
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
