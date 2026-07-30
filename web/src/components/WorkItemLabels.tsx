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
 * 工作项分类芯片。`only` 决定放行哪些维度 —— 列表只放决策维度,详情才分组放全量。
 * 维度名(影响/紧迫度…)在 `compact` 下退到 `title`:一行放得下三个值,放不下三对键值。
 *
 * `noteworthyOnly` 只放行**值本身就在喊"看我"**的那些(关键/高/立即/尽快/今天)。
 * 常态值(中/正常/低)不该占列表行的对比度 —— 全表都有芯片 = 没有重点。
 * 信息不丢:详情页仍是全量,而行上的 `未分级` 标记仍然区分"没标"与"标了但都常态"。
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
