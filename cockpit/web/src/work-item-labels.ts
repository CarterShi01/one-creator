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
 * The seven dimensions are not equal, and the frontend must split them
 * into two groups by what a person actually uses each one for.
 *
 * Decision dimensions (impact, urgency, risk, time scale) answer "should I
 * act on this now, and which one first" — this is the entire reason a
 * WorkItem exists as a human-facing resolution, and it must be readable at
 * a glance in a list. Archival dimensions (nature, intent, origin) answer
 * "how does this get filed, where did it come from" after the fact — they
 * offer no input to a present decision, and putting them in a list would
 * only dilute the contrast of the decision dimensions.
 *
 * Both groups appear on the detail page, but the list surfaces only the
 * decision group. Not to save space — to match resolution: a list is for
 * deciding what to act on at a glance, detail is for seeing the full picture.
 */
export const WORK_ITEM_DECISION_DIMENSIONS: ControlledWorkItemLabel[] = [
  "impact", "urgency", "risk", "horizon",
];

export const WORK_ITEM_ARCHIVE_DIMENSIONS: ControlledWorkItemLabel[] = [
  "kind", "intent", "source",
];

/** Three of the decision dimensions surface directly on the list row;
 time scale carries less information density, left for the secondary meta line. */
export const WORK_ITEM_ROW_DIMENSIONS: ControlledWorkItemLabel[] = ["impact", "urgency", "risk"];

export type WorkItemLabelTone = "crit" | "warn" | "plain";

/**
 * Colored only when the value itself is genuinely worth flagging. Coloring
 * everything means nothing stands out, and the entire point of an
 * exception-first design is letting the exception surface on its own.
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
 * The list's sort key is impact times urgency, weighted so impact
 * outranks urgency: "urgent but unimportant" sorting below "not urgent but
 * catastrophic if ignored" is a deliberate stance this cockpit takes.
 *
 * Missing either dimension returns null — never a zero standing in for
 * "lowest priority." Encoding "unlabeled" as "least important" would leave
 * unlabeled items permanently at the bottom and permanently unlabeled,
 * while a person still sees a confidently-ordered list. Unknown should
 * appear as unknown, sorting to the tail of the group.
 */
/**
 * A piece of work's owner. Unresolvable means null, meaning unowned.
 *
 * Read from the created-by field the private side already provides — no
 * new field added, since that information already travels with the
 * resource and adding one would create a second source of truth.
 */
export function workItemOwner(item: { created_by?: { href?: string } | null }): string | null {
  const href = String(item.created_by?.href ?? "");
  for (const scheme of ["principal://", "agent://"]) {
    if (href.startsWith(scheme)) return href.slice(scheme.length) || null;
  }
  return null;
}

/**
 * Whether a piece of work should show an ownership badge.
 *
 * Shown only when it does not belong to the current user. Badging
 * everything is the same as badging nothing — most work in a shared
 * project is the current user's own, so a screen full of one repeated name
 * would just become visual noise, while what actually needs to stand out
 * is the few items belonging to someone else, viewable but not claimable.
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

/** Scored items sort by descending score first; unscored items keep their
 original order at the tail — a stable sort that never reshuffles the unknowns. */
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
