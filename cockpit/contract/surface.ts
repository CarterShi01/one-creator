export const NAV_KEYS = [
  "home",
  "act",
  "runs",
  "workitem",
  "run",
  "cron",
  "map",
  "goals",
  "projects",
  "team",
  "infra",
  "onboarding",
] as const;

export type DomainKey = "goals" | "projects" | "team" | "infra";
export type GuideKey = "onboarding";

/**
 * 左栏第一区:**人机边界**。两个方向相反的编译面,放在一起才看得见它们是一对。
 *   收件箱 —— 系统对我说话(压缩:无界状态 → 一眼可决的异常,接收者=人)
 *   行动   —— 我对系统说话(放大:一句模糊话 → 意图最显著的上下文,接收者=agent)
 *
 * 这一对是每天的**主循环**,所以占最靠上的两格;手机底栏也是这个顺序。
 */
export type EdgeKey = "home" | "act";

/**
 * 左栏第二区:**已经在跑的**。
 *   任务 —— 我交出去的活(WorkItem 业务层)
 *   定时 —— 不用我交待、自己也在跑的(cron)
 *
 * ★ 原本这里是「运行」,改叫「任务」是入口名跟人的说法走;页内对象名仍是**工作项**
 * (ADR-0081 的 WorkItem)。入口名 ≠ 对象名,不必同字。
 * ⚠️ 为此腾出了「任务」这个词:回执类型 `task` 的标签改叫「卡片」(它本来就是 Hermes Card),
 * 定时页表头改叫「名称」。一个词一个所指。
 */
export type FlowKey = "runs" | "cron";

/** 左栏可点的导航项(不含地图下钻与详情子路由)。 */
export type RailKey = EdgeKey | FlowKey;

/** 主动面(展示名「行动 / Action」)。单列出来是因为手机底栏与命令面板要单独引用它。 */
export type ActKey = "act";
export type NavKey = (typeof NAV_KEYS)[number];
