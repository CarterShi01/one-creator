import { apiClient } from "./api-client";
import { operationReader } from "./views/client";
import { changeVersionPath, readChangeDiff, readChangeOperation, readChangeOperations } from "./views/change-history";

// Keep these in the existing invalidation family: every original owner event
// and Space watcher still refreshes the report without merging raw SSE events.
export const changeHistoryKeys = {
  list: (path: string) => ["space-files", "change-history", "list", path] as const,
  detail: (id: string) => ["space-files", "change-history", "detail", id] as const,
  diff: (id: string, delta: string, segment: number) => ["space-files", "change-history", "diff", id, delta, segment] as const,
};

export const changeHistoryApi = {
  list: (path: string, signal?: AbortSignal, cursor = "") => readChangeOperations(operationReader(), path, cursor, signal),
  operation: (id: string, signal?: AbortSignal) => readChangeOperation(operationReader(), id, signal),
  diff: (id: string, delta: string, segment = 0, signal?: AbortSignal) => readChangeDiff(operationReader(), id, delta, segment, signal),
  download: (id: string, delta: string, side: "before" | "after", segment: number) =>
    apiClient.bytes(changeVersionPath(id, delta, side, segment)),
};
