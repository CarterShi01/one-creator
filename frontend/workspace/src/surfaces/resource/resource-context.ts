import { createContext, useContext } from "react";
import type { OcAction } from "@oc/contract/actions";
import type { ActionTarget, ActivityEntry, ResourceModule, ReviewItem } from "@/query";

/** What the template hands to the parts inside it. */
export interface ResourcePageState {
  readonly module: ResourceModule;
  readonly target?: ActionTarget | undefined;
  /** Copy (Agent action, optionally one of its ways) or run (direct action), exactly like a ribbon click. */
  run(action: OcAction, variant?: string): void;
  /** Paths the object view marks 「新」. */
  readonly fresh: ReadonlySet<string>;
  /** The module was entered afresh: its first screen starts from a new order (spec 4.3). */
  readonly visitFresh: boolean;
  /** Items waiting for the person on this page's scope (the rail's 等你决定). */
  readonly review: readonly ReviewItem[];
  /** The rail's 改动记录, newest first. */
  readonly activity: readonly ActivityEntry[];
  /** Bring the Review or Activity section of the right rail into view. */
  focusRail(section: "review" | "activity"): void;
}

export const ResourcePageContext = createContext<ResourcePageState | null>(null);

/** The surrounding resource page; null outside one. */
export function useResourcePage(): ResourcePageState | null {
  return useContext(ResourcePageContext);
}
