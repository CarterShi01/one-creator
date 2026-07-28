import type { Ref } from "./cockpit.js";
import type { CommandEnvelope, IntentProposal, RunPlanProposal } from "./interaction.js";
import type { IntentTarget } from "./intent.js";

export type RecordType = "answer" | "change" | "run" | "task";
export type RecordOutcome = "answered" | "degraded" | "applied" | "staged" | "completed" | "failed" | "canceled" | "rejected";

/** metadata-only durable receipt. Body text remains in the referenced authority. */
export interface RecordProjection {
  receipt_id: string;
  type: RecordType;
  at: string;
  actor: string;
  outcome: RecordOutcome;
  targets: Ref[];
  evidence: Ref[];
  memory?: Ref;
}

/** Exact private record_append wire payload. It intentionally has no body/result field. */
export interface RecordAppendRequest {
  receipt_id: string;
  type: RecordType;
  timestamp: string;
  actor: string;
  target_refs: string[];
  outcome: RecordOutcome;
  evidence_refs: string[];
  memory_ref?: string;
}

export type AuditStatus =
  | { state: "recorded"; receipt_id: string; ref: Ref }
  | {
      state: "pending";
      receipt_id: string;
      detail: string;
      record: RecordAppendRequest;
      retry_token: string;
    };

export interface ChangeReceipt {
  type: "change_receipt";
  command: CommandEnvelope;
  intent_id: string;
  target: IntentTarget;
  slug: string;
  state: "applied";
  applied_at: string;
  proposal: IntentProposal;
  result?: unknown;
  evidence: Ref[];
  audit?: AuditStatus;
}

export interface RouteReceipt {
  type: "route_receipt";
  command: CommandEnvelope;
  destination: Ref;
  guide: string;
}

export interface RunReceipt {
  type: "run_receipt";
  command: CommandEnvelope;
  state: "staged";
  project: string;
  card_ids: number[];
  plan: RunPlanProposal;
  staged_at: string;
  result?: unknown;
  evidence: Ref[];
  audit?: AuditStatus;
}

export type ReceiptProjection = ChangeReceipt | RouteReceipt | RunReceipt;
