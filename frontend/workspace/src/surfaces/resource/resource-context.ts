import { createContext, useContext } from "react";
import type { OcAction } from "@oc/contract/actions";
import type { ActionTarget, ResourceModule } from "@/query";

/** What the template hands to the parts inside it. */
export interface ResourcePageState {
  readonly module: ResourceModule;
  readonly target?: ActionTarget | undefined;
  /** Copy (Agent action) or run (direct action), exactly like a ribbon click. */
  run(action: OcAction): void;
  /** Paths the object view marks 「新」. */
  readonly fresh: ReadonlySet<string>;
  /** Bring the Review or Activity section of the right rail into view. */
  focusRail(section: "review" | "activity"): void;
}

export const ResourcePageContext = createContext<ResourcePageState | null>(null);

/** The surrounding resource page; null outside one. */
export function useResourcePage(): ResourcePageState | null {
  return useContext(ResourcePageContext);
}
