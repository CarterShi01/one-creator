import type { WorkItemProjection } from "../../contract/work-item.js";

export type WorkItemLifecycle = "blocked" | "working" | "queued" | "done" | "ended";
export type ActiveLifecycle = "blocked" | "working" | "queued";
export type TerminalLifecycle = "done" | "ended";
export type WorkItemHolder = "human" | "system";

export const ACTIVE_LIFECYCLES: ActiveLifecycle[] = ["blocked", "working", "queued"];
export const TERMINAL_LIFECYCLES: TerminalLifecycle[] = ["done", "ended"];
export const HOLDERS: WorkItemHolder[] = ["human", "system"];

export const LIFECYCLE_LABEL: Record<WorkItemLifecycle, string> = {
  blocked: "阻塞",
  working: "进行中",
  queued: "待启动",
  done: "已完成",
  ended: "已终止",
};

export const HOLDER_LABEL: Record<WorkItemHolder, string> = {
  human: "等我",
  system: "系统",
};

export type WorkItemCell =
  | { lifecycle: ActiveLifecycle; holder: WorkItemHolder }
  | { lifecycle: TerminalLifecycle }
  | null;

function lifecycleOf(item: WorkItemProjection): WorkItemLifecycle | null {
  switch (item.execution_state) {
    case "pending":
    case "ready":
      return "queued";
    case "running":
      return "working";
    case "blocked":
    case "awaiting-acceptance":
      return "blocked";
    case "completed":
      return "done";
    case "canceled":
      return "ended";
    default:
      return null;
  }
}

export function workItemCell(item: WorkItemProjection): WorkItemCell {
  const lifecycle = lifecycleOf(item);
  if (lifecycle == null) return null;
  if (lifecycle === "done" || lifecycle === "ended") return { lifecycle };
  return { lifecycle, holder: lifecycle === "blocked" ? "human" : "system" };
}

export type LifecycleFilter = WorkItemLifecycle | "unknown";

export function isLifecycleFilter(value: string): value is LifecycleFilter {
  return value === "unknown"
    || (ACTIVE_LIFECYCLES as string[]).includes(value)
    || (TERMINAL_LIFECYCLES as string[]).includes(value);
}

export function isHolderFilter(value: string): value is WorkItemHolder {
  return (HOLDERS as string[]).includes(value);
}

export type LifecycleLens = LifecycleFilter | "open";

export function lifecycleLensOf(item: WorkItemProjection): LifecycleFilter {
  const cell = workItemCell(item);
  return cell === null ? "unknown" : cell.lifecycle;
}

export function holderOf(item: WorkItemProjection): WorkItemHolder | null {
  const cell = workItemCell(item);
  return cell !== null && "holder" in cell ? cell.holder : null;
}

export function matchesLifecycleLens(item: WorkItemProjection, lens: LifecycleLens): boolean {
  const key = lifecycleLensOf(item);
  if (lens === "open") return key !== "done" && key !== "ended";
  return key === lens;
}
