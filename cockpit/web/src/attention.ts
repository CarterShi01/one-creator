import type { Severity } from "./types";
import type { SpacePage } from "../../contract/experience";
import type { DomainKey } from "./nav";

/**
 * The derivation layer for the fixed-size rule: "only exceptions, never
 * inventory" lands in exactly one place in code here.
 *
 * A domain badge answers only "how many need you," never "how many exist."
 * Any component wanting an inventory count should never source it from here.
 */

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

export function maxSeverity(list: Severity[]): Severity {
  return list.reduce<Severity>((acc, s) => (RANK[s] > RANK[acc] ? s : acc), "ok");
}

/** Sorts by severity descending, preserving the backend's own order within
 a tie — the backend already pre-sorts, and the frontend never re-sorts
 that criterion. */
export function bySeverityDesc<T extends { severity: Severity }>(items: T[]): T[] {
  return [...items].sort((a, b) => RANK[b.severity] - RANK[a.severity]);
}

/**
 * Actionability: the message deck's primary split.
 *
 * Why this replaced origin group as the primary split: group (decision,
 * briefing, workflow, external, infra, cost) answers "where did this come from,"
 * while the first question on opening the deck is always "does this need
 * me to act." Splitting by origin means clicking into all five chips just
 * to find out whether anything in them is blocking on you — five blind
 * clicks. This is exactly PARA's own core cut: actionable versus not.
 *
 * Group is not removed, only demoted to a secondary lens, still available
 * for someone who wants to see only infra.
 *
 * All three tiers are read from the message's own fields, never guessed:
 * decide means waiting on your call — an actionable button is present
 * (approve/reject/unblock), or severity is critical (by definition
 * something blocking you right now), or it's a high-severity decision.
 * This tier is blocked on you specifically. Know means the system is
 * telling you its state and does not need you to act right now (the
 * remaining high/info). Noise means safely ignorable (severity ok).
 *
 * Exactly three tiers, deliberately: a fourth would require learning a
 * classification scheme before the deck becomes usable.
 */
export type Actionability = "decide" | "know" | "noise";

export function actionabilityOf(m: {
  severity: Severity;
  group: string;
  mode?: "action_required" | "update";
  blocking?: boolean;
}): Actionability {
  if (m.mode === "action_required" || m.blocking === true) return "decide";
  if (m.mode === "update") return m.severity === "ok" ? "noise" : "know";
  if (m.severity === "ok") return "noise";
  if (m.severity === "critical") return "decide";
  if (m.severity === "high" && m.group === "decision") return "decide";
  return "know";
}

export interface DomainAttention {
  count: number;
  severity: Severity;
}

/**
 * The count and highest severity of items needing attention per domain;
 * returns null (no badge) when there is nothing.
 *
 * Goals: cards with a non-null attention field. Both altitudes (area and
 * goal) are counted together, since there is only one channel and
 * therefore only one badge — counting them separately would let the badge
 * say one while clicking in shows three. Budget/actual_share are inventory
 * and never enter this count. Sourced from two places: messages, plus
 * locally derived structural gaps (an expired goal, an idle area) — the
 * latter deliberate, so these gaps surface even before the messages
 * pipeline for them exists.
 *
 * Projects: cards with a non-null attention field (running/blocked/ready
 * are inventory and never enter this count).
 *
 * Infra: capability atoms with red health; a red on a load-bearing atom
 * counts as critical, otherwise high.
 *
 * Team: the resource portal's health findings (orphaned resources,
 * under-described roles), all at info severity — they are backlog to clean
 * up, not something blocking right now; marking them higher would leave
 * them permanently lit and dilute genuine critical signals. With no portal
 * connected, team always shows no badge, matching prior behavior.
 */
export function deriveDomainAttention(
  page: SpacePage,
): Record<DomainKey, DomainAttention | null> {
  const goalAttentions = [...(page.areas ?? []), ...(page.goals ?? [])]
    .map((g) => g.attention)
    .filter((a): a is NonNullable<typeof a> => a != null);

  const projectAttentions = page.projects
    .flatMap((g) => g.projects)
    .map((p) => p.attention)
    .filter((a): a is NonNullable<typeof a> => a != null);

  const infraAlerts = page.infra
    .flatMap((g) => g.items)
    .map((i): Severity | null => {
      // matches the same criterion used at the top of the infra domain's own
      // "needs attention" band — otherwise the badge would say one while
      // clicking in shows three, and a badge that stops matching is a badge
      // nobody trusts
      if (i.health === "red") return i.critical ? "critical" : "high";
      if (i.critical && !i.presence) return "high";
      return null;
    })
    .filter((s): s is Severity => s != null);

  const teamHealth = page.team.portal?.health ?? [];

  return {
    goals: goalAttentions.length
      ? { count: goalAttentions.length, severity: maxSeverity(goalAttentions.map((a) => a.severity)) }
      : null,
    projects: projectAttentions.length
      ? { count: projectAttentions.length, severity: maxSeverity(projectAttentions.map((a) => a.severity)) }
      : null,
    team: teamHealth.length
      ? { count: teamHealth.length, severity: maxSeverity(teamHealth.map((h) => h.severity)) }
      : null,
    infra: infraAlerts.length ? { count: infraAlerts.length, severity: maxSeverity(infraAlerts) } : null,
  };
}

/** Page observation freshness: over 30 minutes is treated as possibly stale. */
export const STALE_AFTER_MS = 30 * 60 * 1000;

export function freshness(generatedAt: string, now: number = Date.now()) {
  const ts = Date.parse(generatedAt);
  if (Number.isNaN(ts)) return { stale: true, label: "时间未知" };
  const minutes = Math.max(0, Math.round((now - ts) / 60000));
  const label =
    minutes < 1 ? "刚刚" : minutes < 60 ? `${minutes} 分钟前` : `${Math.floor(minutes / 60)} 小时前`;
  return { stale: now - ts > STALE_AFTER_MS, label };
}

/** Unreachable sources (any entry with ok:false) — reports a count only, never the full list. */
export function deadSources(page: { sources: SpacePage["sources"] }): string[] {
  return Object.entries(page.sources)
    .filter(([, s]) => !s.ok)
    .map(([name]) => name);
}
