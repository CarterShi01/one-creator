import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import type { SortState } from "../table";

/**
 * A sortable table header.
 *
 * Three details, none of them decoration: a faint bidirectional arrow
 * shows even when unsorted, or a person would have no way to know the
 * column is clickable at all — an affordance problem, not an aesthetic
 * one, and a hover-only icon doesn't solve "it never occurred to me to
 * click it"; aria-sort lets a screen reader announce "sorted ascending by
 * name," the standard accessibility requirement for a table; and the
 * clickable area is the whole cell, not just the 12px icon.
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
