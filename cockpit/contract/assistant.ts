/** Browser contract for the unique Resident Hermes assistant. */

export type AssistantRunStatus =
  | "queued"
  | "running"
  | "awaiting_approval"
  | "awaiting_clarification"
  | "cancelling"
  | "completed"
  | "failed"
  | "cancelled"
  | "unknown";

export interface AssistantRun {
  ok?: boolean;
  run_id: string;
  session_id: string;
  status: AssistantRunStatus | string;
  last_event_id?: string | null;
  terminal_state?: string | null;
  active_controls?: string[];
  pending_approval_id?: string | null;
  pending_clarification_id?: string | null;
}

export interface AssistantEvent {
  event?: string;
  type?: string;
  event_id?: string;
  id?: string;
  seq?: number;
  run_id?: string;
  session_id?: string;
  terminal?: boolean;
  payload?: Record<string, unknown>;
  [key: string]: unknown;
}

export interface AssistantSession {
  id: string;
  title?: string | null;
  preview?: string | null;
  updated_at?: string | number | null;
  messages?: unknown[];
  [key: string]: unknown;
}

export type AssistantApprovalChoice = "once" | "session" | "always" | "deny";
export type AssistantMessageMode = "steer" | "queue";

export const ASSISTANT_TERMINAL_STATUSES = ["completed", "failed", "cancelled"] as const;
