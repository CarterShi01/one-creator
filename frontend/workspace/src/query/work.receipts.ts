import type { QueryClient } from "@tanstack/react-query";
import type { ProjectTask } from "@oc/contract/task";
import { queryClient } from "./client";
import { queryKeys } from "./keys";
import { normalizeTask } from "./views/project-tasks";

function record(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

function newerOrEqual(received: string, current: string): boolean {
  if (!/^\d+$/.test(received) || !/^\d+$/.test(current)) return received === current;
  return BigInt(received) >= BigInt(current);
}

/**
 * Adopt the authoritative Task included in a successful write receipt before
 * broad invalidation starts. This closes the interval in which a person can
 * issue a second CAS write with the pre-write revision.
 *
 * Mutation receipts contain the stored Task, while reads additionally derive
 * DAG membership and affair summaries. Keep those read-only projections until
 * the invalidated query replaces them with a fresh full view. A late receipt
 * is never allowed to roll a newer cache entry back.
 */
export function reconcileWorkTaskReceipt(
  receipt: unknown,
  client: QueryClient = queryClient,
): ProjectTask | null {
  const envelope = record(receipt);
  const raw = record(envelope?.task);
  if (!raw) return null;
  const received = normalizeTask(raw);
  if (!received) throw new TypeError("invalid Task mutation receipt");

  const key = queryKeys.work.task(received.id);
  client.setQueryData<ProjectTask>(key, (current) => {
    if (!current) return undefined;
    if (!newerOrEqual(received.revision, current.revision)) return current;
    return {
      ...current,
      ...received,
      dag: "dag" in raw ? received.dag : current.dag,
      ...("affair_summary" in raw
        ? { affair_summary: received.affair_summary }
        : current.affair_summary ? { affair_summary: current.affair_summary } : {}),
      ...("upgrade_required" in raw
        ? { upgrade_required: received.upgrade_required }
        : current.upgrade_required ? { upgrade_required: true as const } : {}),
    };
  });
  return received;
}
