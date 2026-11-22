import type { MessageView } from "./message";

export type WaitingOn = "you" | "router" | "work" | "done";
export type Autonomy = "relay" | "ask" | "auto";
export type Handling = "record" | "tell" | "ask" | "auto";
export type DecisionOutcome = "relay" | "open_work" | "attach" | "record" | "ignore";
export type SeatHealth = "none" | "paused" | "waiting" | "on" | "absent";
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
}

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

export interface AutomationOverview {
  readonly ok: true;
  readonly schema: "oc.automation-overview/1";
  readonly seat: RouterSeat | null;
  readonly health: SeatHealth;
  readonly definition: RouterDefinition;
  readonly counts: HubTotals;
  readonly modules: ModuleAttention;
  readonly candidates: readonly RouterCandidate[];
  readonly sentence: string;
  readonly observed_at: string;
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
