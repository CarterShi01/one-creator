import type { CockpitSnapshot, Severity } from "./types";
import type { DomainKey } from "./nav";

/**
 * §7 恒定尺寸法则的推导层 —— 把"只给异常、永不给库存"这条法则落成唯一一处代码。
 *
 * 域徽标只回答"有几条需要你",不回答"我有多少"。任何组件想显示库存计数,都不该从这里拿。
 */

const RANK: Record<Severity, number> = { critical: 3, high: 2, info: 1, ok: 0 };

export function maxSeverity(list: Severity[]): Severity {
  return list.reduce<Severity>((acc, s) => (RANK[s] > RANK[acc] ? s : acc), "ok");
}

/** 按 severity desc 排序(同级保持后端给的原序 —— 后端已预排,前端不重排口径)。 */
export function bySeverityDesc<T extends { severity: Severity }>(items: T[]): T[] {
  return [...items].sort((a, b) => RANK[b.severity] - RANK[a.severity]);
}

export interface DomainAttention {
  count: number;
  severity: Severity;
}

/**
 * 每个域"需要你处理"的条数与最高严重度;无异常返回 null(= 不挂徽标)。
 *
 * · 目标:`attention != null` 的卡。★ **两个海拔合并计**(ADR 0076)——
 *   频道只有一个,徽标就只能有一个;分开计会让“徽标说 1 条、点进去看见 3 条”。
 *   **budget / actual_share 是库存,绝不进这里**。
 *   来源两处:消息反推 + 本地推导的结构性缺口(目标过期 / 领域空转)——
 *   后者是刻意的,即使 messages 通路还没接上,这些缺口也必须能浮出来。
 * · 项目:`attention != null` 的卡(running/blocked/ready 是库存,绝不进这里)
 * · 基建:`health === "red"` 的能力原子;critical 的红算 critical,否则 high
 * · 团队:资源门户的体检项(孤儿资源 / 描述过薄的角色)。全是 info ——
 *   它们是该收拾的存量,不是现在拦着你的事;标高了会长年亮着,把真 critical 稀释掉。
 *   门户未接(无 portal)时团队恒无徽标,与旧行为一致。
 */
export function deriveDomainAttention(
  snapshot: CockpitSnapshot,
): Record<DomainKey, DomainAttention | null> {
  const goalAttentions = [...(snapshot.areas ?? []), ...(snapshot.goals ?? [])]
    .map((g) => g.attention)
    .filter((a): a is NonNullable<typeof a> => a != null);

  const projectAttentions = snapshot.projects
    .flatMap((g) => g.projects)
    .map((p) => p.attention)
    .filter((a): a is NonNullable<typeof a> => a != null);

  const infraAlerts = snapshot.infra
    .flatMap((g) => g.items)
    .map((i): Severity | null => {
      // 与基建域顶部"需要你处理"带同一条口径(components/infra/model.ts::rowSeverity),
      // 否则徽标说 1 条、点进去看见 3 条 —— 徽标一旦对不上,人就不再信它。
      if (i.health === "red") return i.critical ? "critical" : "high";
      if (i.critical && !i.presence) return "high";
      return null;
    })
    .filter((s): s is Severity => s != null);

  const teamHealth = snapshot.team.portal?.health ?? [];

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

/** 快照新鲜度:> 30 分钟视为可能过期(§6 FreshnessBadge)。 */
export const STALE_AFTER_MS = 30 * 60 * 1000;

export function freshness(generatedAt: string, now: number = Date.now()) {
  const ts = Date.parse(generatedAt);
  if (Number.isNaN(ts)) return { stale: true, label: "时间未知" };
  const minutes = Math.max(0, Math.round((now - ts) / 60000));
  const label =
    minutes < 1 ? "刚刚" : minutes < 60 ? `${minutes} 分钟前` : `${Math.floor(minutes / 60)} 小时前`;
  return { stale: now - ts > STALE_AFTER_MS, label };
}

/** 失联源(sources 里 ok:false 的)—— 只报数,不铺清单。 */
export function deadSources(snapshot: CockpitSnapshot): string[] {
  return Object.entries(snapshot.sources)
    .filter(([, s]) => !s.ok)
    .map(([name]) => name);
}
