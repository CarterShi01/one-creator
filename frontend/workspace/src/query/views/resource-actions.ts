/**
 * The ribbon of a resource page, as pure functions of the action catalog.
 *
 * The catalog (`GET /v1/actions?kind=all`) is the only source of buttons: a
 * page never adds or hides an action by itself. What the person has selected
 * decides which rows apply; `group` decides the block; `order` the position.
 * A missing action is not shown and nothing is ever greyed out.
 */
import { ACTION_GROUPS } from "@oc/contract/actions";
import type { ActionGroup, ActionKind, OcAction } from "@oc/contract/actions";
import { actionSentence, type ActionTarget } from "./agent-actions";

/** The four resources that share the page template. */
export type ResourceModule = "project" | "work" | "agent" | "team";

/** Group names stay English on purpose (design 3.2); command names are Chinese. */
export const RIBBON_GROUP_LABELS: Readonly<Record<ActionGroup, string>> = {
  new: "New", use: "Use", organize: "Organize", review: "Review",
};

/** Older servers omit the ribbon fields; read them as agent / use / order 0. */
export function actionKindOf(action: OcAction): ActionKind {
  return action.kind === "direct" ? "direct" : "agent";
}
export function actionGroupOf(action: OcAction): ActionGroup {
  return action.group && ACTION_GROUPS.includes(action.group) ? action.group : "use";
}
export function actionOrderOf(action: OcAction): number {
  return typeof action.order === "number" && Number.isFinite(action.order) ? action.order : 0;
}

/**
 * The actions for what is selected: the collection's own when nothing is
 * selected, otherwise those registered on the selected object's kind.
 *
 * A direct action is kept only when this client can carry out its `command`;
 * an Agent action only when it has a sentence to copy.
 */
export function ribbonActions(actions: readonly OcAction[], module: ResourceModule,
                              target: ActionTarget | undefined,
                              knows: (command: string) => boolean): readonly OcAction[] {
  const place = target?.kind ?? "";
  return actions.filter((action) => {
    if (action.module !== module || action.target !== place) return false;
    if (actionKindOf(action) === "direct") return Boolean(action.command) && knows(action.command!);
    return Boolean(action.sentence);
  });
}

export interface RibbonGroup {
  readonly group: ActionGroup;
  readonly label: string;
  readonly actions: readonly OcAction[];
}

/**
 * Actions in their blocks, New / Use / Organize / Review, each sorted by
 * `order` then title. An empty block is dropped, except Review when the page
 * shows its two rail buttons (待决定, 改动记录) there.
 */
export function ribbonGroups(actions: readonly OcAction[],
                             options: { readonly review?: boolean } = {}): readonly RibbonGroup[] {
  return ACTION_GROUPS.map((group) => ({
    group, label: RIBBON_GROUP_LABELS[group],
    actions: actions.filter((action) => actionGroupOf(action) === group)
      .slice().sort((a, b) => actionOrderOf(a) - actionOrderOf(b) || a.title.localeCompare(b.title, "zh-CN")),
  })).filter((block) => block.actions.length > 0 || (block.group === "review" && options.review === true));
}

/** The sentence the hover card shows and a click copies; empty for a direct action. */
export function ribbonSentence(action: OcAction, target?: ActionTarget): string {
  if (actionKindOf(action) === "direct") return "";
  return actionSentence(action, target);
}

/**
 * The one Agent action an empty page offers: the earliest block (New first),
 * then the lowest order. Undefined when the selection has no Agent action.
 */
export function emptyStateAction(actions: readonly OcAction[]): OcAction | undefined {
  const agent = actions.filter((action) => actionKindOf(action) === "agent" && action.sentence);
  return ribbonGroups(agent).flatMap((block) => block.actions)[0];
}

/** Palette command id; kept inside the command registry's id grammar. */
export function actionCommandId(action: OcAction): string {
  const key = (actionKindOf(action) === "direct" && action.command ? action.command : action.ref)
    .toLowerCase().replace(/[^a-z0-9._/-]/g, "-");
  return `action.${key}`.slice(0, 128);
}

/** What the palette shows next to an action's title. */
export function actionCommandDetail(action: OcAction): string {
  return actionKindOf(action) === "agent" ? "复制给 Agent" : "直接执行";
}

/**
 * The ribbon icon (ui/enterprise/ActionIcon). Every action in the catalog has
 * one; an unknown (newer server) action gets a neutral dot, so a new catalog
 * row needs no client change to work.
 */
/** Icon names the ribbon draws (ui/enterprise/ActionIcon); kept here as names so views stay free of UI code. */
export type ActionIconName =
  | "archive" | "circle-arrow-up" | "circle-check" | "circle-dot" | "dot" | "file-plus" | "folder-input" | "folder-plus"
  | "funnel" | "hand" | "history" | "layers" | "list-tree" | "merge" | "message-circle-question-mark" | "message-square-plus"
  | "message-square-text" | "messages-square" | "pause" | "pencil" | "play" | "plus" | "search" | "send" | "square"
  | "trash-2" | "unplug" | "upload" | "user-plus";

const ICONS = {
  "agent/archive-session": "archive", "agent/inventory": "layers", "agent/resume": "play", "agent/organize-sessions": "layers",
  "agent.connect": "plus", "agent.rename": "pencil", "agent.disconnect": "unplug",
  "project/save": "message-square-plus", "project/organize": "layers", "project/merge": "merge", "project/distill": "funnel",
  "project/create": "folder-plus", "project/create-sub": "folder-plus", "project/use": "send", "project/plan": "list-tree",
  "project/organize-all": "layers", "project/review-portfolio": "search",
  "project.new-page": "file-plus", "project.upload": "upload", "project.edit": "pencil", "project.move": "folder-input",
  "project.trash": "trash-2", "project.pause": "pause", "project.resume": "play", "project.archive": "archive", "project.history": "history",
  "team/consult": "message-circle-question-mark", "team/discuss": "messages-square", "team/capture": "plus", "team/capture-member": "funnel",
  "team/hire": "user-plus", "team/assign": "send", "team/organize": "layers", "team/gaps": "message-circle-question-mark",
  "team.edit": "pencil", "team.history": "history",
  "work/plan": "list-tree", "work/take": "hand", "work/take-task": "hand", "work/split": "list-tree", "work/explain": "message-circle-question-mark",
  "work/tidy": "layers", "work.new-task": "plus", "work.add-note": "message-square-text", "work.change-status": "circle-dot",
  "work.pause": "pause", "work.stop": "square", "work.upgrade-profiles": "circle-arrow-up", "work.archive": "archive",
  "automation/review": "circle-check",
} as const satisfies Readonly<Record<string, ActionIconName>>;

export function actionIcon(action: OcAction): ActionIconName {
  const icons: Readonly<Record<string, ActionIconName>> = ICONS;
  return icons[action.command || action.ref] ?? icons[action.ref] ?? "dot";
}
