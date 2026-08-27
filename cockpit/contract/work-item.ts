import type { Ref } from "./cockpit.js";

export const WORK_ITEM_KIND_VALUES = [
  "requirement", "feature", "bugfix", "research", "experiment", "decision",
  "operation", "maintenance", "migration", "incident", "security", "compliance",
  "documentation", "refactor", "performance", "quality", "support", "content",
  "growth", "integration", "automation", "deprecation", "procurement", "governance",
] as const;

export const WORK_ITEM_INTENT_VALUES = [
  "build", "repair", "validate", "learn", "decide", "operate", "protect",
  "simplify", "communicate", "grow",
] as const;

export const WORK_ITEM_SOURCE_VALUES = [
  "founder", "customer", "partner", "agent", "monitor", "schedule", "workflow",
  "incident", "external",
] as const;

export const WORK_ITEM_IMPACT_VALUES = ["critical", "high", "medium", "low", "negligible"] as const;
export const WORK_ITEM_URGENCY_VALUES = ["immediate", "soon", "normal", "whenever"] as const;
export const WORK_ITEM_RISK_VALUES = ["critical", "high", "medium", "low", "none"] as const;
export const WORK_ITEM_HORIZON_VALUES = ["today", "this-week", "this-cycle", "this-quarter", "later"] as const;

export interface WorkItemLabels {
  kind?: (typeof WORK_ITEM_KIND_VALUES)[number];
  intent?: (typeof WORK_ITEM_INTENT_VALUES)[number];
  source?: (typeof WORK_ITEM_SOURCE_VALUES)[number];
  impact?: (typeof WORK_ITEM_IMPACT_VALUES)[number];
  urgency?: (typeof WORK_ITEM_URGENCY_VALUES)[number];
  risk?: (typeof WORK_ITEM_RISK_VALUES)[number];
  horizon?: (typeof WORK_ITEM_HORIZON_VALUES)[number];
  tags?: string[];
}

export interface WorkItemCreateLabels extends Required<Omit<WorkItemLabels, "tags">> {
  tags: string[];
}

export const WORK_ITEM_BUSINESS_STATUS = ["active", "accepted", "canceled"] as const;
export type WorkItemBusinessStatus = (typeof WORK_ITEM_BUSINESS_STATUS)[number];

export const WORK_ITEM_EXECUTION_STATE = [
  "pending", "ready", "running", "blocked", "awaiting-acceptance",
  "completed", "canceled", "unknown",
] as const;
export type WorkItemExecutionState = (typeof WORK_ITEM_EXECUTION_STATE)[number];

export const WORK_ITEM_EXCEPTION_KIND = [
  "binding-failed", "graph-unavailable", "blocked-cards", "graph-truncated",
  "unknown-card-status",
] as const;
export type WorkItemExceptionKind = (typeof WORK_ITEM_EXCEPTION_KIND)[number];

export interface WorkItemExecutionSummary {
  total: number | null;
  done: number | null;
  running: number | null;
  blocked: number | null;
  ready: number | null;
  /** false = graph unavailable or truncated; counts must not be read as complete. */
  complete: boolean;
}

export interface WorkItemException {
  kind: WorkItemExceptionKind;
  count: number;
  summary: string;
}

/** Business/context/acceptance projection. Card/DAG/Run remains a separate Board surface. */
export interface WorkItemProjection {
  id: string;
  /** Stable aggregate address used by human control commands. */
  ref?: string;
  /** Server-owned CAS revision; null means this source is too old for writes. */
  revision?: number | null;
  project: Ref;
  title: string;
  objective: string;
  goals: Ref[] | null;
  success: string[] | null;
  constraints: string[] | null;
  labels?: WorkItemLabels;
  business_status: WorkItemBusinessStatus;
  execution_state: WorkItemExecutionState;
  execution_summary: WorkItemExecutionSummary;
  current_roles: Ref[] | null;
  /** null = Hermes cannot identify the concrete Hand; [] = no Hand currently holds work. */
  current_hands: Ref[] | null;
  exceptions: WorkItemException[];
  work_unit: Ref | null;
  artifact_index: Ref | null;
  ledger?: WorkItemLedgerEntry[];
  coordinator_role: Ref | null;
  required_roles: Ref[] | null;
  allowed_roles: Ref[] | null;
  preferred_hands: Ref[] | null;
  allowed_hands: Ref[] | null;
  workflow: Ref | null;
  root_card: Ref | null;
  /**
   * This work's board address, the project/unit path with the scheme
   * stripped.
   *
   * Kept as its own field rather than extracted from root_card's own
   * href: root_card is null while binding isn't complete, and this is the
   * only thing that can locate the board at that point; a non-founder's
   * visible board set must also be rebuilt from it, since root_card is
   * nulled server-side on that side.
   *
   * null means the source is missing or doesn't match the current
   * two-segment board address shape — no compatibility with older board
   * addressing.
   */
  board: string | null;
  execution_surface: Ref | null;
  created_by: Ref | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface WorkItemLedgerEntry {
  ref: string;
  verdict: "met" | "shifted" | "broken" | "new";
  one_line: string;
  evidence_ref: string | null;
  card_ref: string | null;
  acked: boolean;
  at: string;
}

export interface WorkItemUpdateRequest {
  workitem_ref: string;
  expected_revision: number;
  title?: string;
  objective?: string;
  goal_refs?: string[];
  success_criteria?: string[];
  constraints?: string[];
}

export interface WorkItemAcceptRequest {
  workitem_ref: string;
  expected_revision: number;
  artifact_index_ref: string;
}

export interface WorkItemCancelRequest {
  workitem_ref: string;
  expected_revision: number;
}

export interface WorkItemRevisionRequest extends WorkItemCancelRequest {
  feedback: string;
}

export interface WorkItemAcknowledgeRequest extends WorkItemCancelRequest {
  indexes: number[];
}

export interface WorkItemControlResponse {
  ok: true;
  ref: string;
  revision: number;
  state?: WorkItemBusinessStatus;
  receipt?: unknown;
  harvest?: unknown;
  retired?: unknown;
}

export interface WorkItemExecutionPolicy {
  coordinator_role_ref: string | null;
  required_role_refs: string[];
  allowed_role_refs: string[];
  preferred_hand_refs: string[];
  allowed_hand_refs: string[];
  workflow_ref: string | null;
}

/** Founder-only typed input for the Brain `workitem_create` business command. */
export interface WorkItemCreateRequest {
  request_id: string;
  title: string;
  objective: string;
  project_ref: string;
  goal_refs: string[];
  success_criteria: string[];
  constraints: string[];
  labels: WorkItemCreateLabels;
  execution_policy: WorkItemExecutionPolicy;
}

export interface WorkItemCreateResponse {
  id: string;
  business_status: WorkItemBusinessStatus;
}
