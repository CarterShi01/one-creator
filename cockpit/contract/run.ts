import type { Ref } from "./cockpit.js";

export const RUN_STATES = [
  "needs_human",
  "running",
  "waiting_external",
  "stalled",
  "completed",
  "failed",
  "canceled",
  "unknown",
] as const;
export type RunState = (typeof RUN_STATES)[number];

export type BallHolder = "human" | "system" | "external" | "none" | "unknown";

/**
 * Backlog Card + Brain Run 的只读投影。`card_id` 来自 Backlog，`run_id` 来自 oc.db；
 * Cockpit 不生成这两个 ID,也不拥有状态迁移。
 */
export interface BacklogRunSource {
  authority: "backlog";
  card_id: number;
  run_id: number | null;
  board?: string;
}

export interface RunEventProjection {
  id: string;
  kind: string;
  at: string | null;
  summary: string;
  evidence?: Ref;
}

export interface RunProjection {
  source: BacklogRunSource;
  title: string;
  state: RunState;
  holder: BallHolder;
  native_status: "running" | "ready" | "blocked" | "unknown";
  assignee?: string;
  depends_on: number[];
  /** 这张卡完成后直接解锁的子卡；metadata-only。 */
  unlocks: number[];
  last_event: RunEventProjection | null;
  evidence: Ref[];
}
