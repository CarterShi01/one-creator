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

/** Founder-only typed input. Panel recompiles this into the OC A2A Task extension. */
export interface WorkItemCreateRequest {
  request_id: string;
  title: string;
  objective: string;
  project_ref: string;
  goal_refs: string[];
  assigned_agent_ref: string;
  success_criteria: string[];
  constraints: string[];
  labels: WorkItemCreateLabels;
}

export interface WorkItemCreateResponse {
  id: string;
  state: string;
}
