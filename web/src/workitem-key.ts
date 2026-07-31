import type { WorkItemProjection } from "../../contract/work-item";

/** WorkItem IDs are opaque and remain unparsed across Web deep links. */
export function workItemKey(item: WorkItemProjection): string {
  return item.id;
}