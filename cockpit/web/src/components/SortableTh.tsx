import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import type { SortState } from "../table";

/**
 * 可排序表头。
 *
 * 三个细节都不是装饰:
 *   · **未排序时也显示一个淡的双向箭头** —— 否则人根本不知道这一列能点(可供性问题,
 *     不是美观问题)。hover 才出现的图标解决不了"我从没想过要点它";
 *   · `aria-sort` 让读屏能念出"按名称升序排列",这是表格 a11y 的规定动作;
 *   · 点击区域是整格,不是那个 12px 的图标。
 */
export function SortableTh({
  label,
  sortKey,
  state,
  onToggle,
  className,
  title,
}: {
  label: string;
  sortKey: string;
  state: SortState;
  onToggle: (key: string) => void;
  className?: string;
  title?: string;
}) {
  const active = state.key === sortKey;
  const ariaSort = active ? (state.dir === "asc" ? "ascending" : "descending") : "none";

  return (
    <th className={className} aria-sort={ariaSort} scope="col">
      <button
        type="button"
        className="oc-th-sort"
        onClick={() => onToggle(sortKey)}
        title={title ?? `按${label}排序`}
      >
        <span className="truncate">{label}</span>
        {active ? (
          state.dir === "asc" ? (
            <ArrowUp size={11} aria-hidden style={{ color: "var(--accent)" }} />
          ) : (
            <ArrowDown size={11} aria-hidden style={{ color: "var(--accent)" }} />
          )
        ) : (
          <ChevronsUpDown size={11} aria-hidden className="oc-th-hint" />
        )}
      </button>
    </th>
  );
}
