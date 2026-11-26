import type { MouseEvent, ReactNode } from "react";
import { ActionIcon } from "@/ui/enterprise";

/**
 * The left column of a detail (resource-experience spec 4.2): one bar with a
 * back arrow to the collection (it says only 「返回」; its accessible name
 * says where to) and a search that only filters the tree; then the tree.
 *
 * The arrow goes to the collection this object belongs to (`back.href`), not
 * to whatever the browser history holds, so a detail opened from a link still
 * returns to the right first screen. The tree has no 「全部 …」 row: the arrow
 * is the one way back.
 */
export interface ExplorerSpec {
  /** Where 「返回」 goes; `label` names it for assistive technology, e.g. 「全部项目」. */
  readonly back?: { readonly label: string; readonly href: string } | undefined;
  /**
   * A module with no collection screen (Agent) has nothing to go back to: the
   * head of the column is then the one thing a person does here that is not
   * about a listed object, e.g. 「接入 Agent」.
   */
  readonly action?: { readonly label: string; readonly href: string } | undefined;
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
  const { back, action } = spec;
  const go = (href: string) => (event: MouseEvent) => {
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    event.preventDefault();
    onNavigate(href);
  };
  return <nav className="oc-explorer" aria-label={spec.label}>
    <div className="oc-region-bar" data-region="tree">
    {back ? <a className="oc-explorer__back" href={back.href} aria-label={back.label.startsWith("返回") ? back.label : `返回${back.label}`}
      data-explorer-back="" onClick={go(back.href)}>
      <ActionIcon name="arrow-left" size={16} /><span>返回</span>
    </a> : null}
    {action ? <a className="oc-explorer__back" href={action.href} data-explorer-action="" onClick={go(action.href)}>
      <ActionIcon name="plus" size={16} /><span>{action.label}</span>
    </a> : null}
    {spec.search ? <label className="oc-explorer__search">
      <ActionIcon name="search" size={14} />
      <input type="search" aria-label={spec.search.label} placeholder={spec.search.placeholder} value={spec.search.value}
        onChange={(event) => spec.search!.onChange(event.target.value)} />
    </label> : null}
    </div>
    <div className="oc-explorer__tree">{spec.tree}</div>
  </nav>;
}
