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

export function workItemLabel(value: string): string {
  return WORK_ITEM_LABEL_TEXT[value] ?? value;
}

export function presentWorkItemLabels(labels?: WorkItemLabels): { key: string; label: string; value: string }[] {
  if (!labels) return [];
  const controlled = WORK_ITEM_LABEL_DIMENSIONS.flatMap((dimension) => {
    const value = labels[dimension.key];
    return value ? [{ key: dimension.key, label: dimension.label, value: workItemLabel(value) }] : [];
  });
  return [
    ...controlled,
    ...(labels.tags ?? []).map((tag) => ({ key: `tag:${tag}`, label: "标签", value: tag })),
  ];
}
