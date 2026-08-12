import type { WorkItemLabels as WorkItemLabelData } from "../../../contract/work-item";
import {
  presentWorkItemLabels,
  type ControlledWorkItemLabel,
  type WorkItemLabelTone,
} from "../work-item-labels";

const TONE_STYLE: Record<WorkItemLabelTone, { color: string; borderColor: string; background: string }> = {
  crit: { color: "var(--crit)", borderColor: "var(--crit)", background: "var(--crit-ghost)" },
  warn: { color: "var(--warn)", borderColor: "var(--warn)", background: "var(--warn-ghost)" },
  plain: { color: "var(--ink-dim)", borderColor: "var(--line2)", background: "transparent" },
};

/**
 * A work item's classification chips. The `only` prop decides which
 * dimensions surface — a list shows decision dimensions only, and detail
 * groups the full set. Under compact mode, dimension names fall back into
 * the title attribute: a row fits three values but not three key-value pairs.
 *
 * `noteworthyOnly` shows only values that genuinely warrant flagging
 * (critical, high, immediate, soon, today). Normal-tier values shouldn't
 * consume a list row's contrast — chips on every row means nothing stands
 * out. No information is lost: detail still shows the full set, and an
 * unscored marker on a row still distinguishes unlabeled from labeled-but-
 * entirely-normal.
 */
export function WorkItemLabels({
  labels,
  only,
  withTags = false,
  compact = false,
  noteworthyOnly = false,
  ariaLabel = "工作项分类",
}: {
  labels?: WorkItemLabelData;
  only?: ControlledWorkItemLabel[];
  withTags?: boolean;
  compact?: boolean;
  noteworthyOnly?: boolean;
  ariaLabel?: string;
}) {
  const items = presentWorkItemLabels(labels, only)
    .filter((item) => !noteworthyOnly || item.tone !== "plain");
  const tags = withTags ? labels?.tags ?? [] : [];
  if (!items.length && !tags.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5" aria-label={ariaLabel}>
      {items.map((item) => (
        <span key={item.key} className="oc-tag" title={item.label} style={TONE_STYLE[item.tone]}>
          {!compact && <span style={{ color: "var(--muted)" }}>{item.label}:</span>}
          {item.value}
        </span>
      ))}
      {tags.map((tag) => (
        <span key={`tag:${tag}`} className="oc-tag" title="标签" style={TONE_STYLE.plain}>
          #{tag}
        </span>
      ))}
    </div>
  );
}
