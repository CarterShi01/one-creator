import type { ReactNode } from "react";
import { ActionIcon } from "@/ui/enterprise";

/**
 * The left column of a detail (resource-experience spec 4.2): a real back
 * arrow to the collection, a search that only filters the tree, and the tree.
 *
 * The arrow goes to the collection this object belongs to (`back.href`), not
 * to whatever the browser history holds, so a detail opened from a link still
 * returns to the right first screen. The tree has no 「全部 …」 row: the arrow
 * is the one way back.
 */
export interface ExplorerSpec {
  /** 「全部项目」 / 「全部团队」 / 「全部 Agent」 / 「返回看板」, and where it goes. */
  readonly back: { readonly label: string; readonly href: string };
  /** Accessible name of the column, e.g. 「项目目录」. */
  readonly label: string;
  readonly search?: {
    readonly value: string;
    readonly onChange: (value: string) => void;
    readonly placeholder: string;
    readonly label: string;
  } | undefined;
  readonly tree: ReactNode;
}

export function ResourceExplorer({ spec, onNavigate }: { readonly spec: ExplorerSpec; readonly onNavigate: (href: string) => void }) {
  const purpose = spec.back.label.startsWith("返回") ? spec.back.label : `返回${spec.back.label}`;
  return <nav className="oc-explorer" aria-label={spec.label}>
    <a className="oc-explorer__back" href={spec.back.href} aria-label={purpose} data-explorer-back=""
      onClick={(event) => {
        if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        onNavigate(spec.back.href);
      }}>
      <ActionIcon name="arrow-left" size={16} /><span>{spec.back.label}</span>
    </a>
    {spec.search ? <label className="oc-explorer__search">
      <ActionIcon name="search" size={14} />
      <input type="search" aria-label={spec.search.label} placeholder={spec.search.placeholder} value={spec.search.value}
        onChange={(event) => spec.search!.onChange(event.target.value)} />
    </label> : null}
    <div className="oc-explorer__tree">{spec.tree}</div>
  </nav>;
}
