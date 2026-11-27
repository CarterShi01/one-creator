/** Durable human reports, distinct from diagnostic request/operation ids. */
import { record, rejected, type OcReader } from "./reader";
import { spacePath } from "./space-files";

export type ChangeOperationStatus = "open" | "completed" | "partial" | "failed" | "interrupted";
export interface ChangeOperationError {
  readonly type: string;
  readonly message: string;
  readonly committed: boolean;
}
export interface ChangeOperation {
  readonly id: string;
  readonly intent: string;
  readonly actor: string;
  readonly credentialKind: string;
  readonly status: ChangeOperationStatus;
  readonly source: string;
  readonly scope: readonly string[];
  readonly paths: readonly string[];
  readonly startedAt: string;
  readonly updatedAt: string;
  readonly finishedAt: string | null;
  readonly mutationCount: number;
  readonly resourceCount: number;
  readonly changedCount: number;
  readonly noNetChange: boolean;
  readonly interleaved: boolean;
  readonly historyIds: readonly string[];
  readonly ownerHistoryIds: readonly string[];
  readonly errors: readonly ChangeOperationError[];
}
export interface ChangeOperationPage {
  readonly operations: readonly ChangeOperation[];
  readonly nextCursor: string | null;
}
export interface ChangeDelta {
  readonly id: string;
  readonly path: string;
  readonly target: string;
  readonly kind: string;
  readonly resourceRef: string;
  readonly change: string;
  readonly netChange: "none" | "changed" | "unknown";
  readonly interleaved: boolean;
  readonly mutationIds: readonly string[];
  readonly segmentCount: number;
}
export interface ChangeMutation {
  readonly id: string;
  readonly op: string;
  readonly path: string;
  readonly target: string;
  readonly state: string;
  readonly before: string | null;
  readonly after: string | null;
  readonly historyId: string | null;
}
export interface ChangeOperationDetail extends ChangeOperation {
  readonly deltas: readonly ChangeDelta[];
  readonly mutations: readonly ChangeMutation[];
}
export interface ChangeVersionInfo {
  readonly exists: boolean;
  readonly digest: string | null;
  readonly size: number;
  readonly mediaType: string;
  readonly encoding: string;
  readonly newline: string;
  readonly finalNewline: boolean | null;
}
export interface ChangeField {
  readonly path: string;
  readonly change: string;
  readonly beforeExists: boolean;
  readonly afterExists: boolean;
  readonly before: unknown;
  readonly after: unknown;
}
export interface ChangeDiffSegment {
  readonly index: number;
  readonly kind: "text" | "structured" | "binary" | "too_large" | "metadata" | "unavailable";
  readonly before: ChangeVersionInfo | null;
  readonly after: ChangeVersionInfo | null;
  readonly beforePath: string;
  readonly afterPath: string;
  readonly unified: string;
  readonly fields: readonly ChangeField[];
  readonly truncated: boolean;
  readonly reason: string;
}
export interface ChangeDiff {
  readonly operationId: string;
  readonly deltaId: string;
  readonly interleaved: boolean;
  readonly netChange: string;
  readonly segments: readonly ChangeDiffSegment[];
  readonly nextSegment: number | null;
}

const OPERATION_ID = /^op_\d{8}_[a-f0-9]{32}$/;
const MUTATION_ID = /^mut_[a-f0-9]{32}$/;
const STATUSES = new Set(["open", "completed", "partial", "failed", "interrupted"]);
const DIFF_KINDS = new Set(["text", "structured", "binary", "too_large", "metadata", "unavailable"]);
const text = (value: unknown) => typeof value === "string" ? value : "";
const number = (value: unknown) => typeof value === "number" && Number.isFinite(value) && value >= 0 ? value : 0;
const strings = (value: unknown): string[] => Array.isArray(value) ? value.filter((item): item is string => typeof item === "string") : [];

export function normalizeChangeOperation(value: unknown): ChangeOperation | null {
  const row = record(value);
  const id = text(row.id);
  if (!OPERATION_ID.test(id)) return null;
  return {
    id, intent: text(row.intent), actor: text(row.actor), credentialKind: text(row.credential_kind),
    status: STATUSES.has(text(row.status)) ? row.status as ChangeOperationStatus : "interrupted",
    source: text(row.source), scope: strings(row.scope), paths: strings(row.paths),
    startedAt: text(row.started_at), updatedAt: text(row.updated_at),
    finishedAt: text(row.finished_at) || null,
    mutationCount: number(row.mutation_count), resourceCount: number(row.resource_count),
    changedCount: number(row.changed_count), noNetChange: row.no_net_change === true,
    interleaved: row.interleaved === true, historyIds: strings(row.history_ids),
    ownerHistoryIds: strings(row.owner_history_ids),
    errors: Array.isArray(row.errors) ? row.errors.map(record).map((error) => ({
      type: text(error.type), message: text(error.message), committed: error.committed === true,
    })) : [],
  };
}

export function normalizeChangeOperationDetail(value: unknown): ChangeOperationDetail {
  const row = record(record(value).operation);
  const operation = normalizeChangeOperation(row);
  if (!operation) throw rejected(502, "invalid_change_operation");
  return {
    ...operation,
    deltas: Array.isArray(row.deltas) ? row.deltas.map(record).flatMap((delta): ChangeDelta[] => {
      if (!MUTATION_ID.test(text(delta.id))) return [];
      return [{
        id: text(delta.id), path: text(delta.path), target: text(delta.target), kind: text(delta.kind),
        resourceRef: text(delta.resource_ref),
        change: text(delta.change), netChange: delta.net_change === "none" || delta.net_change === "changed" ? delta.net_change : "unknown",
        interleaved: delta.interleaved === true, mutationIds: strings(delta.mutation_ids),
        segmentCount: Array.isArray(delta.segments) ? delta.segments.length : 0,
      }];
    }) : [],
    mutations: Array.isArray(row.mutations) ? row.mutations.map(record).map((mutation) => ({
      id: text(mutation.id), op: text(mutation.op), path: text(mutation.path), target: text(mutation.target),
      state: text(mutation.state), before: text(mutation.before) || null, after: text(mutation.after) || null,
      historyId: text(mutation.history_id) || text(mutation.evidence_id) || null,
    })) : [],
  };
}

function version(value: unknown): ChangeVersionInfo | null {
  if (value == null) return null;
  const row = record(value);
  return {
    exists: row.exists === true, digest: text(row.digest) || null, size: number(row.size),
    mediaType: text(row.media_type), encoding: text(row.encoding), newline: text(row.newline),
    finalNewline: typeof row.final_newline === "boolean" ? row.final_newline : null,
  };
}

export function normalizeChangeDiff(value: unknown): ChangeDiff {
  const row = record(value);
  return {
    operationId: text(row.operation_id), deltaId: text(row.delta_id),
    interleaved: row.interleaved === true, netChange: text(row.net_change),
    nextSegment: typeof row.next_segment === "number" && Number.isInteger(row.next_segment) && row.next_segment >= 0 ? row.next_segment : null,
    segments: Array.isArray(row.segments) ? row.segments.map(record).map((segment): ChangeDiffSegment => ({
      index: number(segment.index),
      kind: DIFF_KINDS.has(text(segment.kind)) ? segment.kind as ChangeDiffSegment["kind"] : "unavailable",
      before: version(segment.before), after: version(segment.after),
      beforePath: text(segment.before_path), afterPath: text(segment.after_path),
      unified: text(segment.unified), truncated: segment.truncated === true, reason: text(segment.reason),
      fields: Array.isArray(segment.fields) ? segment.fields.map(record).map((field) => ({
        path: text(field.path), change: text(field.change),
        beforeExists: field.before_exists === true, afterExists: field.after_exists === true,
        before: field.before, after: field.after,
      })) : [],
    })) : [],
  };
}

export function changeVersionPath(operationId: string, deltaId: string, side: "before" | "after", segment: number): string {
  requireIds(operationId, deltaId);
  requireSegment(segment);
  if (side !== "before" && side !== "after") throw rejected(400, "invalid_version_side");
  return `/v1/change-history/download?${new URLSearchParams({
    operation_id: operationId, delta_id: deltaId, side, segment: String(segment),
  })}`;
}

function requireIds(operationId: string, deltaId?: string): void {
  if (!OPERATION_ID.test(operationId) || (deltaId !== undefined && !MUTATION_ID.test(deltaId))) {
    throw rejected(400, "invalid_change_history_id");
  }
}
function requireSegment(segment: number): void {
  if (!Number.isInteger(segment) || segment < 0) throw rejected(400, "invalid_diff_segment");
}

export async function readChangeOperations(reader: OcReader, path: string, cursor = "", signal?: AbortSignal): Promise<ChangeOperationPage> {
  if (spacePath(path) === null || (cursor && !OPERATION_ID.test(cursor))) throw rejected(400, "invalid_change_history_query");
  const query = new URLSearchParams({ path, limit: "50" });
  if (cursor) query.set("cursor", cursor);
  const value = await reader.get(`/v1/change-history/operations?${query}`, signal);
  if (value == null) throw rejected(404, "change_history_unavailable");
  const row = record(value);
  if (!Array.isArray(row.operations)) throw rejected(502, "invalid_change_history_response");
  return {
    operations: row.operations.flatMap((item) => {
      const operation = normalizeChangeOperation(item);
      return operation ? [operation] : [];
    }),
    nextCursor: text(row.next_cursor) || null,
  };
}

export async function readChangeOperation(reader: OcReader, id: string, signal?: AbortSignal): Promise<ChangeOperationDetail> {
  requireIds(id);
  const value = await reader.get(`/v1/change-history/operation?id=${encodeURIComponent(id)}`, signal);
  if (value == null) throw rejected(404, "change_operation_unavailable");
  return normalizeChangeOperationDetail(value);
}

export async function readChangeDiff(reader: OcReader, operationId: string, deltaId: string,
                                     segment = 0, signal?: AbortSignal): Promise<ChangeDiff> {
  requireIds(operationId, deltaId);
  requireSegment(segment);
  const query = new URLSearchParams({ operation_id: operationId, delta_id: deltaId, segment: String(segment) });
  const value = await reader.get(`/v1/change-history/diff?${query}`, signal);
  if (value == null) throw rejected(404, "change_diff_unavailable");
  const row = record(value);
  if (row.operation_id !== operationId || row.delta_id !== deltaId
      || !Array.isArray(row.segments) || row.segments.length === 0) throw rejected(502, "invalid_change_diff_response");
  return normalizeChangeDiff(value);
}

export const CHANGE_STATUS_LABELS: Readonly<Record<ChangeOperationStatus, string>> = {
  open: "进行中", completed: "已完成", partial: "部分完成", failed: "失败", interrupted: "已中断",
};
