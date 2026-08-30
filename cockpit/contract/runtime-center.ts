export type RuntimeAvailability =
  | "available" | "partial" | "unavailable" | "unauthorized" | "disabled" | "unknown" | "unsupported";

export interface RuntimeSource {
  availability: RuntimeAvailability;
  observed_at: string;
  error?: { code: string; message: string };
  resources?: Record<string, RuntimeAvailability>;
  errors?: Record<string, { availability: RuntimeAvailability; code: string; message: string }>;
}

export interface AutomationLaneView {
  lane_ref: string;
  name: string;
  agent_ref: string;
  placement_selector: string;
  status: "enabled" | "draining" | "disabled";
  availability: "ready" | "unavailable" | "draining" | "disabled";
  max_concurrency: number;
  allowed_projects: string[];
  active_count: number;
  resolved_host_ref: string | null;
  revision: number;
}

export interface ProjectAutomationPolicyView {
  project: string;
  enabled: boolean;
  default_lane_ref: string | null;
  allowed_lane_refs: string[];
  max_concurrency: number;
  revision: number;
}

export interface ActiveSessionView {
  ref: string;
  title: string | null;
  status: string;
  category: "running" | "waiting_human" | "failed" | "idle";
  agent_ref: string | null;
  host_ref: string | null;
  runner_online: boolean | null;
  host_online: boolean | null;
  pending_elicitations: number;
  updated_at: number | null;
  binding: null | {
    binding_id: string; project: string; task_id: string;
    origin: "manual_created" | "manual_attached" | "automation" | "legacy_unknown";
    lane_ref: string | null;
  };
  attempt: null | { attempt_id: string; prefect_flow_run_ref: string };
}

export interface RuntimeCenterPage {
  schema_version: "oc.runtime-center/1";
  observed_at: string;
  partial: boolean;
  summary: {
    automation_worker: string; prefect: string; automation_projects: number;
    available_lanes: number; total_lanes: number; online_hosts: number;
    running_sessions: number; waiting_human: number; failed: number;
  };
  worker: RuntimeSource & { deployments: Array<{ name: string; availability: string; paused?: boolean }>; last_scan: null | { state: string; started_at?: string } };
  sources: Record<string, RuntimeSource>;
  projects: ProjectAutomationPolicyView[];
  lanes: AutomationLaneView[];
  resources: {
    agents: Array<{ ref: string; name: string | null; harness: string | null;
      registered: true; routable: boolean; active: boolean }>;
    hosts: Array<{ ref: string; name: string | null; status: string; online: boolean | null;
      active_sessions: number; waiting_human: number }>;
    harnesses: Array<{ ref: string; label: string | null; auth: string | null }>;
  };
  sessions: ActiveSessionView[];
}

export type RuntimeLaneMutation =
  | { action: "create"; lane_ref: string; name: string; agent_ref: string;
      placement_selector: string; max_concurrency: number; allowed_projects: string[];
      status?: "enabled" | "disabled" }
  | { action: "update"; lane_ref: string; expected_revision: number;
      status?: "enabled" | "draining" | "disabled"; max_concurrency?: number };
