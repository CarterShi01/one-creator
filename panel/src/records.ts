import type { BotContext } from "../../contract/consult.js";
import type { Intent } from "../../contract/intent.js";
import type {
  AuditStatus,
  RecordAppendRequest,
} from "../../contract/receipt.js";
import type { RecordedBotAnswer } from "./bot/context.js";
import { signInteraction, verifyInteractionSignature } from "./interaction-signature.js";

const RETRY_DOMAIN = { kind: "record-retry", version: 1 };
const RECORD_SCHEMES = new Set([
  "snapshot", "profile", "intent", "kanban", "repo", "brain-mcp", "memory", "records",
  "semantic", "runlog", "artifact",
]);
const RECORD_SOURCE = /^records:\/\/[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$/;

export type RecordSourceCheck =
  | { ok: true; ref?: string }
  | { ok: false; reason: string };

export function acceptRecordSource(raw: unknown): RecordSourceCheck {
  if (raw == null) return { ok: true };
  if (typeof raw !== "string" || !RECORD_SOURCE.test(raw)) {
    return { ok: false, reason: "source_ref 只允许 records://<receipt-id>,且不能带查询参数" };
  }
  return { ok: true, ref: raw };
}

function unique(values: string[]): string[] {
  return [...new Set(values)];
}

function recordRefs(values: string[]): string[] {
  return unique(values).filter((value) => {
    const match = /^([a-z][a-z0-9+.-]*):\/\/[A-Za-z0-9][A-Za-z0-9._~:/#@+-]{0,497}$/.exec(value);
    return match != null && RECORD_SCHEMES.has(match[1]);
  });
}

export function answerRecord(
  receiptId: string,
  result: RecordedBotAnswer,
  generatedAt: string,
  context?: BotContext,
  timestamp = new Date().toISOString(),
): RecordAppendRequest {
  const target = `cockpit://${context?.view ?? "inbox"}${context?.selection ? `/${context.selection}` : ""}`;
  return {
    receipt_id: receiptId,
    type: "answer",
    timestamp,
    actor: "cockpit",
    target_refs: [target],
    outcome: "answered",
    evidence_refs: recordRefs([
      `snapshot://${generatedAt}`,
      ...(result.semantic_refs ?? []).map((ref) => `semantic://${ref.id}`),
      ...(result.tool_refs ?? []),
      ...result.jumps.map((ref) => ref.href),
    ]),
  };
}

export function signRecordRetry(secret: Buffer, record: RecordAppendRequest): string {
  return signInteraction(secret, RETRY_DOMAIN, record);
}

export function verifyRecordRetry(secret: Buffer, token: unknown, record: unknown): record is RecordAppendRequest {
  return verifyInteractionSignature(secret, token, RETRY_DOMAIN, record);
}

export async function persistRecord(
  record: RecordAppendRequest,
  secret: Buffer,
  append: (record: RecordAppendRequest) => Promise<unknown>,
): Promise<AuditStatus> {
  try {
    const raw = await append(record);
    if (raw == null || typeof raw !== "object" || Array.isArray(raw)) throw new Error("record_append 返回形状不可识别");
    const result = raw as Record<string, unknown>;
    if (result.error) throw new Error(String(result.error));
    const expected = `records://${record.receipt_id}`;
    if (result.ok !== true || result.ref !== expected) throw new Error("record_append 未确认稳定 records ref");
    return {
      state: "recorded",
      receipt_id: record.receipt_id,
      ref: { label: expected, href: expected },
    };
  } catch (error) {
    const detail = (error instanceof Error ? error.message : String(error)).slice(0, 200);
    return {
      state: "pending",
      receipt_id: record.receipt_id,
      detail,
      record,
      retry_token: signRecordRetry(secret, record),
    };
  }
}

export function intentRecord(
  intent: Intent,
  evidence: { href: string }[],
  appliedAt = new Date().toISOString(),
): RecordAppendRequest {
  const slug = intent.slug ?? "unknown";
  return {
    receipt_id: intent.id,
    type: "change",
    timestamp: intent.submitted_at || appliedAt,
    actor: "cockpit",
    target_refs: [`${intent.target}://${slug}`],
    outcome: "applied",
    evidence_refs: recordRefs(evidence.map((ref) => ref.href)),
    ...(intent.target === "memory" ? { memory_ref: `memory://${slug}` } : {}),
  };
}