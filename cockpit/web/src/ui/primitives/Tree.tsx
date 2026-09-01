import type { CSSProperties, ReactNode } from "react";
import {
  Button as AriaButton,
  Tree,
  TreeItem,
  TreeItemContent,
  type Key,
} from "react-aria-components";
import { ChevronRight } from "lucide-react";

export interface NavigationTreeItem {
  id: string;
  label: string;
  icon?: ReactNode;
  badge?: ReactNode;
  meta?: ReactNode;
  description?: ReactNode;
  children?: NavigationTreeItem[];
  onAction: () => void;
}

export function NavigationTree({
  items,
  selectedId,
  expandedIds,
  onExpandedChange,
  ariaLabel,
  keyboardNavigationBehavior = "arrow",
}: {
  items: NavigationTreeItem[];
  selectedId?: string;
  expandedIds: Iterable<Key>;
  onExpandedChange: (keys: Set<Key>) => void;
  ariaLabel: string;
  keyboardNavigationBehavior?: "arrow" | "tab";
}) {
  const actionById = new Map<string, () => void>();
  const collectActions = (rows: NavigationTreeItem[]) => {
    for (const item of rows) {
      actionById.set(item.id, item.onAction);
      if (item.children?.length) collectActions(item.children);
    }
  };
  collectActions(items);

  return (
    <Tree
      className="ui-navigation-tree"
      aria-label={ariaLabel}
      selectionMode="single"
      selectionBehavior="replace"
      selectedKeys={selectedId ? new Set([selectedId]) : new Set()}
      expandedKeys={expandedIds}
      onExpandedChange={onExpandedChange}
      onSelectionChange={(keys) => {
        if (keys === "all") return;
        const key = [...keys][0];
        if (key != null) actionById.get(String(key))?.();
      }}
      keyboardNavigationBehavior={keyboardNavigationBehavior}
    >
      {items.map(renderItem)}
    </Tree>
  );
}

function renderItem(item: NavigationTreeItem): ReactNode {
  const hasChildren = Boolean(item.children?.length);
  return (
    <TreeItem
      key={item.id}
      id={item.id}
      textValue={item.label}
      className="ui-navigation-tree-item"
      // Selection handles the first pointer press. onAction covers Enter and
      // activating an already-selected row; duplicate route writes are
      // discarded by the URL layer.
      onAction={item.onAction}
    >
      <TreeItemContent>
        {({ isExpanded, level }) => (
          <div className="ui-navigation-tree-row" style={{ "--tree-level": level } as CSSProperties}>
            <AriaButton
              slot="chevron"
              className="ui-navigation-tree-chevron"
              aria-label={`${isExpanded ? "收起" : "展开"}${item.label}`}
              isDisabled={!hasChildren}
            >
              {hasChildren ? <ChevronRight size={13} aria-hidden="true" /> : <span aria-hidden="true" />}
            </AriaButton>
            <span className="ui-navigation-tree-label">
              {item.icon ? <span className="ui-navigation-tree-icon" aria-hidden="true">{item.icon}</span> : null}
              <span>{item.label}</span>
            </span>
            {item.meta ? <span className="ui-navigation-tree-meta">{item.meta}</span> : null}
            {item.badge ? <span className="ui-navigation-tree-badge">{item.badge}</span> : null}
            {item.description ? <div className="ui-navigation-tree-description">{item.description}</div> : null}
          </div>
        )}
      </TreeItemContent>
      {item.children?.map(renderItem)}
    </TreeItem>
  );
}
