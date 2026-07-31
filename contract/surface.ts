export const NAV_KEYS = [
  "home",
  "act",
  "runs",
  "workitem",
  "run",
  "records",
  "map",
  "goals",
  "projects",
  "team",
  "infra",
  "onboarding",
] as const;

export type DomainKey = "goals" | "projects" | "team" | "infra";
export type LifecycleKey = "home" | "runs" | "records";
export type GuideKey = "onboarding";
/**
 * 主动面(展示名「行动 / Action」)。它**不属于** LIFECYCLE / DOMAINS / GUIDES 任一区 ——
 * 那三区都是**被动**的(系统对你说话:收件箱/对象/路径),而这一区是**你对系统说话**。
 *
 * 两者是同一台上下文编译器的两个方向(设计文档 §1):
 * 被动面把无界系统状态**压缩**成一眼可决的异常(接收者=人),
 * 主动面把一句模糊话**放大**成意图最显著的结构化上下文(接收者=agent)。
 * 方向相反,所以必须是两个面 —— 别把它并进 LIFECYCLE。
 */
export type ActKey = "act";
export type NavKey = (typeof NAV_KEYS)[number];
