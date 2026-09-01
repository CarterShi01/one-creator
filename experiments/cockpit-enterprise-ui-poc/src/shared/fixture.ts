export type ProjectTab = "overview" | "intent" | "memory" | "work";
export type TaskState = "done" | "running" | "ready" | "blocked";

export interface TaskFixture {
  id: string;
  title: string;
  state: TaskState;
  owner: string;
  updated: string;
  description: string;
  dependsOn: string[];
  attempt?: {
    id: string;
    state: "running" | "waiting" | "failed";
    runner: string;
    session: string;
  };
}

export interface ResourceNode {
  id: string;
  label: string;
  children?: ResourceNode[];
}

export const project = {
  slug: "algorithm_practice",
  title: "算法刻意练习",
  description: "把零散刷题转化为可追踪的训练系统，并持续校准解题模型、复盘节奏与迁移能力。",
  area: "认知成长",
  goal: "建立可迁移的问题求解能力",
  status: "active",
  gap: "动态规划的状态建模仍依赖题型记忆；本周必须完成反例驱动复盘。",
  next: "裁决 1 条未验证前提，再推进 Task #305",
  truth: "repo://one-creator/oc_app/modules/project/adapters/declarations/data/algorithm_practice.yaml",
};

export const resourceTree: ResourceNode[] = [
  { id: "goals", label: "目标", children: [{ id: "goal-cognition", label: "建立可迁移的问题求解能力" }] },
  {
    id: "projects",
    label: "项目",
    children: [
      { id: "group-growth", label: "成长", children: [{ id: "algorithm_practice", label: "algorithm_practice" }] },
      { id: "group-product", label: "产品", children: [{ id: "one-creator", label: "one-creator" }] },
    ],
  },
  { id: "team", label: "团队", children: [{ id: "role-research", label: "researcher" }] },
  { id: "infra", label: "基础设施", children: [{ id: "runner-pi", label: "beijing-pi" }] },
];

export const tasks: TaskFixture[] = [
  {
    id: "301",
    title: "建立最近 20 题的失误分类基线",
    state: "done",
    owner: "founder",
    updated: "08-29 21:40",
    description: "按理解偏差、建模偏差、实现错误和复杂度误判归类，并保留原题证据。",
    dependsOn: [],
  },
  {
    id: "304",
    title: "验证反例驱动复盘是否降低重复错误",
    state: "running",
    owner: "researcher",
    updated: "09-01 10:28",
    description: "对连续两轮训练使用同一复盘模板，比较重复失误率和首次建模时间。",
    dependsOn: ["301"],
    attempt: {
      id: "attempt-a8f2",
      state: "running",
      runner: "runner://beijing-pi",
      session: "session://conv_algorithm_304",
    },
  },
  {
    id: "305",
    title: "完成动态规划状态定义的反推练习",
    state: "ready",
    owner: "founder",
    updated: "09-01 09:15",
    description: "不从转移方程开始；先写出最终答案依赖的最小充分状态，再构造三个会击穿错误状态定义的反例。",
    dependsOn: ["301"],
  },
  {
    id: "309",
    title: "把图论模板迁移到无模板题",
    state: "blocked",
    owner: "researcher",
    updated: "08-31 18:02",
    description: "当前缺少足够的无模板样本；先补充五道跨域题，再开始迁移验证。",
    dependsOn: ["304", "305"],
  },
];

export const intentNodes = [
  { depth: 0, kind: "intent", title: "建立可迁移的问题求解能力", state: "accepted" },
  { depth: 1, kind: "constraint", title: "训练必须保留可复核证据，而非只记录完成数量", state: "accepted" },
  { depth: 1, kind: "assumption", title: "反例驱动复盘能显著降低同类错误复发", state: "unknown" },
  { depth: 2, kind: "evidence", title: "最近 20 题失误分类基线", state: "available" },
];

export const memoryDocs = [
  { id: "training-principles", title: "训练原则", meta: "8 月 31 日更新" },
  { id: "current-baseline", title: "当前基线", meta: "20 题 · 4 类失误" },
  { id: "review-cadence", title: "复盘节奏", meta: "每周二、周六" },
];

export const tabItems: Array<{ key: ProjectTab; label: string; badge?: number }> = [
  { key: "overview", label: "概览" },
  { key: "intent", label: "意图", badge: 1 },
  { key: "memory", label: "记忆", badge: 3 },
  { key: "work", label: "任务", badge: 4 },
];

export const stateLabel: Record<TaskState, string> = {
  done: "Done",
  running: "Running",
  ready: "Ready",
  blocked: "Blocked",
};
