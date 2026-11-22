import type { ReactNode } from "react";
import { emptyStateAction, ribbonSentence } from "@/query";
import { useResourcePage } from "./resource-context";
import { useRibbon } from "./resource-data";

/**
 * An empty collection or object: no illustration, just the sentence of the
 * most relevant Agent action and a copy button (design 4.2 空状态). Inside a
 * resource page the copy goes through the page, so the strip appears as for a
 * ribbon click. Nothing is shown when the selection has no Agent action.
 */
export function ResourceEmpty({ title, children }: {
  /** One plain line, e.g. 「还没有项目」. */
  readonly title: string;
  readonly children?: ReactNode;
}) {
  const page = useResourcePage();
  const ribbon = useRibbon(page?.module ?? "project", page?.target);
  const action = page ? emptyStateAction(ribbon.actions) : undefined;
  return <div className="oc-resource-empty">
    <strong>{title}</strong>
    {children}
    {action && page ? <>
      <p>把这句话发给你的任意 Agent：</p>
      <q>{ribbonSentence(action, page.target)}</q>
      <button type="button" className="primary" onClick={() => page.run(action)}>复制这句话</button>
    </> : null}
  </div>;
}

/** 「新」 beside an item an Agent just added or changed (a receipt path of this page). */
export function FreshMark({ path }: { readonly path: string }) {
  const page = useResourcePage();
  return page?.fresh.has(path) ? <span className="oc-resource-new">新</span> : null;
}
