/** Team-owned capability construction records. Provider Sessions remain provider-owned. */
export interface AcquisitionSource {
  readonly id: string; readonly label: string; readonly status: string;
  readonly search: boolean; readonly resolve: boolean;
}
export interface CapabilityChecker {
  readonly id: string; readonly label: string; readonly kind: string;
  readonly status: string; readonly purpose: string; readonly maturity: string;
  readonly authority_ceiling: string;
}
export interface CapabilityCheck {
  readonly provider: string; readonly status: string; readonly summary: string;
}
export interface CapabilityCandidate {
  readonly candidate_id: string; readonly name: string; readonly kind: string;
  readonly source: string; readonly locator: string; readonly url: string;
  readonly description: string; readonly status: string; readonly digest?: string;
  readonly revision?: string; readonly materialization?: string; readonly error?: string | null;
  readonly files: readonly { readonly path: string; readonly bytes: number; readonly preview: string }[];
  readonly checks?: readonly CapabilityCheck[];
}
export interface CapabilityChange {
  readonly change_id: string; readonly revision: number; readonly candidate_id: string;
  readonly change_digest: string; readonly name: string; readonly description: string;
  readonly kind: string; readonly target_role: string; readonly status: string;
  readonly proposal: { readonly operation: string; readonly adaptation?: { readonly files?: readonly string[] } };
  readonly draft_id?: string;
}
export interface TargetValidation {
  readonly validation_id: string; readonly kind: string; readonly change_id?: string;
  readonly change_digest?: string; readonly target_hand?: string;
  readonly provider_run_ref?: string; readonly outcome?: string; readonly status: string;
  readonly summary?: string; readonly evidence_refs?: readonly string[];
}
export interface AcquisitionSummary {
  readonly task_id: string; readonly title: string; readonly brief: string;
  readonly goal: string; readonly target_role: string; readonly status: string;
  readonly stage: string; readonly pending_action: string; readonly updated_at: string;
  readonly candidate_count: number;
  readonly revision: number;
  readonly controller_generation: number;
  readonly assistant: { readonly active_run_id?: string | null; readonly status: string; readonly error?: string };
}
export interface AcquisitionTask extends AcquisitionSummary {
  readonly candidates: readonly CapabilityCandidate[];
  readonly changes: readonly CapabilityChange[];
  readonly validations: readonly TargetValidation[];
  readonly requirements?: readonly { readonly text: string; readonly at: string; readonly by: string }[];
  readonly draft_ids: readonly string[];
  readonly searches: readonly { readonly query: string; readonly at: string; readonly sources: readonly {
    readonly source: string; readonly status: string; readonly count?: number; readonly detail?: string;
  }[] }[];
  readonly events: readonly { readonly kind: string; readonly at: string; readonly by: string }[];
}
export interface AcquisitionResult {
  readonly task: AcquisitionTask; readonly draft_id?: string; readonly created?: boolean;
  readonly assistant?: TeamAssistantRun | { readonly status: string; readonly error?: string };
}
export interface AcquisitionSourcesResult {
  readonly sources: readonly AcquisitionSource[];
  readonly checkers: readonly CapabilityChecker[];
}
export interface TeamAssistantSession {
  readonly id: string; readonly title?: string;
  readonly messages: readonly { readonly id?: string; readonly role: string; readonly content: string }[];
}
export interface TeamAssistantRun {
  readonly run_id: string; readonly session_id?: string; readonly status: string;
  readonly output?: string; readonly error?: string; readonly question?: string;
  readonly pending_approval_id?: string; readonly pending_clarify_id?: string;
}
export interface TeamAssistantDescriptor {
  readonly status: string; readonly detail: string; readonly engine: string;
  readonly instance_id: string; readonly resource_kind: string;
  readonly lifecycle: string; readonly api_only: boolean;
  readonly resident: boolean; readonly mode: string;
}

export interface TeamLearningTask {
  readonly task_id: string; readonly title: string; readonly objective: string;
  readonly source: string; readonly authorization: string; readonly status: "active" | "paused";
  readonly timezone: string;
  readonly cadence: { readonly kind: "daily" | "weekly"; readonly hour: number; readonly minute: number; readonly weekday: number };
  readonly provider_job_id: string; readonly provider_next_run_at?: string | null;
  readonly created_at: string; readonly updated_at: string; readonly created_by: string;
}
export interface TeamLearningRecommendation {
  readonly recommendation_id: string; readonly task_id: string; readonly title: string;
  readonly rationale: string; readonly target_ref: string;
  readonly status: "pending" | "later" | "building" | "dismissed";
  readonly evidence_refs: readonly string[]; readonly batch_ids: readonly string[];
  readonly construction_id?: string | null; readonly created_at: string; readonly updated_at: string;
}
export interface TeamLearningOverview {
  readonly tasks: readonly TeamLearningTask[];
  readonly recommendations: readonly TeamLearningRecommendation[];
  readonly sources: readonly { readonly id: string; readonly label: string; readonly status: string }[];
  readonly scheduler: { readonly name: string; readonly status: string; readonly resident: boolean; readonly detail?: string };
}
