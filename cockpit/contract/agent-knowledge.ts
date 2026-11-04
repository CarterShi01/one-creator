/** One Source Reconciliation contract shared by the Agent Center and Panel. */

export type ReconciliationSelector =
  | { readonly kind: "session"; readonly session_ref: string }
  | { readonly kind: "agent"; readonly agent_ref: string }
  | { readonly kind: "all" }
  | { readonly kind: "upload"; readonly upload_ref?: string };

export interface ReconciliationScope {
  readonly coverage: "uncovered" | "all_available";
  readonly max_sessions?: number;
  readonly max_items_per_session?: number;
  readonly kinds?: readonly string[];
}

export interface ReconciliationTargetPolicy {
  readonly project_ref?: string | null;
  readonly team_candidate?: Readonly<Record<string, unknown>> | null;
  readonly schedule_candidate?: Readonly<Record<string, unknown>> | null;
}

export interface ReconciliationCoverage {
  readonly source_ref: string;
  readonly committed_item_refs: readonly string[];
  readonly revision: number;
  readonly last_receipt_ref: string | null;
  readonly updated_at: string;
}

export interface AgentKnowledgeSource {
  readonly source_ref: string;
  readonly session_ref: string;
  readonly agent_ref: string | null;
  readonly agent_name: string | null;
  readonly title: string | null;
  readonly status: string | null;
  readonly updated_at: string | number | null;
  readonly observed_at: string | null;
  readonly coverage: ReconciliationCoverage | null;
}

export interface ReconciliationOperation {
  readonly operation_id: string;
  readonly owner: "project" | "team" | "schedule" | "reconciliation";
  readonly action: "write_project_context" | "create_team_draft" | "create_schedule" | "skip_evidence";
  readonly target_ref: string | null;
  readonly payload: Readonly<Record<string, unknown>>;
  readonly evidence_refs: readonly string[];
  readonly reason: string;
}

export interface ReconciliationPlan {
  readonly schema_version: "oc.reconcile-plan/1";
  readonly plan_ref: string;
  readonly run_ref: string;
  readonly plan_digest: string;
  readonly operations: readonly ReconciliationOperation[];
  readonly candidate_coverage: Readonly<Record<string, readonly string[]>>;
  readonly created_at: string;
}

export interface ReconciliationRun {
  readonly schema_version: "oc.reconciliation-view/1";
  readonly run_ref: string;
  readonly binding_ref: string | null;
  readonly selector: ReconciliationSelector;
  readonly scope: ReconciliationScope;
  readonly target_policy: ReconciliationTargetPolicy;
  readonly state: "collecting" | "awaiting_review" | "applying" | "failed_retriable" | "finalized" | "dismissed" | "aborted" | "needs_rebase";
  readonly revision: number;
  readonly source_summary: readonly Readonly<Record<string, unknown>>[];
  readonly plan_digest: string | null;
  readonly allowed_decisions: readonly string[];
  readonly receipts: readonly Readonly<Record<string, unknown>>[];
  readonly created_at: string;
  readonly updated_at: string;
  readonly plan?: ReconciliationPlan;
}

export interface SyncBinding {
  readonly binding_ref: string;
  readonly selector: ReconciliationSelector;
  readonly scope_policy: ReconciliationScope;
  readonly target_policy: ReconciliationTargetPolicy;
  readonly authorization_ref: string;
  readonly state: "active" | "paused" | "revoked";
  readonly trigger: Readonly<Record<string, unknown>>;
  readonly trigger_ref: string | null;
  readonly revision: number;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface AgentKnowledgePage {
  readonly schema_version: "oc.agent-knowledge/1";
  readonly observed_at: string;
  readonly availability: string;
  readonly agents: readonly Readonly<Record<string, unknown>>[];
  readonly sources: readonly AgentKnowledgeSource[];
  readonly projects: readonly Readonly<Record<string, unknown>>[];
  readonly bindings: readonly SyncBinding[];
  readonly runs: readonly ReconciliationRun[];
  readonly error?: Readonly<Record<string, unknown>>;
}

export interface ReconciliationRequest {
  readonly selector: ReconciliationSelector;
  readonly scope?: ReconciliationScope;
  readonly target_policy?: ReconciliationTargetPolicy;
  readonly idempotency_key: string;
  readonly upload?: { readonly name?: string; readonly content: string };
}

export interface ReconciliationDecisionRequest {
  readonly plan_digest: string;
  readonly decision: "approve_exact" | "dismiss" | "request_changes" | "abort";
  readonly idempotency_key?: string;
  readonly target_policy?: ReconciliationTargetPolicy;
}

export interface SyncBindingRequest {
  readonly selector: ReconciliationSelector;
  readonly scope_policy?: ReconciliationScope;
  readonly target_policy?: ReconciliationTargetPolicy;
  readonly authorization_ref: string;
  readonly trigger?: Readonly<Record<string, unknown>>;
  readonly binding_ref?: string;
  readonly expected_revision?: number;
}
