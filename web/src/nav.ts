import { Activity, BookOpen, FolderKanban, History, Inbox, Server, Target, Users, type LucideIcon } from "lucide-react";

export type DomainKey = "goals" | "projects" | "team" | "infra";
export type LifecycleKey = "home" | "runs" | "records";
/** 真相域之外的页(不投影快照、永不挂徂标)。 */
export type GuideKey = "onboarding";
export type NavKey = LifecycleKey | "task" | "run" | "map" | DomainKey | GuideKey;

/** URL 里 `?v=` 的合法取值。运行时校验用 —— 地址栏是外部输入,不能信。 */
export const NAV_KEYS = ["home", "runs", "task", "run", "records", "map", "goals", "projects", "team", "infra", "onboarding"] as const;

/** 人的工作生命周期。动作从右侧意图栏发起,所以这里没有“命令”页。 */
export const LIFECYCLE: { key: LifecycleKey; label: string; Icon: LucideIcon }[] = [
  { key: "home", label: "收件箱", Icon: Inbox },
  { key: "runs", label: "运行", Icon: Activity },
  { key: "records", label: "记录", Icon: History },
];

/**
 * 左栏第二区的**四个**真相域(ADR-0065 四频道 + ADR-0073 第五频道)。顺序固定,不随数据变。
 *
 * 顺序就是语义:**消息 → 目标 → 项目 → 团队 → 基础设施**。
 * 目标排在消息与项目之间,是因为它既是消息的**底层**(消息是注意力的外显),
 * 又是项目的**上层**(项目是注意力的落地)—— 位置就是语义。
 *
 * 图标(P1-7):原来左栏只有五行纯文字,220px 宽的栏里九成是空白,
 * 眼睛每次都得**读字**才知道点哪里。图标不是装饰,是给高频导航项一个可以被形状记住的锚点
 * —— 一周之后人靠位置+形状点,不再读字。
 */
export const DOMAINS: { key: DomainKey; label: string; Icon: LucideIcon }[] = [
  { key: "goals", label: "目标", Icon: Target },
  { key: "projects", label: "项目", Icon: FolderKanban },
  { key: "team", label: "团队", Icon: Users },
  { key: "infra", label: "基础设施", Icon: Server },
];

/**
 * 第三区。**它不能归到真相域里** —— 域徂标只回答"有几条需要你"
 * (见 `attention.ts`),而这一区是路径、永远无异常。混进去会把徂标的语义弄脏。
 */
export const GUIDES: { key: GuideKey; label: string; Icon: LucideIcon }[] = [
  { key: "onboarding", label: "接入", Icon: BookOpen },
];
