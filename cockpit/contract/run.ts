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
 * Hermes 看板执行的只读投影。`card_id` / `run_id` 均来自 kanban 真相源;
 * Cockpit 不生成这两个 ID,也不拥有状态迁移。
 */
export interface HermesRunSource {
  authority: "hermes-kanban";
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
  source: HermesRunSource;
  title: string;
  state: RunState;
  holder: BallHolder;
  native_status: "running" | "ready" | "blocked" | "unknown";
  assignee?: string;
  depends_on: number[];
  /** Direct task_link children unlocked by this card; metadata-only, source remains Hermes. */
  unlocks: number[];
  last_event: RunEventProjection | null;
  evidence: Ref[];
}
