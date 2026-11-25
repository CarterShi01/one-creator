import type { MessageView } from "./message";

export type WaitingOn = "you" | "router" | "work" | "done";
export type Autonomy = "relay" | "ask" | "auto";
export type Handling = "record" | "tell" | "ask" | "auto";
export type DecisionOutcome = "relay" | "open_work" | "attach" | "record" | "ignore";
export type SeatHealth = "none" | "paused" | "waiting" | "on" | "slow" | "absent";
export type AttentionModule = "project" | "work" | "team" | "agent" | "system" | "automation";

export interface MessageType {
  readonly id: string;
  readonly name: string;
  readonly when: string;
  readonly sources: readonly string[];
  readonly handling: Handling;
  readonly project: string;
}

export interface RouterDefinition {
  readonly schema: "oc.automation-definition/1";
  readonly principal_ref: string;
  readonly version: number;
  readonly previous: number | null;
  readonly saved_at: string | null;
  readonly saved_by: string | null;
  readonly direction: string;
  readonly talk: string;
  readonly notes: string;
  readonly autonomy: Autonomy;
  readonly types: readonly MessageType[];
  readonly digest: string;
}

export interface DefinitionVersion {
  readonly version: number;
  readonly previous: number | null;
  readonly saved_at: string;
  readonly saved_by: string;
  readonly autonomy: Autonomy;
  readonly digest: string;
}

export interface RouterSeat {
  readonly schema: "oc.automation-seat/1";
  readonly principal_ref: string;
  readonly client_id: string;
  readonly label: string;
  readonly agent: string;
  readonly state: "on" | "paused";
  readonly created_at: string;
  readonly updated_at: string;
  readonly last_check_in_at: string | null;
  readonly last_wake_at: string | null;
  /** The last few check-ins; the overview turns them into `interval_seconds`. */
  readonly check_ins?: readonly string[];
  readonly revision: number;
}

export interface RouterCandidate {
  readonly client_id: string;
  readonly label: string;
  readonly agent: string;
  readonly last_seen_at: string | null;
  readonly is_router: boolean;
}

export interface Decision {
  readonly schema: "oc.automation-decision/1";
  readonly decision_id: string;
  readonly message_ref: string | null;
  readonly outcome: DecisionOutcome;
  readonly type: string;
  readonly note: string;
  readonly task_ref: string | null;
  readonly confirm: "" | "pending" | "confirmed";
  readonly strength: "explicit" | "inferred";
  readonly quote: string;
  readonly actor: { readonly kind: "router" | "agent" | "person"; readonly client_id: string; readonly label: string };
  readonly definition_version: number;
  readonly created_at: string;
}

/** One message as the person sees it: what it is, and who it is waiting for. */
export interface HubMessage extends MessageView {
  readonly type: { readonly id: string; readonly name: string; readonly handling: Handling };
  readonly module: AttentionModule;
  readonly waiting_on: WaitingOn;
  readonly unseen: boolean;
  readonly decision: Decision | null;
  readonly decisions?: readonly Decision[];
  /** Present when the person can answer it right in the list. */
  readonly answer?: Answerable;
}

export interface AnswerOption { readonly id: string; readonly label: string; }

/** Something a person answers in one click: an Agent's question, a permission, a due schedule. */
export type Answerable =
  | { readonly kind: "question" | "permission"; readonly task_id: string; readonly project: string | null;
      readonly question_id: string; readonly text: string; readonly holder: string; readonly agent: string;
      readonly tool: { readonly kind: string; readonly title: string } | null;
      readonly options: readonly AnswerOption[] }
  | { readonly kind: "schedule"; readonly schedule_id: string; readonly slot: string;
      readonly options: readonly AnswerOption[] };

export interface AttentionCounts { readonly waiting: number; readonly unseen: number; }
export type ModuleAttention = Readonly<Record<AttentionModule, AttentionCounts>>;

export interface Attention {
  readonly ok: true;
  readonly schema: "oc.attention/1";
  readonly items: readonly HubMessage[];
  readonly waiting: number;
  readonly modules: ModuleAttention;
  readonly observed_at: string;
}

export interface HubTotals { readonly you: number; readonly router: number; readonly work: number; readonly unseen: number; }

/** An Agent from the directory that can keep watch, or `other`. */
export interface RouterAgentChoice { readonly id: string; readonly name: string; readonly verified: boolean; }

export interface AutomationOverview {
  readonly ok: true;
  readonly schema: "oc.automation-overview/2";
  readonly seat: RouterSeat | null;
  readonly health: SeatHealth;
  /** Typical gap between the router's recent check-ins; null until there are three. */
  readonly interval_seconds: number | null;
  readonly expected_interval_seconds: number;
  readonly definition: RouterDefinition;
  readonly counts: HubTotals;
  readonly modules: ModuleAttention;
  readonly candidates: readonly RouterCandidate[];
  readonly agents: readonly RouterAgentChoice[];
  /** Connect + go on duty, for a new Agent. `{endpoint}` is filled in by the page. */
  readonly sentence: string;
  /** Go on duty, for an Agent that is already connected. */
  readonly duty_sentence: string;
  /** What to tell a router that is slow or has stopped coming. */
  readonly fix_sentence: string;
  readonly intent: { readonly agent: string; readonly expires_at: string } | null;
  readonly recent: readonly Decision[];
  readonly observed_at: string;
}

export type ScheduleTrigger =
  | { readonly kind: "daily"; readonly at: string }
  | { readonly kind: "weekly"; readonly days: readonly number[]; readonly at: string }
  | { readonly kind: "interval"; readonly minutes: number }
  | { readonly kind: "once"; readonly at: string };

export interface ScheduleRun {
  readonly schedule_id: string;
  readonly slot: string;
  readonly outcome: "task" | "asked" | "missed" | "skipped";
  readonly task_ref: string | null;
  readonly message_ref: string | null;
  readonly settled_at: string;
  readonly settled_by: string;
}

export interface Schedule {
  readonly schedule_id: string;
  readonly name: string;
  readonly what: string;
  readonly acceptance: readonly string[];
  readonly project: string;
  readonly agent: string;
  readonly machine: string;
  readonly trigger: ScheduleTrigger;
  readonly timezone: string;
  readonly mode: "run" | "ask";
  readonly state: "on" | "paused";
  readonly next_due_at: string | null;
  readonly created_by: { readonly kind: "person" | "router"; readonly label: string };
  readonly revision: number;
  /** The trigger in plain words, e.g. 每天 09:00. */
  readonly when: string;
  readonly last_run: ScheduleRun | null;
}

export interface SchedulePage {
  readonly ok: true;
  readonly schema: "oc.automation-schedules/1";
  readonly schedules: readonly Schedule[];
  readonly missed_last_day: number;
  readonly hosting_online: boolean;
  readonly router: SeatHealth;
  readonly observed_at: string;
}

export interface ScheduleDraft {
  readonly schedule_id?: string;
  readonly name?: string;
  readonly what: string;
  readonly trigger: ScheduleTrigger;
  readonly timezone: string;
  readonly mode: "run" | "ask";
  readonly project: string;
  readonly agent?: string;
  readonly machine?: string;
  readonly acceptance?: readonly string[];
}

export interface HubMessagePage {
  readonly ok: true;
  readonly schema: "oc.automation-messages/1";
  readonly messages: readonly HubMessage[];
  readonly count: number;
  readonly truncated: boolean;
  readonly observed_at: string;
}

export interface DefinitionDraft {
  readonly direction: string;
  readonly talk: string;
  readonly notes: string;
  readonly autonomy: Autonomy;
  readonly types: readonly MessageType[];
}

/** How a Task came to be (`GET /v1/automation/task-origin`). */
export interface TaskOrigin {
  readonly decisions: readonly Decision[];
  readonly schedule: { readonly schedule_id: string; readonly slot: string; readonly name: string; readonly when: string } | null;
}
