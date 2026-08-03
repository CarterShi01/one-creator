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
  context: Ref | null;
  context_revision: string | null;
  artifact_index: Ref | null;
  coordinator_role: Ref | null;
  required_roles: Ref[] | null;
  allowed_roles: Ref[] | null;
  preferred_hands: Ref[] | null;
  allowed_hands: Ref[] | null;
  workflow: Ref | null;
  root_card: Ref | null;
  /**
   * 这个活的看板 slug(ADR 0087 修订:一个 WorkItem 一块板)。
   *
   * 为什么单列而不是从 `root_card.href` 里抠:binding 未完成时 `root_card` 是 `null`,
   * 那时**只有它**能定位板;partner 的可见板集合也要靠它重建
   * (`root_card` 在 partner 侧被服务端置空)。
   *
   * `null` = 源没给(旧私域未升级)。存量 WorkItem 这里是**项目板**名 ——
   * Hermes 没有跨板搬卡的原语,所以混合模式是永久的,不是过渡。
   */
  board: string | null;
  execution_surface: Ref | null;
  created_by: Ref | null;
  created_at: string | null;
  updated_at: string | null;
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
