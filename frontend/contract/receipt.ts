import type { Ref } from "./cockpit.js";

export type RecordType = "answer" | "change" | "run" | "task";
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
  resource?: Ref;
}

export type ApprovalSource = `command:/${string}` | `cockpit:${string}`;

/** Exact approval_prepare wire payload. draft_payload is used only for stable hashing; it is not stored. */
export interface ApprovalPrepareRequest {
  source: ApprovalSource;
  confirmation_id?: string;
  confirmation_prefix?: string;
  draft_payload?: Record<string, unknown>;
  target_refs?: string[];
  evidence_refs?: string[];
}

/** approval_prepare returns the exact triplet that must be passed to the next confirmed mutation. */
export interface ApprovalPrepareResponse {
  ok: true;
  approval_ref: string;
  approval_choice: "once";
  approval_source: ApprovalSource;
  confirmation_id: string;
  draft_hash12?: string;
  deduped: boolean;
  record: Record<string, unknown>;
}

/** Exact approval_binding_prepare request; command content is hashed privately, never recorded. */
export interface ApprovalBindingPrepareRequest {
  mutation: string;
  command: Record<string, unknown>;
  target_refs: string[];
  source: ApprovalSource;
  ttl_seconds?: number;
}

export interface ApprovalBindingPrepareResponse extends ApprovalPrepareResponse {
  approval_binding: string;
  command_digest: string;
  expires_at: string;
}
