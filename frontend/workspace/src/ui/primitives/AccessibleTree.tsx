import { useMemo, useState, useSyncExternalStore, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";
import { VirtualList } from "./VirtualList";

export interface AccessibleTreeRow {
  readonly id: string;
  readonly depth: number;
  readonly label: string;
  readonly secondary?: string;
  readonly metadata?: ReactNode;
  readonly expandable?: boolean;
  readonly expanded?: boolean | undefined;
  readonly selected?: boolean;
  readonly disabled?: boolean;
  readonly icon?: ReactNode;
  /** Shown on hover, e.g. a slug that differs from the label. */
  readonly title?: string;
  readonly className?: string | undefined;
  readonly restorationKey?: string | undefined;
  readonly current?: "page" | "true" | undefined;
  readonly dataAttributes?: Readonly<Record<`data-${string}`, string>>;
}

function expansionGlyph(row: AccessibleTreeRow): ReactNode {
  if (!row.expandable) return null;
  return <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.5} strokeLinecap="round"
    strokeLinejoin="round" style={row.expanded ? { transform: "rotate(90deg)" } : undefined}><path d="m9 18 6-6-6-6" /></svg>;
}

/** Rows are 32px under a mouse and 44px under a finger; the virtual list must use the same height as the CSS. */
const FINE = "(hover: hover) and (pointer: fine)";
const subscribeFine = (listener: () => void) => {
  const media = typeof window === "undefined" ? null : window.matchMedia?.(FINE);
  media?.addEventListener?.("change", listener);
  return () => media?.removeEventListener?.("change", listener);
};
const fineNow = () => typeof window !== "undefined" && window.matchMedia?.(FINE).matches === true;

export function AccessibleTree({ rows, label, onSelect, onToggle }: {
  readonly rows: readonly AccessibleTreeRow[];
  readonly label: string;
  readonly onSelect: (id: string) => void;
  readonly onToggle: (id: string, expanded: boolean) => void;
}) {
  const [focusedId, setFocusedId] = useState<string>();
  const [focusIndex, setFocusIndex] = useState<number>();
  const positions = useMemo(() => {
    const parents: string[] = [], counts = new Map<string, number>();
    const values = rows.map((row) => {
      parents.length = row.depth;
      const group = parents.join("\0");
      parents[row.depth] = row.id;
      const position = (counts.get(group) ?? 0) + 1;
      counts.set(group, position);
      return { group, position };
    });
    return values.map((value) => ({ position: value.position, size: counts.get(value.group) }));
  }, [rows]);
  const tabStop = rows.some((row) => row.id === focusedId && !row.disabled)
    ? focusedId
    : rows.find((row) => row.selected && !row.disabled)?.id ?? rows.find((row) => !row.disabled)?.id;
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const row = (event.target as HTMLElement).closest<HTMLButtonElement>("[data-tree-row]");
    if (!row) return;
    const index = rows.findIndex((candidate) => candidate.id === row.dataset.treeRow);
    const item = rows.find((candidate) => candidate.id === row.dataset.treeRow);
    if (!item) return;
    const focus = (next: number) => { if (next >= 0 && next < rows.length) setFocusIndex(next); };
    if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Home" || event.key === "End") {
      event.preventDefault();
      const direction = event.key === "End" || event.key === "ArrowUp" ? -1 : 1;
      let next = event.key === "Home" ? 0 : event.key === "End" ? rows.length - 1 : index + direction;
      while (next >= 0 && next < rows.length && rows[next]?.disabled) next += direction;
      focus(next);
      return;
    }
    if (event.key === "ArrowRight" && item.expandable) {
      event.preventDefault();
      if (!item.expanded) onToggle(item.id, true);
      else focus(index + 1);
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (item.expandable && item.expanded) onToggle(item.id, false);
      else {
        for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
          const parent = rows[cursor];
          if (parent && parent.depth < item.depth && !parent.disabled) { focus(cursor); break; }
        }
      }
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect(item.id);
    }
  };
  const rowSize = useSyncExternalStore(subscribeFine, fineNow, () => false) ? 32 : 44;
  return <VirtualList items={rows} itemKey={(row) => row.id} className="oc-accessible-tree" role="tree" label={label}
    estimateSize={rowSize} focusIndex={focusIndex} onKeyDown={onKeyDown} restorationKey={`tree:${label}`}>
    {(row, index) => <div className="oc-accessible-tree__row" style={{ "--tree-depth": row.depth } as CSSProperties}>
      <button type="button" role="treeitem" className={row.className} title={row.title} data-tree-row={row.id} data-restoration-key={row.restorationKey} {...row.dataAttributes} aria-level={row.depth + 1} aria-posinset={positions[index]?.position} aria-setsize={positions[index]?.size} aria-expanded={row.expandable ? row.expanded : undefined} aria-selected={row.selected} aria-current={row.current} disabled={row.disabled} tabIndex={row.id === tabStop ? 0 : -1} onFocus={() => { setFocusedId(row.id); setFocusIndex(undefined); }} onClick={(event) => {
        if (row.expandable && event.target instanceof Element && event.target.closest("[data-tree-toggle]")) {
          onToggle(row.id, !row.expanded);
          return;
        }
        onSelect(row.id);
      }}>
        <span className="oc-accessible-tree__toggle" data-tree-toggle={row.expandable ? "true" : undefined} aria-hidden>{expansionGlyph(row)}</span>
        <span className="oc-accessible-tree__icon" aria-hidden>{row.icon}</span>
        <span className="oc-accessible-tree__label"><strong>{row.label}</strong>{row.secondary ? <small>{row.secondary}</small> : null}</span>
        {row.metadata ? <span className="oc-accessible-tree__metadata">{row.metadata}</span> : null}
      </button>
    </div>}
  </VirtualList>;
}
