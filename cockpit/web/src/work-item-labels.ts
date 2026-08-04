import {
  WORK_ITEM_HORIZON_VALUES,
  WORK_ITEM_IMPACT_VALUES,
  WORK_ITEM_INTENT_VALUES,
  WORK_ITEM_KIND_VALUES,
  WORK_ITEM_RISK_VALUES,
  WORK_ITEM_SOURCE_VALUES,
  WORK_ITEM_URGENCY_VALUES,
  type WorkItemCreateLabels,
  type WorkItemLabels,
} from "../../contract/work-item";

export type ControlledWorkItemLabel = Exclude<keyof WorkItemCreateLabels, "tags">;

export const WORK_ITEM_LABEL_TEXT: Record<string, string> = {
  requirement: "需求", feature: "功能", bugfix: "缺陷修复", research: "研究", experiment: "实验",
  decision: "决策", operation: "运营动作", maintenance: "维护", migration: "迁移", incident: "事故处置",
  security: "安全", compliance: "合规", documentation: "文档", refactor: "重构", performance: "性能",
  quality: "质量", support: "支持", content: "内容", growth: "增长", integration: "集成",
  automation: "自动化", deprecation: "退役", procurement: "采购", governance: "治理",
  build: "构建", repair: "修复", validate: "验证", learn: "学习", decide: "决策", operate: "运营",
  protect: "保护", simplify: "简化", communicate: "沟通", grow: "增长",
  founder: "创始人", customer: "客户", partner: "合作伙伴", agent: "Agent", monitor: "监控",
  schedule: "计划触发", workflow: "工作流", external: "外部",
  critical: "关键", high: "高", medium: "中", low: "低", negligible: "可忽略", none: "无",
  immediate: "立即", soon: "尽快", normal: "正常", whenever: "以后再说",
  today: "今天", "this-week": "本周", "this-cycle": "本周期", "this-quarter": "本季度", later: "以后",
};

export const WORK_ITEM_LABEL_DIMENSIONS: {
  key: ControlledWorkItemLabel;
  label: string;
  values: readonly string[];
}[] = [
  { key: "kind", label: "性质", values: WORK_ITEM_KIND_VALUES },
  { key: "intent", label: "意图", values: WORK_ITEM_INTENT_VALUES },
  { key: "source", label: "来源", values: WORK_ITEM_SOURCE_VALUES },
  { key: "impact", label: "影响", values: WORK_ITEM_IMPACT_VALUES },
  { key: "urgency", label: "紧迫度", values: WORK_ITEM_URGENCY_VALUES },
  { key: "risk", label: "风险", values: WORK_ITEM_RISK_VALUES },
  { key: "horizon", label: "时间尺度", values: WORK_ITEM_HORIZON_VALUES },
];

/**
 * 七个维度不是等价的,前端必须按**人拿它干什么**分成两组:
 *
 * · **决策维度**(影响/紧迫度/风险/时间尺度)回答"我现在该不该动它、先动哪个" ——
 *   这是 WorkItem 作为人分辨率对象唯一的存在理由,必须在列表上一眼可读。
 * · **归档维度**(性质/意图/来源)回答"事后怎么归类、从哪来" ——
 *   对当下的取舍没有输入,放进列表只会摊薄决策维度的对比度。
 *
 * 两组都在详情页出现,但列表只上决策组。这不是省地方,是分辨率匹配:
 * 列表是"扫一眼决定动哪个"的面,详情才是"看清全貌"的面。
 */
export const WORK_ITEM_DECISION_DIMENSIONS: ControlledWorkItemLabel[] = [
  "impact", "urgency", "risk", "horizon",
];

export const WORK_ITEM_ARCHIVE_DIMENSIONS: ControlledWorkItemLabel[] = [
  "kind", "intent", "source",
];

/** 决策维度里再挑三个上列表行;时间尺度信息密度低,留给第二行 meta。 */
export const WORK_ITEM_ROW_DIMENSIONS: ControlledWorkItemLabel[] = ["impact", "urgency", "risk"];

export type WorkItemLabelTone = "crit" | "warn" | "plain";

/**
 * 只有**值本身就在喊"看我"**时才上色。全表上色 = 没有重点,
 * 而 exception-first 的整个意义就是让例外自己跳出来。
 */
const TONE_BY_VALUE: Partial<Record<ControlledWorkItemLabel, Record<string, WorkItemLabelTone>>> = {
  impact: { critical: "crit", high: "warn" },
  urgency: { immediate: "crit", soon: "warn" },
  risk: { critical: "crit", high: "warn" },
  horizon: { today: "warn" },
};

export function workItemLabelTone(key: string, value: string): WorkItemLabelTone {
  return TONE_BY_VALUE[key as ControlledWorkItemLabel]?.[value] ?? "plain";
}

export function workItemLabel(value: string): string {
  return WORK_ITEM_LABEL_TEXT[value] ?? value;
}

export interface PresentedWorkItemLabel {
  key: string;
  label: string;
  value: string;
  tone: WorkItemLabelTone;
}

export function presentWorkItemLabels(
  labels?: WorkItemLabels,
  only?: ControlledWorkItemLabel[],
): PresentedWorkItemLabel[] {
  if (!labels) return [];
  const dimensions = only
    ? WORK_ITEM_LABEL_DIMENSIONS.filter((dimension) => only.includes(dimension.key))
    : WORK_ITEM_LABEL_DIMENSIONS;
  const controlled = dimensions.flatMap((dimension) => {
    const value = labels[dimension.key];
    if (!value) return [];
    return [{
      key: dimension.key,
      label: dimension.label,
      value: workItemLabel(value),
      tone: workItemLabelTone(dimension.key, value),
    }];
  });
  if (only) return controlled;
  return [
    ...controlled,
    ...(labels.tags ?? []).map((tag) => ({
      key: `tag:${tag}`,
      label: "标签",
      value: tag,
      tone: "plain" as const,
    })),
  ];
}

const IMPACT_RANK: Record<string, number> = {
  critical: 4, high: 3, medium: 2, low: 1, negligible: 0,
};

const URGENCY_RANK: Record<string, number> = {
  immediate: 3, soon: 2, normal: 1, whenever: 0,
};

/**
 * 列表排序键 = 影响 × 紧迫度。影响乘 4 让它压过紧迫度:
 * "很急但无关紧要"排在"不急但会炸"后面,是这台座舱的立场。
 *
 * ★ 缺任一维度就返回 `null` —— **不拿 0 冒充"最低优先级"**。
 *   把"没标"编码成"最不重要",会让没标的东西永远沉底、永远没人标,
 *   而人看到的还是一个自信的排序。未知就该以未知的样子出现在组尾。
 */
/**
 * 一件活的归属者(实施计划 W5)。取不出 → `null` = **无主**。
 *
 * 归属从 `created_by`(= 私域的 `created_by_ref`)取,**不新增字段** ——
 * 那份信息本来就随资源过来了,再加一个就是第二真相源。
 */
export function workItemOwner(item: { created_by?: { href?: string } | null }): string | null {
  const href = String(item.created_by?.href ?? "");
  for (const scheme of ["principal://", "agent://"]) {
    if (href.startsWith(scheme)) return href.slice(scheme.length) || null;
  }
  return null;
}

/**
 * 这件活该不该显示归属徽标。
 *
 * ★ 只在**不是自己的**时候显示。给每一件活都挂一个徽标等于没有徽标 ——
 *   共享项目里绝大多数活是你自己的,满屏"carter"只会变成视觉噪音,
 *   而真正要一眼看出来的恰恰是那几件**别人的**(你只能看,不能领)。
 */
export function foreignOwner(
  item: { created_by?: { href?: string } | null },
  me: string | null | undefined,
): string | null {
  const owner = workItemOwner(item);
  if (!owner) return null;
  return me && owner === me ? null : owner;
}

export function workItemPriority(labels?: WorkItemLabels): number | null {
  const impact = labels?.impact != null ? IMPACT_RANK[labels.impact] : undefined;
  const urgency = labels?.urgency != null ? URGENCY_RANK[labels.urgency] : undefined;
  if (impact == null || urgency == null) return null;
  return impact * 4 + urgency;
}

/** 已分级的按分数降序在前,未分级的保持原序落在组尾(稳定排序,不重排未知)。 */
export function byWorkItemPriority<T>(items: T[], labelsOf: (item: T) => WorkItemLabels | undefined): T[] {
  return items
    .map((item, index) => ({ item, index, priority: workItemPriority(labelsOf(item)) }))
    .sort((a, b) => {
      if (a.priority == null && b.priority == null) return a.index - b.index;
      if (a.priority == null) return 1;
      if (b.priority == null) return -1;
      return b.priority - a.priority || a.index - b.index;
    })
    .map((entry) => entry.item);
}
