import { Activity, AlarmClock, BookOpen, Database, FileText, FolderKanban, FolderOpen, Inbox, Library, PanelsTopLeft, Server, Target, Users, Zap, type LucideIcon } from "lucide-react";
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
  type RuntimeKey,
  type StoreKey,
} from "../../contract/surface";

export { NAV_KEYS };
export type { ActKey, DomainKey, EdgeKey, FlowKey, GuideKey, LoreKey, NavKey, RailKey, RuntimeKey, StoreKey };

interface RailEntry<K extends string> {
  key: K;
  label: string;
  Icon: LucideIcon;
}

/**
 * The first section: the human-agent boundary. Inbox is the system talking
 * to me; action is me talking to the system.
 *
 * Two opposite-direction compilation surfaces: the passive one compresses
 * unbounded system state into an exception a person can decide on at a
 * glance, the active one amplifies a vague sentence into structured context
 * with intent most salient, for an agent to consume. They are a pair, so
 * they sit side by side — and that pair is the actual daily loop: glance at
 * what needs deciding, then say what needs doing.
 *
 * Action ranking second is not aesthetic: the mobile bottom bar has always
 * used this order; the desktop left column used to be the inconsistent
 * exception.
 */
export const EDGE: RailEntry<EdgeKey>[] = [
  { key: "home", label: "今日", Icon: Inbox },
  { key: "act", label: "发起", Icon: Zap },
];

/**
 * The second section: things already running. Tasks are work I've handed
 * off; scheduled are things running on their own, needing no handoff from
 * me.
 *
 * The boundary with the first section is "does this need me right now" —
 * those two entries need me, these two are already moving and I'm only
 * checking in. Splitting into two sections makes that boundary visible.
 *
 * This entry used to be labeled differently. The rename aligns the entry
 * label with how people actually refer to it — the object on the page
 * itself is still a Task; an entry label is not an object name. To free
 * up the word for this label, a receipt type's own label and a scheduled-
 * page column header were each renamed to avoid a collision.
 */
export const FLOW: RailEntry<FlowKey>[] = [
  { key: "cron", label: "自动化", Icon: AlarmClock },
  { key: "runtime-center", label: "运行中心", Icon: Activity },
];

/** The single active-plane entry, exported separately from the edge group
 since the mobile bottom bar and command palette need to reference it on
 its own. */
export const ACT: RailEntry<ActKey> = EDGE[1] as RailEntry<ActKey>;

/** Browser-direct Omnigent execution plane; deliberately not a Cockpit API. */
export const RUNTIME: RailEntry<RuntimeKey> = {
  key: "runtime",
  label: "工作台",
  Icon: PanelsTopLeft,
};

/**
 * The truth domains in the left column's middle section. Order is fixed,
 * never reshuffled by data.
 *
 * The order carries meaning: messages, goals, projects, team,
 * infrastructure. Goals sits between messages and projects because it is
 * simultaneously the layer underneath messages (a message is attention made
 * visible) and the layer above projects (a project is attention landed) —
 * position itself is meaning.
 *
 * Icons: the left column used to be five lines of plain text, mostly
 * whitespace in a narrow rail, and the eye had to read words every single
 * time to know where to click. Icons are not decoration, they give a
 * high-frequency navigation item a shape that can be remembered — after a
 * week, a person clicks by position and shape, no longer reading the words.
 */
export const DOMAINS: { key: DomainKey; label: string; Icon: LucideIcon }[] = [
  { key: "goals", label: "目标", Icon: Target },
  { key: "projects", label: "项目", Icon: FolderKanban },
  { key: "team", label: "团队", Icon: Users },
  { key: "infra", label: "基础设施", Icon: Server },
];

/**
 * The third section. It cannot be folded into the truth domains — a domain
 * badge answers only "how many need you," and this section is a path,
 * never carrying an exception. Mixing it in would corrupt what the badge means.
 */
export const GUIDES: { key: GuideKey; label: string; Icon: LucideIcon }[] = [
  { key: "onboarding", label: "系统与设置", Icon: BookOpen },
];

/**
 * Another entry in the third section: what I've already figured out.
 *
 * Same section as the other entries there, different item: one is a path,
 * this one is a prior. What they share is never carrying an exception, so
 * neither belongs in the truth domains — see the comment above the other
 * entry for why mixing them in would corrupt the badge's meaning.
 */
export const LORE: { key: LoreKey; label: string; Icon: LucideIcon }[] = [
  { key: "memory", label: "知识", Icon: Library },
  { key: "notebook", label: "笔记", Icon: FileText },
  { key: "storage", label: "存储健康", Icon: Database },
];

/**
 * Central storage, on its own.
 *
 * It used to sit in the section above, first in the list, labeled 文件. Two
 * things were wrong with that. The label named the contents rather than the
 * thing — every entry in this rail leads to files of some sort — and the
 * section's stated meaning is "what I've already figured out", which storage
 * is not: it is where bytes live, opened mid-task rather than consulted after
 * one. See `LoreKey` and `StoreKey` in the surface contract for the full split.
 */
export const STORE: { key: StoreKey; label: string; Icon: LucideIcon }[] = [
  { key: "desk", label: "文件", Icon: FolderOpen },
];
