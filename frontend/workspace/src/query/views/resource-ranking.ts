/**
 * The order of a resource's first screen (resource-experience spec 5).
 *
 * Two layers: what needs the person comes first; the rest by how much it was
 * used lately (the usage ledger's decaying score, Contexture ADR 026), then by
 * most recent activity. Without a ledger (switched off, an older server) the
 * score is zero everywhere and the order falls back to recent activity alone.
 * Ties fall back to the object id, so the same data always gives the same order. Each card also gets one plain line saying why it is where it is
 * and a heat for its activity trace; no score is ever shown.
 *
 * The order is frozen for one visit (`mergeFrozen`): refreshed data updates
 * what a card says, never where it stands, until the person asks.
 */
import type { ActivityEntry } from "./resource-activity";
import { whenLabel } from "./resource-activity";
import type { ReviewItem } from "./resource-review";

/** One subject's usage, as `GET /v1/usage` reports it (query/usage.api.ts). */
export interface UsageFacts {
  readonly last_read_at: string | null;
  readonly last_write_at: string | null;
  readonly counts: Readonly<Record<string, { readonly read: number; readonly write: number }>>;
  readonly score: number;
}

export interface RankInput {
  readonly id: string;
  /** How many things wait for the person on this object; > 0 puts it in the first layer. */
  readonly need: number;
  /** Within a layer, lower tiers first (e.g. active before paused). */
  readonly tier?: number;
  /** ISO time of the most recent activity, or null. */
  readonly last: string | null;
  /** Recent use (decaying score); higher first within a layer and tier. */
  readonly score?: number;
}

export type Heat = "hot" | "warm" | "cold";

export interface CardRank {
  readonly id: string;
  readonly heat: Heat;
  /** Why it stands here, e.g. 「2 项待决定 · 昨天有更新」. */
  readonly reason: string;
  /** At most one notable mark, e.g. 「待审」. */
  readonly mark?: string;
}

const time = (value: string | null): number => {
  const parsed = value ? Date.parse(value) : Number.NaN;
  return Number.isNaN(parsed) ? Number.NEGATIVE_INFINITY : parsed;
};

/** Ids in first-screen order. */
export function rankOrder(rows: readonly RankInput[]): readonly string[] {
  return [...rows].sort((a, b) =>
    Number(b.need > 0) - Number(a.need > 0)
    || (a.tier ?? 0) - (b.tier ?? 0)
    || (b.score ?? 0) - (a.score ?? 0)
    || time(b.last) - time(a.last)
    || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0)).map((row) => row.id);
}

/** Hot when something waits; warm when used or active in the last three days; otherwise cold. */
export function heatOf(row: Pick<RankInput, "need" | "last" | "score">, now: Date = new Date()): Heat {
  if (row.need > 0) return "hot";
  if ((row.score ?? 0) >= 1) return "warm";
  const last = time(row.last);
  return Number.isFinite(last) && now.getTime() - last < 3 * 86_400_000 ? "warm" : "cold";
}

/**
 * The order to show: the frozen one with vanished ids dropped and new ids
 * appended, and whether a fresh ranking would differ (「排序有更新」).
 */
export function mergeFrozen(frozen: readonly string[] | null | undefined, fresh: readonly string[]): {
  readonly order: readonly string[]; readonly changed: boolean;
} {
  if (!frozen) return { order: fresh, changed: false };
  const present = new Set(fresh);
  const kept = frozen.filter((id) => present.has(id));
  const known = new Set(kept);
  const order = [...kept, ...fresh.filter((id) => !known.has(id))];
  return { order, changed: order.length !== fresh.length || order.some((id, index) => id !== fresh[index]) };
}

/** The newest activity per object id of one kind. */
export function lastActivityBy(entries: readonly ActivityEntry[], kind: string): ReadonlyMap<string, string> {
  const last = new Map<string, string>();
  for (const entry of entries) {
    for (const object of entry.objects) {
      if (object.kind !== kind) continue;
      const seen = last.get(object.id);
      if (!seen || time(entry.at) > time(seen)) last.set(object.id, entry.at);
    }
  }
  return last;
}

/** How many review items wait per object id of one kind. */
export function waitingBy(items: readonly ReviewItem[], kind: string): ReadonlyMap<string, number> {
  const count = new Map<string, number>();
  for (const item of items) for (const object of item.objects) {
    if (object.kind === kind) count.set(object.id, (count.get(object.id) ?? 0) + 1);
  }
  return count;
}

/** 「今天有更新」「昨天有更新」「3 天前有更新」 or 「2026-11-01 更新」. */
export function updatedPhrase(at: string | null, now: Date = new Date()): string {
  if (!at || !Number.isFinite(time(at))) return "";
  const label = whenLabel(at, now);
  if (label === "刚刚") return "刚刚有更新";
  if (label.startsWith("今天")) return "今天有更新";
  if (label === "昨天" || label.endsWith("天前")) return `${label}有更新`;
  return `${label} 更新`;
}

const join = (...parts: readonly string[]) => parts.filter(Boolean).join(" · ");

/** The newer of two ISO times (either may be missing). */
function newer(a: string | null | undefined, b: string | null | undefined): string | null {
  if (!a) return b ?? null;
  if (!b) return a;
  return time(a) >= time(b) ? a : b;
}

/** 「今天打开过」「本周 5 次」 from the ledger; nothing without it. */
export function usagePhrase(usage: UsageFacts | undefined, now: Date = new Date()): string {
  if (!usage) return "";
  const week = usage.counts["7d"];
  const total = week ? week.read + week.write : 0;
  const opened = usage.last_read_at ? whenLabel(usage.last_read_at, now) : "";
  const openedToday = opened === "刚刚" || opened.startsWith("今天");
  return join(openedToday ? "今天打开过" : "", total >= 2 ? `本周 ${total} 次` : "");
}

export interface ProjectRankInput {
  readonly slug: string;
  readonly status: "active" | "paused" | "archived";
  readonly waiting: number;
  readonly last: string | null;
  /** `project://<slug>` in the usage ledger, when there is one. */
  readonly usage?: UsageFacts | undefined;
}

export function rankProjects(rows: readonly ProjectRankInput[], now: Date = new Date()): {
  readonly order: readonly string[]; readonly ranks: ReadonlyMap<string, CardRank>;
} {
  const tier = { active: 0, paused: 1, archived: 2 } as const;
  const inputs = rows.map((row) => ({ id: row.slug, need: row.waiting, tier: tier[row.status] ?? 1,
    last: newer(row.last, row.usage?.last_write_at), score: row.usage?.score ?? 0 }));
  const ranks = new Map<string, CardRank>();
  for (const row of rows) {
    const last = newer(row.last, row.usage?.last_write_at);
    const reason = join(row.waiting ? `${row.waiting} 项待决定` : "", usagePhrase(row.usage, now), updatedPhrase(last, now),
      row.status === "paused" ? "已暂停" : row.status === "archived" ? "已归档" : "");
    ranks.set(row.slug, { id: row.slug, heat: heatOf({ need: row.waiting, last, score: row.usage?.score ?? 0 }, now),
      reason: reason || "还没有动静", ...(row.waiting ? { mark: "待决定" } : {}) });
  }
  return { order: rankOrder(inputs), ranks };
}

export interface MemberRankInput {
  readonly name: string;
  readonly candidate: boolean;
  /** Team drafts waiting on this member. */
  readonly drafts: number;
  readonly last: string | null;
  /** `team://role/<name>` in the usage ledger, when there is one. */
  readonly usage?: UsageFacts | undefined;
}

export function rankMembers(rows: readonly MemberRankInput[], now: Date = new Date()): {
  readonly order: readonly string[]; readonly ranks: ReadonlyMap<string, CardRank>;
} {
  const inputs = rows.map((row) => ({ id: row.name, need: row.drafts + Number(row.candidate),
    last: newer(row.last, row.usage?.last_write_at), score: row.usage?.score ?? 0 }));
  const ranks = new Map<string, CardRank>();
  for (const row of rows) {
    const need = row.drafts + Number(row.candidate);
    const last = newer(row.last, row.usage?.last_write_at);
    const reason = join(row.candidate ? "等你接纳" : "", row.drafts ? `${row.drafts} 份草案待审` : "", usagePhrase(row.usage, now), updatedPhrase(last, now));
    ranks.set(row.name, { id: row.name, heat: heatOf({ need, last, score: row.usage?.score ?? 0 }, now), reason: reason || "最近没有改动",
      // A candidate's card already says 培养中; only a draft earns a mark.
      ...(row.drafts && !row.candidate ? { mark: "待审" } : {}) });
  }
  return { order: rankOrder(inputs), ranks };
}

export interface AgentRankInput {
  readonly key: string;
  /** Sessions whose filing plan waits for the person. */
  readonly pendingSessions: number;
  /** Last call to OC, or null. */
  readonly lastSeen: string | null;
  readonly idleSeconds: number | null;
}

/** Called OC in the last ten minutes. */
export function agentOnline(row: Pick<AgentRankInput, "idleSeconds">): boolean {
  return row.idleSeconds != null && row.idleSeconds >= 0 && row.idleSeconds < 600;
}

export function rankAgents(rows: readonly AgentRankInput[], now: Date = new Date()): {
  readonly order: readonly string[]; readonly ranks: ReadonlyMap<string, CardRank>;
} {
  const inputs = rows.map((row) => ({ id: row.key, need: row.pendingSessions, tier: agentOnline(row) ? 0 : 1, last: row.lastSeen }));
  const ranks = new Map<string, CardRank>();
  for (const row of rows) {
    const seen = row.lastSeen ? whenLabel(row.lastSeen, now) : "";
    // 「今天 14:20调用」 reads badly; a time or a date gets a space before the verb.
    const at = (verb: string) => seen === "刚刚" ? `刚刚${verb}` : /\d$/.test(seen) ? `${seen} ${verb}` : `${seen}${verb}`;
    const presence = agentOnline(row) ? `在线 · ${at("调用")}` : seen ? at("调用过") : "还没有调用过 OC";
    ranks.set(row.key, {
      id: row.key, heat: row.pendingSessions ? "hot" : agentOnline(row) ? "warm" : "cold",
      reason: join(row.pendingSessions ? `${row.pendingSessions} 段待归档` : "", presence),
      ...(row.pendingSessions ? { mark: "待归档" } : {}),
    });
  }
  return { order: rankOrder(inputs), ranks };
}
