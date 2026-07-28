import type { WorkItemLabels as WorkItemLabelData } from "../../../contract/work-item";
import { presentWorkItemLabels } from "../work-item-labels";

export function WorkItemLabels({ labels, compact = false, limit }: { labels?: WorkItemLabelData; compact?: boolean; limit?: number }) {
  const items = presentWorkItemLabels(labels).slice(0, limit);
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5" aria-label="工作项分类">
      {items.map((item) => (
        <span key={item.key} className="oc-tag" title={item.label}>
          {!compact && <span style={{ color: "var(--muted)" }}>{item.label}:</span>}
          {item.value}
        </span>
      ))}
    </div>
  );
}
