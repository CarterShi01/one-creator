import { useState, type CSSProperties, type KeyboardEvent, type ReactNode } from "react";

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
  readonly className?: string | undefined;
  readonly restorationKey?: string | undefined;
  readonly current?: "page" | "true" | undefined;
  readonly dataAttributes?: Readonly<Record<`data-${string}`, string>>;
}

function expansionGlyph(row: AccessibleTreeRow): string {
  if (!row.expandable) return "·";
  return row.expanded ? "⌄" : "›";
}

export function AccessibleTree({ rows, label, onSelect, onToggle }: {
  readonly rows: readonly AccessibleTreeRow[];
  readonly label: string;
  readonly onSelect: (id: string) => void;
  readonly onToggle: (id: string, expanded: boolean) => void;
}) {
  const [focusedId, setFocusedId] = useState<string>();
  const tabStop = rows.some((row) => row.id === focusedId && !row.disabled)
    ? focusedId
    : rows.find((row) => row.selected && !row.disabled)?.id ?? rows.find((row) => !row.disabled)?.id;
  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const row = (event.target as HTMLElement).closest<HTMLButtonElement>("[data-tree-row]");
    if (!row) return;
    const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>("[data-tree-row]:not(:disabled)")];
    const index = buttons.indexOf(row);
    const item = rows.find((candidate) => candidate.id === row.dataset.treeRow);
    if (!item) return;
    if (event.key === "ArrowDown" || event.key === "ArrowUp" || event.key === "Home" || event.key === "End") {
      event.preventDefault();
      const next = event.key === "Home" ? 0 : event.key === "End" ? buttons.length - 1
        : Math.max(0, Math.min(buttons.length - 1, index + (event.key === "ArrowDown" ? 1 : -1)));
      buttons[next]?.focus();
      return;
    }
    if (event.key === "ArrowRight" && item.expandable) {
      event.preventDefault();
      if (!item.expanded) onToggle(item.id, true);
      else buttons[index + 1]?.focus();
    } else if (event.key === "ArrowLeft") {
      event.preventDefault();
      if (item.expandable && item.expanded) onToggle(item.id, false);
      else {
        for (let cursor = index - 1; cursor >= 0; cursor -= 1) {
          const parent = rows.find((candidate) => candidate.id === buttons[cursor]?.dataset.treeRow);
          if (parent && parent.depth < item.depth) { buttons[cursor]?.focus(); break; }
        }
      }
    } else if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      onSelect(item.id);
    }
  };
  return <div className="oc-accessible-tree" role="tree" aria-label={label} onKeyDown={onKeyDown}>
    {rows.map((row) => <div className="oc-accessible-tree__row" key={row.id} style={{ "--tree-depth": row.depth } as CSSProperties}>
      <button type="button" role="treeitem" className={row.className} data-tree-row={row.id} data-restoration-key={row.restorationKey} {...row.dataAttributes} aria-level={row.depth + 1} aria-expanded={row.expandable ? row.expanded : undefined} aria-selected={row.selected} aria-current={row.current} disabled={row.disabled} tabIndex={row.id === tabStop ? 0 : -1} onFocus={() => setFocusedId(row.id)} onClick={(event) => {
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
    </div>)}
  </div>;
}
