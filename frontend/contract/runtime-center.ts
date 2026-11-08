export type RuntimeAvailability =
  | "available" | "partial" | "unavailable" | "unauthorized" | "disabled" | "unknown" | "unsupported";

export interface RuntimeSource {
  availability: RuntimeAvailability;
  observed_at: string;
  error?: { code: string; message: string };
  resources?: Record<string, RuntimeAvailability>;
  errors?: Record<string, { availability: RuntimeAvailability; code: string; message: string }>;
}

export interface ProjectWorkspaceView {
  project: string;
  machine_ref: string;
  workspace?: string;
  root_fingerprint?: string;
  verification: "unverified" | "confirmed";
  lifecycle_state: "active" | "retired";
  revision: number;
  workspace_ref?: string;
}

export interface WorkspaceInstanceView {
  workspace_ref: string;
  machine_ref: string;
  workspace: string;
  project: string | null;
  verification: "observed" | "bound";
  lifecycle_state: "active" | "revoked";
  availability: "available" | "stale" | "revoked";
  eligible: boolean;
  observed_by: "oc-agent" | "project-binding" | "operator";
  revision: number;
  first_seen_at: string;
  last_seen_at: string;
  revoked_at?: string | null;
  revoked_by?: string | null;
  revocation_reason?: string | null;
}

export interface WorkspaceInstancePage {
  count: number;
  workspaces: WorkspaceInstanceView[];
  next_cursor: string | null;
}

export interface ProjectSessionStartRequest {
  project: string;
  workspace_ref: string;
  provider_agent_ref: string;
  idempotency_key: string;
}

export interface ProjectSessionStartReceipt {
  schema_version: "oc.project-session-start/1";
  deduped: boolean;
  site_ref: `session://omnigent/${string}`;
  session: {
    ref: string;
    title: string | null;
    status: string;
  };
  context: {
    kind: "project";
    project: string;
    task_id: null;
    workspace_ref: string;
    machine_ref: string;
    agent_ref: string;
    model_override: string | null;
  };
}

export interface AutomationRunnerView {
  runner_ref: string;
  name: string;
  machine_ref: string;
  hand: string;
  profile: string | null;
  agent_ref: string;
  status: "enabled" | "draining" | "disabled";
  availability: "ready" | "unavailable" | "draining" | "disabled";
  availability_reasons: string[];
  max_concurrency: number;
  active_count: number;
  resolved_host_ref: string | null;
  resolved_agent_harness: string | null;
  revision: number;
}

export interface ProjectAutomationPolicyView {
  project: string;
  session_ready: boolean;
  enabled: boolean;
  max_concurrency: number;
  default_runner_ref: string | null;
  revision: number;
  workspace: ProjectWorkspaceView | null;
}

export interface ProjectAutomationReadinessView {
  schema_version: "oc.project-automation-readiness/1";
  observed_at: string;
  project: string;
  policy: ProjectAutomationPolicyView;
  runner: AutomationRunnerView | null;
  ready: boolean;
}

export interface ActiveSessionView {
  ref: string;
  title: string | null;
  status: string;
  /** `completed` is the non-actionable history bucket; inspect attempt.outcome for its original business result. */
  category: "running" | "waiting_human" | "failed" | "resumable" | "completed";
  agent_ref: string | null;
  agent_name: string | null;
  harness: string | null;
  host_ref: string | null;
  machine_ref: string | null;
  machine_name: string | null;
  workspace_ref: string | null;
  workspace_name: string | null;
  runner_online: boolean | null;
  host_online: boolean | null;
  pending_elicitations: number;
  collaboration_mode?: "default" | "plan" | null;
  updated_at: number | null;
  context: {
    kind: "temporary" | "project" | "task";
    project: string | null;
    task_id: string | null;
    origin: "manual" | "manual_created" | "manual_attached" | "automation" | "legacy_unknown";
  };
  binding: null | {
    binding_id: string; project: string; task_id: string;
    origin: "manual_created" | "manual_attached" | "automation" | "legacy_unknown";
    runner_ref: string | null;
  };
  attempt: null | {
    attempt_id: string; prefect_flow_run_ref: string; runner_ref: string | null;
    resolved_hand: string | null; resolved_machine_ref: string | null;
    outcome?: "active" | "waiting_human" | "blocked" | "succeeded";
    outcome_reason?: string | null;
  };
}

export interface ActiveAutomationAttemptView {
  attempt_id: string;
  project: string;
  task_id: string;
  prefect_flow_run_ref: string;
  task_session_binding_id: string | null;
  runner_ref: string | null;
  resolved_machine_ref: string | null;
  resolved_agent_ref: string | null;
  resolved_agent_harness: string | null;
  control_mode: "automation_control" | "takeover_requested" | "human_control" | "return_requested";
  control_revision: number;
  outcome: "active" | "waiting_human" | "blocked" | "succeeded";
  outcome_reason: string | null;
  completed_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface RuntimeCenterPage {
  schema_version: "oc.runtime-center/3";
  observed_at: string;
  partial: boolean;
  summary: {
    automation_worker: string; prefect: string; automation_projects: number;
    confirmed_workspaces: number; available_runners: number; total_runners: number;
    online_hosts: number; running_sessions: number; waiting_human: number; failed: number;
  };
  worker: RuntimeSource & {
    deployments: Array<{ name: string; availability: string; paused?: boolean }>;
    last_scan: null | { state: string; started_at?: string };
  };
  sources: Record<string, RuntimeSource>;
  projects: ProjectAutomationPolicyView[];
  runners: AutomationRunnerView[];
  team: {
    profiles: Array<{ name: string; hand: string; project: string; description: string }>;
    hands: Array<{ name: string; display: string; harnesses: string[] }>;
  };
  resources: {
    agents: Array<{ ref: string; name: string | null; harness: string | null;
      registered: true; routable: boolean; active: boolean }>;
    hosts: Array<{ ref: string; name: string | null; status: string; online: boolean | null;
      active_sessions: number; waiting_human: number }>;
    harnesses: Array<{ ref: string; label: string | null; auth: string | null }>;
  };
  attempts: ActiveAutomationAttemptView[];
  sessions: ActiveSessionView[];
  session_next_cursor: string | null;
}

export type RuntimeRunnerMutation =
  | { action: "create"; runner_ref: string; name: string; machine_ref: string;
      hand: string; profile?: string | null; agent_ref: string; max_concurrency: number;
      status?: "enabled" | "disabled" }
  | { action: "update"; runner_ref: string; expected_revision: number;
      status?: "enabled" | "draining" | "disabled"; max_concurrency?: number;
      machine_ref?: string; hand?: string; profile?: string | null;
      agent_ref?: string; name?: string };
