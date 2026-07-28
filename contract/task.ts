import type { Ref } from "./cockpit.js";
import type { WorkItemLabels } from "./work-item.js";

export const A2A_TASK_STATES = [
  "TASK_STATE_UNSPECIFIED",
  "TASK_STATE_SUBMITTED",
  "TASK_STATE_WORKING",
  "TASK_STATE_INPUT_REQUIRED",
  "TASK_STATE_AUTH_REQUIRED",
  "TASK_STATE_COMPLETED",
  "TASK_STATE_FAILED",
  "TASK_STATE_CANCELED",
  "TASK_STATE_REJECTED",
] as const;

export type A2ATaskState = (typeof A2A_TASK_STATES)[number];

export type TaskSubstate =
  | "queued"
  | "waiting-dependency"
  | "dependency-failed"
  | "stalled"
  | "waiting-agent"
  | "waiting-backend"
  | "waiting-external"
  | "unknown";

export type TaskHolder = "human" | "agent" | "external" | "none" | "unknown";

export type TaskExecutionProjection =
  | { kind: "direct" }
  | { kind: "backend"; backend: Ref; surface?: Ref; nativeEvidence: Ref[] }
  | { kind: "unknown" };

export type AssignedAgentProjection =
  | { state: "known"; ref: Ref }
  | { state: "unknown" };

export type CoordinatorProjection =
  | { state: "known"; ref: Ref }
  | { state: "none" }
  | { state: "unknown" };

export interface TaskNextAction {
  actor: "human" | "agent" | "external";
  label: string;
  guide: string;
  surface?: Ref;
}

export interface TaskAttemptProjection {
  id: string;
  executor: Ref;
  hand?: Ref;
  state: "active" | "closed";
  started_at: string | null;
  heartbeat_at: string | null;
  ended_at: string | null;
  outcome?: string;
}

/** Human-resolution WorkItem represented on the wire by one system-level A2A Task. */
export interface WorkItemProjection {
  id: string;
  context_id: string | null;
  title: string;
  objective?: string;
  labels?: WorkItemLabels;
  project: Ref;
  goals: Ref[] | null;
  state: A2ATaskState;
  substate?: TaskSubstate;
  holder: TaskHolder;
  assigned_agent: AssignedAgentProjection;
  coordinator: CoordinatorProjection;
  success: string[] | null;
  constraints: string[] | null;
  next_action?: TaskNextAction;
  artifacts: Ref[] | null;
  attempt?: TaskAttemptProjection;
  evidence: Ref[];
  updated_at: string | null;
  execution: TaskExecutionProjection;
  legacy: boolean;
}

/** Compatibility name for A2A-facing code; product UI should say WorkItem / 工作项. */
export type TaskProjection = WorkItemProjection;