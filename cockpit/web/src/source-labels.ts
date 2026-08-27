export const SOURCE_LABELS: Record<string, string> = {
  projects: "项目",
  areas: "领域",
  goals: "目标",
  focus: "当前主线",
  workitems: "工作项",
  boards: "执行看板",
  board_graphs: "执行依赖图",
  kanban: "执行看板",
  team: "团队",
  team_resources: "团队资源",
  team_drafts: "团队提案",
  cron: "自动化",
  desk: "文件",
  notebook: "笔记",
  memory: "记忆",
  activity: "运行观测",
  records: "收据",
  storage: "存储健康",
  infra: "基础设施",
  project_intents: "项目意图",
  health: "系统健康",
  usage: "用量",
  tasks: "任务索引",
  task_legacy: "旧任务数据",
};

export function sourceLabel(name: string): string {
  return SOURCE_LABELS[name] ?? name.replaceAll("_", " ");
}

export function sourceStateLabel(source: { ok: boolean; state?: string; detail?: string }): string {
  if (source.state === "empty") return "已连接 · 当前为空";
  if (source.state === "partial") return "部分可用";
  if (source.state === "error") return "读取出错";
  if (!source.ok || source.state === "unavailable") return source.detail ? "不可用 · 查看原因" : "不可用";
  return "正常";
}
