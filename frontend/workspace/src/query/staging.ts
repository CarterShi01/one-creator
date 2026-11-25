import { useCallback, useEffect, useState, useSyncExternalStore } from "react";
import { useQueryClient, type QueryKey } from "@tanstack/react-query";

/** How long a secondary read waits for a slow primary one before it goes anyway. */
export const SECONDARY_READ_CEILING_MS = 4_000;

/**
 * Whether a page's secondary reads may start: once its primary read has
 * settled (data or error), or after a short ceiling. A first open then asks the
 * server for what the first paint shows before anything else, instead of
 * queueing every read of the page at once. With cached data the primary read
 * is already settled, so nothing is held back. Once open it stays open.
 */
export function useAfterPrimary(primarySettled: boolean, ceilingMs = SECONDARY_READ_CEILING_MS): boolean {
  const [open, setOpen] = useState(primarySettled);
  useEffect(() => {
    if (open) return;
    if (primarySettled) { setOpen(true); return; }
    const timer = setTimeout(() => setOpen(true), ceilingMs);
    return () => clearTimeout(timer);
  }, [open, primarySettled, ceilingMs]);
  return open || primarySettled;
}

/**
 * Whether every read under `prefix` that a mounted component is subscribed to
 * has settled (data or error). False until at least one such read exists, so a
 * page can treat reads issued by its child components as its primary read.
 */
export function useReadsSettled(prefix: QueryKey): boolean {
  const client = useQueryClient();
  const cache = client.getQueryCache();
  const subscribe = useCallback((notify: () => void) => cache.subscribe(notify), [cache]);
  const key = JSON.stringify(prefix);
  const snapshot = useCallback(() => {
    const active = cache.findAll({ queryKey: JSON.parse(key) as QueryKey }).filter((query) => query.isActive());
    return active.length > 0 && active.every((query) => query.state.status !== "pending");
  }, [cache, key]);
  return useSyncExternalStore(subscribe, snapshot, snapshot);
}
