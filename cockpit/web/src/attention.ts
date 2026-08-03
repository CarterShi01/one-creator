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

/**
 * 可行动性(actionability)—— 消息甲板的**主切分**。
 *
 * ## 为什么换掉 group 当主切分
 * `group`(决策/早报/工作流/基建/成本)回答的是"这条**来自哪**",
 * 而创始人打开甲板时问的第一句永远是"**这条要不要我动**"。
 * 按来源切,五个 chip 每个都得点进去看一眼才知道里面有没有卡住我的事 ——
 * 那就是五次盲点。PARA 的核心原则也正是这一刀:**actionable vs not**。
 *
 * group 不删,降为**次级镜**(还想只看基建时它仍在)。
 *
 * ## 三档的判据都取自消息自己的字段,不猜
 * · `decide` 等我拍板 —— 面板上就有能按的按钮(`actions` 含 approve/reject/unblock),
 *   或 severity=critical(定义上就是"现在拦着你"),或 decision 组的 high。
 *   **这一格是阻塞在我身上的。**
 * · `know` 该我知道 —— 系统在告诉我状态,现在不需要我动(其余 high / info)。
 * · `noise` 可忽略 —— severity=ok。
 *
 * ⚠️ 只有三档是刻意的(ADR 0062 恒定尺寸):四档起就需要人先学一遍分类法才会用。
 */
export type Actionability = "decide" | "know" | "noise";

export function actionabilityOf(m: {
  severity: Severity;
  group: string;
  actions?: { kind: string }[];
}): Actionability {
  if (m.severity === "ok") return "noise";
  const pressable = (m.actions ?? []).some((a) => a.kind !== "open");
  if (pressable) return "decide";
  if (m.severity === "critical") return "decide";
  if (m.severity === "high" && m.group === "decision") return "decide";
  return "know";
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
