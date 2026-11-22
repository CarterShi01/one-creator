
import type {
  AuditStatus,
  RecordAppendRequest,
} from "@oc/contract/receipt";

export async function persistRecord(
  record: RecordAppendRequest,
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
    };
  }
}

/** Append one receipt through the caller's own credential (`POST /v1/receipts`). */
export function appendRecord(
  record: RecordAppendRequest,
  post: (path: string, body: Record<string, unknown>) => Promise<unknown>,
): Promise<AuditStatus> {
  return persistRecord(record, (payload) => post("/v1/receipts", payload as unknown as Record<string, unknown>));
}
