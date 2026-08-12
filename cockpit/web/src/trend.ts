import { useEffect, useMemo } from "react";
import type { CockpitSnapshot } from "./types";

/**
 * The time dimension — the only sense of "change" in the cockpit.
 *
 * Why this had to exist: every view before this was a snapshot of right
 * now — some hard gates, some reds, some orphans, with nothing able to
 * answer "is this getting better or worse." Almost everything a founder
 * actually needs to decide is a trend question — is blocking piling up, is
 * the same thing turning red over and over. A cockpit with no sense of
 * change is just a checkup form, and a checkup form only needs reading
 * once, while a cockpit needs checking every day.
 *
 * Why this can live on the frontend without breaking the no-second-truth
 * rule: what it stores is not truth, it is this machine's own observation
 * log of the projection — the same nature as the local triage state, with
 * the same self-imposed limits: only a handful of scalars per timestamp,
 * never any message body, name, or path; written only to local storage,
 * never to a bus and never back to the private side; deduplicated by the
 * snapshot's own generation timestamp, so polling the same snapshot
 * repeatedly records it once, or a flat line would be drawn as dense noise.
 *
 * So what it answers is "the last two days as seen by this machine," never
 * "the system's history." The UI must say exactly that, never pass this
 * off as a server-side metric — a real global history is a different
 * module's job.
 */
const KEY = "oc-cockpit:trend:v1";

/** 48 points, roughly 8 hours at the usual push interval, or one to two
 weeks at a few opens per day. */
const MAX_POINTS = 48;

export interface TrendPoint {
  /** The snapshot's own generation timestamp in milliseconds, the
  deduplication key. */
  t: number;
  /** Count of projects needing attention. */
  projects: number;
  /** Team items needing cleanup. */
  team: number;
  /** Infra anomalies. */
  infra: number;
  /** Message count on the deck. */
  messages: number;
  /** Count of unreachable sources. */
  dead: number;
}

export type TrendKey = Exclude<keyof TrendPoint, "t">;

function read(): TrendPoint[] {
  try {
    const raw = localStorage.getItem(KEY);
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return Array.isArray(parsed) ? (parsed as TrendPoint[]) : [];
  } catch {
    return [];
  }
}

function write(points: TrendPoint[]): void {
  try {
    localStorage.setItem(KEY, JSON.stringify(points));
  } catch {
    /* storage full or disabled: trend is an enhancement, not a dependency */
  }
}

function measure(s: CockpitSnapshot): TrendPoint {
  return {
    t: Date.parse(s.generated_at) || Date.now(),
    projects: s.projects.flatMap((g) => g.projects).filter((p) => p.attention).length,
    team: s.team.portal?.health.length ?? 0,
    infra: s.infra.flatMap((g) => g.items).filter((i) => i.health === "red" || (i.critical && !i.presence))
      .length,
    messages: s.messages.length,
    dead: Object.values(s.sources).filter((x) => !x.ok).length,
  };
}

/**
 * Records the current snapshot and returns the full history. Must be
 * called from exactly one place, or the same snapshot gets written
 * repeatedly — deduplication catches it, but the writes are wasted.
 */
export function useTrend(snapshot: CockpitSnapshot | null): TrendPoint[] {
  const point = useMemo(() => (snapshot ? measure(snapshot) : null), [snapshot]);

  useEffect(() => {
    if (!point) return;
    const prev = read();
    if (prev.length > 0 && prev[prev.length - 1].t === point.t) return; // the same snapshot, do not record it again
    write([...prev, point].slice(-MAX_POINTS));
  }, [point]);

  // a single read suffices — this array only changes when the snapshot
  // does, and a snapshot change always triggers a re-render
  return useMemo(() => (point ? read() : []), [point]);
}

/** The delta from the previous observation. null means there is only one
 point, too early to call it a trend. */
export function delta(points: TrendPoint[], key: TrendKey): number | null {
  if (points.length < 2) return null;
  return points[points.length - 1][key] - points[points.length - 2][key];
}
