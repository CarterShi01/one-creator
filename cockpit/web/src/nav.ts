import { Activity, AlarmClock, BookOpen, FileText, FolderKanban, Inbox, Server, Target, Users, Zap, type LucideIcon } from "lucide-react";
import {
  NAV_KEYS,
  type ActKey,
  type DomainKey,
  type EdgeKey,
  type FlowKey,
  type GuideKey,
  type LoreKey,
  type NavKey,
  type RailKey,
} from "../../contract/surface";

export { NAV_KEYS };
export type { ActKey, DomainKey, EdgeKey, FlowKey, GuideKey, LoreKey, NavKey, RailKey };

interface RailEntry<K extends string> {
  key: K;
  label: string;
  Icon: LucideIcon;
}

/**
 * **第一区:人机边界。** 收件箱 = 系统对我说话;行动 = 我对系统说话。
 *
 * 两个方向相反的编译面(设计文档 §1):被动面把无界系统状态**压缩**成一眼可决的异常
 * (接收者=人),主动面把一句模糊话**放大**成意图最显著的结构化上下文(接收者=agent)。
 * 它们是一对,所以并排 —— 而且这一对就是每天的**主循环**:看一眼要我决什么 → 说一句要干什么。
 *
 * 行动排第二位不是审美:手机底栏(`LeftRail` 的 `oc-mobile-nav`)一直就是这个顺序,
 * 桌面左栏此前是那个不一致的例外。
 */
export const EDGE: RailEntry<EdgeKey>[] = [
  { key: "home", label: "收件箱", Icon: Inbox },
  { key: "act", label: "行动", Icon: Zap },
];

/**
 * **第二区:已经在跑的。** 任务 = 我交出去的活;定时 = 不用我交待、自己也在跑的。
 *
 * 与第一区的分界是「要不要我现在动」:上面那两格需要我,这两格是**已经在动**的东西,
 * 我只是去看一眼。分成两区,让这条边界看得见。
 *
 * ★ 「任务」此前叫「运行」。改名是让入口名跟人的说法走 —— 页内对象名仍是**工作项**
 * (ADR-0081 的 WorkItem),入口名 ≠ 对象名。为腾出「任务」这个词,回执类型 `task`
 * 的标签改叫「卡片」、定时页表头改叫「名称」(见 `RecordsDrawer` / `CronPanel`)。
 */
export const FLOW: RailEntry<FlowKey>[] = [
  { key: "runs", label: "任务", Icon: Activity },
  { key: "cron", label: "定时", Icon: AlarmClock },
];

/** 主动面单项。手机底栏与命令面板要单独引用它,故从 `EDGE` 里再导出一份引用。 */
export const ACT: RailEntry<ActKey> = EDGE[1] as RailEntry<ActKey>;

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
 * 第三区。**它不能归到真相域里** —— 域徽标只回答"有几条需要你"
 * (见 `attention.ts`),而这一区是路径、永远无异常。混进去会把徽标的语义弄脏。
 */
export const GUIDES: { key: GuideKey; label: string; Icon: LucideIcon }[] = [
  { key: "onboarding", label: "接入", Icon: BookOpen },
];

/**
 * 第三区的另一格:**过去想明白的**(ADR 0090)。
 *
 * 与 `GUIDES` 同区不同格:接入是**路径**,笔记是**先验**。两者的共同点是
 * 「永远无异常」—— 所以都不能进真相域(否则弄脏域徽标语义,见 `GUIDES` 上方那段)。
 */
export const LORE: { key: LoreKey; label: string; Icon: LucideIcon }[] = [
  { key: "notebook", label: "笔记", Icon: FileText },
];
