import type { Ref } from "./cockpit.js";

export type RecordType = "answer" | "change" | "run" | "task" | "workitem";
export type RecordOutcome = "answered" | "degraded" | "applied" | "staged" | "completed" | "accepted" | "failed" | "canceled" | "rejected";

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
