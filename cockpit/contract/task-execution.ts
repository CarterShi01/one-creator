import type { ProjectTask } from "./task.js";

export interface TaskSessionBindingView {
  schema_version: string;
  binding_id: string;
  project: string;
  task_id: string;
  provider_session_ref: string;
  provider_agent_ref: string | null;
  origin: "manual_created" | "manual_attached" | "automation" | "legacy_unknown";
  runner_ref: string | null;
  runner_revision: number | null;
  revision: number;
  collaboration_state: "pending" | "active" | "legacy_unknown";
  collaboration_policy: null | {
    policy_id: string; version: number; task_ref: string; task_revision: string;
    context_ref: string; inherited_ref: string; automatic: boolean;
  };
  activated_at: string | null;
  created_at: string;
  released_at: string | null;
}

export interface TaskSessionJoinView {
  binding: TaskSessionBindingView;
  session: null | {
    ref: string; title: string | null; status: string; agent_ref: string | null;
    host_ref: string | null; runner_online: boolean | null; host_online: boolean | null;
    pending_elicitations: number;
  };
  usage: null | {
    input_tokens: number | null; output_tokens: number | null; total_tokens: number | null;
    total_cost_usd: number | null;
  };
  availability?: string;
  error?: { code: string; message: string };
}

export interface TaskExecutionView {
  schema_version: "oc.task-execution/2";
  observed_at: string;
  partial: boolean;
  task: ProjectTask;
  bindings: TaskSessionJoinView[];
  attempts: Array<{
    attempt_id: string; prefect_flow_run_ref: string; task_revision: string;
    task_session_binding_id: string | null; runner_ref: string | null;
    runner_revision: number | null; resolved_hand: string | null;
    resolved_machine_ref: string | null; resolved_agent_ref: string | null;
    resolved_host_ref: string | null; control_mode: string;
    control_revision: number;
    outcome?: "active" | "waiting_human" | "blocked" | "succeeded";
    outcome_reason?: string | null;
    completed_at?: string | null;
  }>;
  resources: {
    availability: string;
    agents: Array<{ ref: string; name: string | null; harness: string | null }>;
    hosts: Array<{ ref: string; name: string | null; online: boolean | null }>;
  };
}

export interface SessionCandidatePage {
  sessions: Array<{
    ref: string; title: string | null; agent_ref: string | null;
    agent_name: string | null; host_ref: string | null; status: string;
    updated_at: number | null; selectable: boolean;
    active_binding: TaskSessionBindingView | null;
  }>;
}
