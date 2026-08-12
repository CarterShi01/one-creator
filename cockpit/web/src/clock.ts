import { useEffect, useState } from "react";

/**
 * A clock that ticks on its own.
 *
 * Why this is needed: the freshness calculation is a pure function
 * evaluated at render time, and the top bar's relative timestamp only
 * changes when the component re-renders. In offline mode, the polling
 * timer is skipped entirely, so the freshness indicator itself would go
 * stale — permanently frozen at the moment the page opened while
 * pretending to be current. Something whose entire job is answering "is
 * this data fresh" being stale itself is the most ironic thing this
 * interface could do.
 */
export function useNow(intervalMs = 30_000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(t);
  }, [intervalMs]);
  return now;
}

const ABS = new Intl.DateTimeFormat("zh-CN", {
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/**
 * Absolute time. A relative timestamp is fine for a glance, but a decision
 * needs the absolute value — "was that before or after this morning's
 * deploy" is a question relative time can't answer. Both are given
 * together, never one instead of the other.
 */
export function absoluteTime(iso: string): string {
  const ts = Date.parse(iso);
  return Number.isNaN(ts) ? "时间未知" : ABS.format(new Date(ts));
}
