import type { InfraCapability, InfraGroup, Severity } from "../../types";

/**
 * The infra domain has two orthogonal dimensions, deliberately never merged
 * into one tree.
 *
 * Category is the capacity view — "what cards can I play": machine,
 * hardware, hand, mechanism, account. Layer is the topology view — "where
 * does it sit in the system": from the host layer up to the data layer.
 *
 * The same capability atom sits on both dimensions at once. So the right
 * interface is not "pick one dimension and build a tree," it is the same
 * table regrouped two ways.
 */

export const BUCKET_ORDER = ["机器", "手", "机制", "硬件", "账号"] as const;

/** A one-line definition of each category, kept in a tooltip rather than on the page. */
export const BUCKET_HINT: Record<string, string> = {
  机器: "能调动的计算节点(machine)",
  硬件: "物理设备,坏了要动手(hardware)",
  手: "具体执行席位(hand):某个 Engine 在某台 Machine 上的实例",
  机制: "脑自己的机制(mechanism),按功能域再分",
  账号: "凭证 / 额度 / 配额(account)",
};

/**
 * The five-layer topology, bottom to top. Order is fixed: it is the actual
 * dependency order, and a lower layer failing takes everything above it
 * down — the ordering itself is information.
 */
export const LAYER_ORDER = ["host", "compose", "in-container", "remote-node", "data-store"] as const;

export const LAYER_LABEL: Record<string, string> = {
  host: "L0 宿主",
  compose: "L1 容器栈",
  "in-container": "L2 容器内",
  "remote-node": "L3 跨机节点",
  "data-store": "L4 数据",
};

export const LAYER_HINT: Record<string, string> = {
  host: "宿主上的东西:docker daemon / tailscale / crontab / nginx",
  compose: "docker-compose 起的服务",
  "in-container": "容器内部的调度:gateway / 原生 cron / dispatcher",
  "remote-node": "跨机节点与外部的手",
  "data-store": "状态与凭证落在哪儿",
};

export interface InfraRow extends InfraCapability {
  bucket: string;
}

export function flatten(groups: InfraGroup[]): InfraRow[] {
  return groups.flatMap((g) => g.items.map((item) => ({ ...item, bucket: g.category })));
}

/**
 * Whether one atom currently needs attention.
 *
 * Red means broken — critical if load-bearing, high otherwise. Load-bearing
 * but absent means declared but not actually present, also an anomaly, just
 * a chronic one. Everything else, including skip, does not consume
 * attention — skip is not broken, it means the health checker cannot reach
 * it (a different machine or an external hand). It used to be folded in
 * alongside ok, which made two whole categories disappear from the page.
 */
export function rowSeverity(row: InfraRow): Severity | null {
  if (row.health === "red") return row.critical ? "critical" : "high";
  if (row.health === "unknown" && row.critical) return "high";
  if (row.critical && !row.presence) return "high";
  // load-bearing with zero expectations attached — not "currently broken,"
  // but "you would not know if it broke"
  if (row.critical && (row.expectations?.length ?? 0) === 0) return "high";
  return null;
}

/**
 * The alert band. Within the same severity, rank by blast radius —
 * severity alone cannot answer "fix which one first."
 *
 * Two components can both be red yet be nowhere near equally bad — one may
 * fail every model call, the other nothing critical. Ranked by the number
 * of capabilities disabled, not the number of reachable nodes: many
 * components run on the same single host, so node count has no
 * discriminating power, while capability is what a person actually loses.
 */
export function exceptions(rows: InfraRow[]): { row: InfraRow; severity: Severity }[] {
  const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };
  return rows
    .map((row) => ({ row, severity: rowSeverity(row) }))
    .filter((x): x is { row: InfraRow; severity: Severity } => x.severity != null)
    .sort((a, b) =>
      RANK[b.severity] - RANK[a.severity]
      || (b.row.impacted_capabilities?.length ?? 0) - (a.row.impacted_capabilities?.length ?? 0)
      || a.row.name.localeCompare(b.row.name));
}

/**
 * A row for the fourth lens: "what can my hands actually use right now."
 *
 * This view's question is "what can I command," but the first three lenses
 * all answer in terms of components, while what a founder actually commands
 * is capability. The bridge is the backed-by edge: a capability with a live
 * transport necessarily maps to an infra object, and that object failing
 * silently disables the capability.
 *
 * Neither the roster nor the catalog can answer this — they say what is
 * bound, not whether it works.
 */
export interface BackingRow {
  capability: string;
  backing: InfraRow;
}

export function backingRows(rows: InfraRow[]): BackingRow[] {
  return rows
    .flatMap((row) => (row.impacted_capabilities ?? []).map((capability) => ({ capability, backing: row })))
    .sort((a, b) =>
      (HEALTH_RANK[b.backing.health] ?? 0) - (HEALTH_RANK[a.backing.health] ?? 0)
      || a.capability.localeCompare(b.capability));
}

/** Health sorting ranks by "how broken," not alphabetically — what a
 person wants is the red ones surfaced first, shared between the table
 sort and the backend lens. */
export const HEALTH_RANK: Record<string, number> = { red: 3, unknown: 2, skip: 1, ok: 0 };

/**
 * The four tiers for the third lens, "which card is missing" — the gap-card
 * concept applied to the infra channel.
 *
 * The first two lenses (by category, by layer) both answer "what do I
 * have"; this one answers "what am I missing." These are not two orderings
 * of the same question — in the first two lenses, a gap can only be found
 * by a person scanning dozens of rows by hand, and something nobody is
 * looking for might as well not exist.
 *
 * All four tiers are read straight from the atom's own fields, never
 * inferred: absent means declared but not actually present; broken means
 * present but failing its health check; unverified means zero expectations
 * attached — not broken, but unwatched, the tier most easily mistaken for
 * ok; unrecoverable means load-bearing with no declared recovery path —
 * invisible in normal times, discovered only on the day it breaks and no
 * one knows how to fix it.
 *
 * The unverified criterion changed once: it used to depend on a
 * checker-unreachable sentinel that no longer exists now that expectations
 * are modeled independently — "nobody is watching" now simply derives zero
 * expectations. A load-bearing restriction was dropped at the same time: a
 * capability's backend being unwatched is just as much a chronic gap when
 * it is not load-bearing, and restricting to load-bearing would have hidden
 * it forever.
 *
 * One atom can land in multiple tiers at once (both absent and lacking a
 * recovery path, say), and duplication is allowed — each tier is a to-do,
 * not a classification, and deduplicating would make the second to-do
 * disappear.
 */
export const GAP_ORDER = ["absent", "broken", "unverified", "unrecoverable"] as const;
export type GapKind = (typeof GAP_ORDER)[number];

export const GAP_LABEL: Record<GapKind, string> = {
  absent: "声明了但不在手上",
  broken: "在手但坏了",
  unverified: "没有任何断言看着它 —— 不知道它坏没坏",
  unrecoverable: "承重却没声明恢复路径",
};

export const GAP_HINT: Record<GapKind, string> = {
  absent: "presence=false —— 系统以为你有这张牌,实际没有。慢性缺口,不会自己报警",
  broken: "health=red —— doctor 探到了故障",
  unverified: "expectations 为空 —— 这个对象上一条断言都没有。它不是坏,是没人在看它;gateway-default 停 9 天就是这一档的代价",
  unrecoverable: "critical 且无 recover_how —— 平时零成本,出事那天是最贵的一格",
};

export function gapsOf(row: InfraRow): GapKind[] {
  const out: GapKind[] = [];
  if (!row.presence) out.push("absent");
  if (row.health === "red") out.push("broken");
  if ((row.expectations?.length ?? 0) === 0) out.push("unverified");
  if (row.critical && !row.recover_how) out.push("unrecoverable");
  return out;
}

export const HEALTH_TONE: Record<InfraCapability["health"], { label: string; color: string }> = {
  ok: { label: "正常", color: "var(--ok)" },
  red: { label: "故障", color: "var(--crit)" },
  // rendering the raw status word would leak an implementation detail —
  // what it actually means is the health checker cannot reach it, not that
  // it is broken
  skip: { label: "未检", color: "var(--muted)" },
  unknown: { label: "未知", color: "var(--warn)" },
};

export function tallyBy(rows: InfraRow[], pick: (r: InfraRow) => string | undefined) {
  const m = new Map<string, number>();
  for (const r of rows) {
    const k = pick(r);
    if (k) m.set(k, (m.get(k) ?? 0) + 1);
  }
  return m;
}

export function matchRow(row: InfraRow, q: string): boolean {
  if (!q) return true;
  const s = q.toLowerCase();
  return (
    row.name.toLowerCase().includes(s) ||
    row.bucket.includes(s) ||
    (row.domain ?? "").includes(s) ||
    (LAYER_LABEL[row.layer] ?? row.layer).toLowerCase().includes(s) ||
    (row.declared_in ?? "").toLowerCase().includes(s)
  );
}
