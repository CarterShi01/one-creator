import type { Ref } from "./cockpit.js";
import type { RunId } from "./board.js";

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
 * A read-only projection of a backlog card plus a brain run. card_id
 * comes from the backlog, run_id from the runtime database; the cockpit
 * generates neither id and owns no state transition.
 */
export interface BacklogRunSource {
  authority: "backlog";
  card_id: number | string;
  run_id: RunId | null;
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
  depends_on: Array<number | string>;
  /** Child cards this one directly unlocks on completion; metadata-only. */
  unlocks: Array<number | string>;
  last_event: RunEventProjection | null;
  evidence: Ref[];
}
