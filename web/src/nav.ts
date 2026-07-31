import { Activity, BookOpen, FolderKanban, History, Inbox, Server, Target, Users, Zap, type LucideIcon } from "lucide-react";
import {
  NAV_KEYS,
  type ActKey,
  type DomainKey,
  type GuideKey,
  type LifecycleKey,
  type NavKey,
} from "../../contract/surface";

export { NAV_KEYS };
export type { ActKey, DomainKey, GuideKey, LifecycleKey, NavKey };

/** 人的工作生命周期。动作从右侧意图栏发起,所以这里没有“命令”页。 */
export const LIFECYCLE: { key: LifecycleKey; label: string; Icon: LucideIcon }[] = [
  { key: "home", label: "收件箱", Icon: Inbox },
  { key: "runs", label: "运行", Icon: Activity },
  { key: "records", label: "记录", Icon: History },
];

/**
 * **主动面** —— 与「收件箱」正好相反的那个方向。
 *
 * 收件箱是**系统对你说话**(压缩:无界状态 → 一眼可决的异常,接收者=人);
 * 行动是**你对系统说话**(放大:一句模糊话 → 意图最显著的结构化上下文,接收者=agent)。
 * 同一台上下文编译器的两个方向 —— 方向相反,所以是两个面,不是一个面的两个 tab。
 *
 * 它**不并进 LIFECYCLE**:那三个(收件箱→运行→记录)是一条被动的时间线,
 * 塞进来会把那条线的语义弄脏。单独一区,紧挨着 LIFECYCLE,让「被动 ⟷ 主动」这对关系看得见。
 */
export const ACT: { key: ActKey; label: string; Icon: LucideIcon } = {
  key: "act",
  label: "行动",
  Icon: Zap,
};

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
