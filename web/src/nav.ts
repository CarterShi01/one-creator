import { BookOpen, FolderKanban, Inbox, Server, Users, type LucideIcon } from "lucide-react";

export type DomainKey = "projects" | "team" | "infra";
/** 真相域之外的页(不投影快照、永不挂徂标)。 */
export type GuideKey = "onboarding";
export type NavKey = "home" | DomainKey | GuideKey;

/** URL 里 `?v=` 的合法取值。运行时校验用 —— 地址栏是外部输入,不能信。 */
export const NAV_KEYS = ["home", "projects", "team", "infra", "onboarding"] as const;

/**
 * 左栏第二区的三个真相域(spec §2)。顺序固定,不随数据变。
 *
 * 图标(P1-7):原来左栏只有五行纯文字,220px 宽的栏里九成是空白,
 * 眼睛每次都得**读字**才知道点哪里。图标不是装饰,是给高频导航项一个可以被形状记住的锚点
 * —— 一周之后人靠位置+形状点,不再读字。
 */
export const DOMAINS: { key: DomainKey; label: string; Icon: LucideIcon }[] = [
  { key: "projects", label: "项目", Icon: FolderKanban },
  { key: "team", label: "团队", Icon: Users },
  { key: "infra", label: "基础设施", Icon: Server },
];

/** 消息甲板(第一区)。它不属于 DOMAINS,但同样要图标。 */
export const HOME_ICON: LucideIcon = Inbox;

/**
 * 第三区。**它不能归到真相域里** —— 域徂标只回答"有几条需要你"
 * (见 `attention.ts`),而这一区是路径、永远无异常。混进去会把徂标的语义弄脏。
 */
export const GUIDES: { key: GuideKey; label: string; Icon: LucideIcon }[] = [
  { key: "onboarding", label: "接入", Icon: BookOpen },
];
