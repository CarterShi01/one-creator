/**
 * Work dispatch: an Agent claims a ready Task under an exclusive lease, reports
 * progress, may ask a person a question, and submits. People watch and steer a
 * held Task. OC runs no scheduler and keeps no Agent session, terminal, files
 * or transcript; these read models are everything OC knows about the work.
 *
 * Owner: `GET /v1/work/lease`, `GET /v1/work/dispatch` and their commands.
 */

export type LeaseState = "active" | "waiting_human" | "succeeded" | "released" | "expired" | "revoked";
export type LeaseDesiredControl = "continue" | "pause" | "wait" | "stop";
export type LeaseControlAction = "stop" | "pause" | "resume" | "steer";

export interface LeaseHolder {
  readonly agent: string;
  readonly label: string;
  readonly key: string;
  /** Present when OC Autopilot holds the Task on one of the person's machines (ADR 0155). */
  readonly machine?: string;
  readonly machine_label?: string;
  readonly slot?: number;
}

export interface LeaseControl {
  readonly desired: LeaseDesiredControl;
  readonly note: string | null;
  readonly pause_reason: string | null;
  readonly revision: number;
}

export interface LeaseQuestion {
  readonly id: string;
  readonly text: string;
  readonly options: readonly string[];
  readonly asked_at: string;
}

export interface LeaseAnswer {
  readonly question_id: string;
  readonly text: string;
  readonly answered_by: string;
  readonly answered_at: string;
  readonly delivered: boolean;
}

export interface LeaseProgress {
  readonly summary: string;
  readonly at: string;
  readonly percent?: number | null;
}

export interface LeaseClose {
  readonly reason: string;
  readonly detail: string | null;
  readonly at: string;
  readonly exhausted?: boolean;
}

export interface Lease {
  readonly lease_id: string;
  /** The Task's Project; null for a Task without one (ADR 0156). */
  readonly project: string | null;
  readonly task_id: string;
  readonly attempt_no: number;
  readonly state: LeaseState;
  readonly expires_at: string;
  readonly holder: LeaseHolder;
  readonly control: LeaseControl;
  readonly control_delivered: boolean;
  readonly question: LeaseQuestion | null;
  readonly answer: LeaseAnswer | null;
  readonly last_progress: LeaseProgress | null;
  readonly close: LeaseClose | null;
  readonly created_at: string;
  readonly updated_at: string;
}

export type LeaseEventKind =
  | "claimed" | "progress" | "asked" | "answered" | "control" | "control_acked"
  | "rejected" | "submitted" | "released" | "expired" | "revoked";

export interface LeaseEvent {
  readonly event_id: string;
  readonly lease_id: string;
  readonly kind: LeaseEventKind;
  readonly actor: string;
  readonly summary: string;
  readonly detail: Readonly<Record<string, unknown>>;
  readonly created_at: string;
}

/** `GET /v1/work/lease?task_id=&project=&limit=`; `project` is optional and must match the Task. */
export interface TaskLeaseView {
  readonly project: string | null;
  readonly task_id: string;
  readonly task_status: string;
  /** The open lease, or null when no Agent holds the Task now. */
  readonly lease: Lease | null;
  /** Every attempt, newest first (the open one included). */
  readonly attempts: readonly Lease[];
  /** Oldest first. */
  readonly timeline: readonly LeaseEvent[];
  readonly observed_at: string;
}

export interface LeaseReceipt {
  readonly ok: boolean;
  readonly lease: Lease;
}

export type AgentReachability = "on_call" | "periodic" | "needs_reminder";
/** `resident` is OC Autopilot: a process on the Agent's machine that starts the Agent itself. */
export type AgentWakeLevel = "resident" | "events" | "provider" | "channel" | "session" | "heartbeat" | "human";

export interface DispatchAgent {
  readonly agent_key: string;
  readonly agent: string;
  readonly label: string;
  readonly wake_detail: string | null;
  readonly projects: readonly string[];
  readonly state: AgentReachability;
  readonly wake_level: AgentWakeLevel;
  readonly heartbeat_minutes: number | null;
  readonly last_seen_at: string | null;
  readonly idle_seconds: number | null;
  readonly last_wake_latency_seconds: number | null;
  readonly probe_pending: boolean;
  readonly machine?: string;
  readonly machine_label?: string;
  /**
   * False for an Agent the person allowed over MCP that has not declared
   * itself yet: its kind, wake level and Projects are unknown and it cannot be
   * probed. Absent from older servers, which listed only registered Agents.
   */
  readonly registered?: boolean;
  /** When the person allowed the connection; only on an unregistered row. */
  readonly connected_at?: string | null;
}

/** A schedule an OC Autopilot keeps on its machine; OC only shows it. */
export interface AutopilotSchedule {
  readonly id: string;
  readonly project: string;
  readonly title: string;
  readonly every: string;
  readonly last_run_at: string | null;
  readonly next_run_at: string | null;
}

export interface DispatchMachineLease {
  readonly lease_id: string;
  readonly project: string | null;
  readonly task_id: string;
  readonly state: LeaseState;
  readonly agent: string;
  readonly slot: number | null;
  readonly last_progress: LeaseProgress | null;
}

/** A machine where OC Autopilot runs, derived from its Agents' presence; not an authority. */
export interface DispatchMachine {
  readonly machine: string;
  readonly label: string;
  readonly online: boolean;
  readonly last_seen_at: string | null;
  readonly version: string;
  readonly agents: readonly string[];
  readonly projects: readonly string[];
  readonly capacity: number;
  readonly schedules: readonly AutopilotSchedule[];
  readonly held: readonly DispatchMachineLease[];
}

export interface DispatchControl {
  readonly scope: string;
  readonly paused: boolean;
  readonly revision: number;
  readonly note: string | null;
  readonly updated_by: string | null;
  readonly updated_at: string | null;
}

/** One dispatch scope; `project: null` is the Tasks without a Project, governed only by the global pause. */
export interface DispatchProject {
  readonly project: string | null;
  readonly paused: boolean;
  readonly accepting: boolean;
  readonly waiting: number;
  readonly oldest_waiting_task: string | null;
}

/** `GET /v1/work/dispatch?project=` */
export interface DispatchOverview {
  readonly paused: boolean;
  readonly control: DispatchControl;
  readonly projects: readonly DispatchProject[];
  readonly held: readonly Lease[];
  readonly agents: readonly DispatchAgent[];
  readonly machines: readonly DispatchMachine[];
  readonly settings: {
    readonly lease_seconds: number;
    readonly report_every_seconds: number;
    readonly unclaimed_after_seconds: number;
  };
  readonly observed_at: string;
}

export interface DispatchPauseRequest {
  readonly paused: boolean;
  readonly project?: string;
  readonly note?: string;
}

export interface DispatchPauseReceipt {
  readonly ok: boolean;
  readonly control: DispatchControl;
}

export interface AgentPingReceipt {
  readonly ok: boolean;
  readonly agent: DispatchAgent;
}
