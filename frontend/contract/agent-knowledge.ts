/** One Source Reconciliation contract shared by the Agent Center and Panel. */

export type ReconciliationSelector =
  | { readonly kind: "session"; readonly session_ref: string }
  | { readonly kind: "agent"; readonly agent_ref: string }
  | { readonly kind: "all" }
  | { readonly kind: "upload"; readonly upload_ref?: string };

export interface ReconciliationScope {
  readonly max_sessions?: number;
  readonly max_items_per_session?: number;
  readonly kinds?: readonly string[];
}

export interface ReconciliationTargetPolicy {
  readonly project_ref?: string | null;
  readonly team_candidate?: Readonly<Record<string, unknown>> | null;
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
}

export interface ReconciliationOperation {
  readonly operation_id: string;
  readonly owner: "project" | "team" | "reconciliation";
  readonly action: "write_project_context" | "create_team_draft" | "skip_evidence";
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
  readonly selector: ReconciliationSelector;
  readonly scope: ReconciliationScope;
  readonly target_policy: ReconciliationTargetPolicy;
  readonly state: "collecting" | "awaiting_review" | "applying" | "failed_retriable" | "finalized" | "dismissed" | "aborted";
  readonly revision: number;
  readonly source_summary: readonly Readonly<Record<string, unknown>>[];
  readonly plan_digest: string | null;
  readonly allowed_decisions: readonly string[];
  readonly receipts: readonly Readonly<Record<string, unknown>>[];
  readonly created_at: string;
  readonly updated_at: string;
  readonly plan?: ReconciliationPlan;
  /** The same run read as a session record (newer servers). */
  readonly session?: import("./agent-records.js").AgentSession;
}

export interface AgentKnowledgePage {
  readonly schema_version: "oc.agent-knowledge/1";
  readonly observed_at: string;
  readonly availability: string;
  readonly agents: readonly Readonly<Record<string, unknown>>[];
  readonly sources: readonly AgentKnowledgeSource[];
  readonly projects: readonly Readonly<Record<string, unknown>>[];
  readonly runs: readonly ReconciliationRun[];
  readonly error?: Readonly<Record<string, unknown>>;
}

export interface ReconciliationRequest {
  readonly selector: ReconciliationSelector;
  readonly scope?: ReconciliationScope;
  readonly target_policy?: ReconciliationTargetPolicy;
  readonly idempotency_key: string;
  /** content is at most 64 KiB: a summary and the excerpts worth keeping, never a transcript. */
  readonly upload?: {
    readonly name?: string;
    readonly content: string;
    /** One line, at most 280 characters. */
    readonly summary?: string;
    readonly session_at?: string;
  };
}

export interface ReconciliationDecisionRequest {
  readonly plan_digest: string;
  readonly decision: "approve_exact" | "dismiss" | "request_changes" | "abort";
  readonly idempotency_key?: string;
  readonly target_policy?: ReconciliationTargetPolicy;
}
