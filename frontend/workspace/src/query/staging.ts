import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { useQueryClient, type QueryKey } from "@tanstack/react-query";

/**
 * Staging of a first open. The server answers reads one after another, so on
 * a window with nothing cached the order of reads is the order things appear.
 * A page reads what its first paint shows first; the rest (rails, badges,
 * labels) follows once that has answered, or after a short ceiling. With cached
 * data every primary read is already settled and nothing is held back.
 */

/** How long a secondary read waits for a slow primary one before it goes anyway. */
export const SECONDARY_READ_CEILING_MS = 4_000;

let firstPaint = false;
const firstPaintListeners = new Set<() => void>();

/** Some page has shown its primary content: shell-wide secondary reads may start. */
export function announceFirstPaint(): void {
  if (firstPaint) return;
  firstPaint = true;
  for (const listener of [...firstPaintListeners]) listener();
}

function observeFirstPaint(listener: () => void): () => void {
  firstPaintListeners.add(listener);
  return () => { firstPaintListeners.delete(listener); };
}

/** Test seam: forget that a page has painted. */
export function resetFirstPaintForTest(): void { firstPaint = false; }

function useCeiling(open: boolean, ceilingMs: number): boolean {
  const [elapsed, setElapsed] = useState(false);
  useEffect(() => {
    if (open || elapsed) return;
    const timer = setTimeout(() => setElapsed(true), ceilingMs);
    return () => clearTimeout(timer);
  }, [open, elapsed, ceilingMs]);
  return elapsed;
}

/**
 * Whether a page's secondary reads may start: once its primary read has
 * settled (data or error), or after the ceiling. Once open it stays open.
 */
export function useAfterPrimary(primarySettled: boolean, ceilingMs = SECONDARY_READ_CEILING_MS): boolean {
  const [settled, setSettled] = useState(primarySettled);
  useEffect(() => {
    if (!primarySettled) return;
    setSettled(true);
    announceFirstPaint();
  }, [primarySettled]);
  const elapsed = useCeiling(settled || primarySettled, ceilingMs);
  return settled || primarySettled || elapsed;
}

/**
 * Whether shell-wide secondary reads (the attention bell, navigation marks)
 * may start: once any page has shown its primary content, or after the ceiling.
 */
export function useAfterFirstPaint(ceilingMs = SECONDARY_READ_CEILING_MS): boolean {
  const painted = useSyncExternalStore(observeFirstPaint, () => firstPaint, () => firstPaint);
  const elapsed = useCeiling(painted, ceilingMs);
  return painted || elapsed;
}

/**
 * Whether every read under `prefix` that a mounted component is subscribed to
 * has settled (data or error). False until at least one such read exists, so a
 * page can treat reads issued by its child components as its primary read.
 */
export function useReadsSettled(prefix: QueryKey): boolean {
  const client = useQueryClient();
  const cache = client.getQueryCache();
  const subscribe = useCallback((notify: () => void) => {
    let live = true;
    let scheduled = false;
    const unsubscribe = cache.subscribe(() => {
      if (scheduled) return;
      scheduled = true;
      // A child can add its first query while React is rendering that child.
      // QueryCache publishes synchronously, but notifying the parent external-
      // store subscriber in that render produces a cross-component update.
      // Coalesce those publications after the current stack; React rechecks
      // the snapshot on subscribe and after every notification.
      queueMicrotask(() => {
        scheduled = false;
        if (live) notify();
      });
    });
    return () => { live = false; unsubscribe(); };
  }, [cache]);
  const key = JSON.stringify(prefix);
  const snapshot = useCallback(() => {
    const active = cache.findAll({ queryKey: JSON.parse(key) as QueryKey }).filter((query) => query.isActive());
    return active.length > 0 && active.every((query) => query.state.status !== "pending");
  }, [cache, key]);
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}
