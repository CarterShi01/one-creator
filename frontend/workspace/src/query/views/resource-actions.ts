/**
 * The ribbon of a resource page, as pure functions of the action catalog.
 *
 * The catalog (`GET /v1/actions?kind=all`) is the only source of buttons: a
 * page never adds an action by itself and never writes its own rule for hiding
 * one. What the person has selected decides which rows apply; `group` decides
 * the block; `order` the position. Whether a row applies to the selected
 * object is declared in the catalog (`requires`, resource-experience spec 9.6)
 * and decided here from the facts the page reports about that object: an
 * action that means nothing for it is hidden; any operation whose prerequisite
 * is not met stays visible but disabled with its reason. This is what lets one
 * ribbon describe both direct commands and context-sensitive Agent procedures.
 */
import { ACTION_CONDITIONS, ACTION_GROUPS } from "@oc/contract/actions";
import type { ActionCondition, ActionGroup, ActionKind, OcAction, OcActionVariant } from "@oc/contract/actions";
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
 * `order` then title, with dangerous operations last (spec 9.9). An empty
 * block is dropped; the rail buttons (待决定, 改动记录) are not actions and
 * live in the view area (spec 9.7).
 */
export function ribbonGroups(actions: readonly OcAction[]): readonly RibbonGroup[] {
  return ACTION_GROUPS.map((group) => ({
    group, label: RIBBON_GROUP_LABELS[group],
    actions: actions.filter((action) => actionGroupOf(action) === group)
      .slice().sort((a, b) => Number(a.danger === true) - Number(b.danger === true)
        || actionOrderOf(a) - actionOrderOf(b) || a.title.localeCompare(b.title, "zh-CN")),
  })).filter((block) => block.actions.length > 0);
}

/** The ways of an Agent action; the first is its default. Empty for one way only. */
export function actionVariants(action: OcAction): readonly OcActionVariant[] {
  if (actionKindOf(action) === "direct" || !Array.isArray(action.variants)) return [];
  const usable = action.variants.filter((variant) => variant && typeof variant.sentence === "string" && variant.sentence
    && typeof variant.title === "string" && variant.title);
  return usable.length >= 2 ? usable : [];
}

/**
 * The sentence the hover card shows and a click copies; empty for a direct
 * action. With a variant, that way's sentence, with the selection substituted.
 */
export function ribbonSentence(action: OcAction, target?: ActionTarget, variant?: string,
                               variables: Readonly<Record<string, string>> = {}): string {
  if (actionKindOf(action) === "direct") return "";
  const chosen = variant ? actionVariants(action).find((item) => item.name === variant) : undefined;
  return actionSentence(chosen ? { ...action, sentence: chosen.sentence } : action, target, variables);
}

/** One slot of a sentence the person fills in after pasting (「项目：＿」). */
export const SENTENCE_BLANK = "＿";

/** The sentence cut at its blanks, so a card can mark each one. */
export function sentenceParts(sentence: string): readonly { readonly text: string; readonly blank: boolean }[] {
  const parts: { text: string; blank: boolean }[] = [];
  for (const [index, text] of sentence.split(SENTENCE_BLANK).entries()) {
    if (index > 0) parts.push({ text: SENTENCE_BLANK, blank: true });
    if (text) parts.push({ text, blank: false });
  }
  return parts;
}

export type ActionAvailability =
  | { readonly state: "hidden" }
  | { readonly state: "disabled"; readonly reason: string }
  | { readonly state: "enabled" };

/**
 * Whether one action applies to the selected object (spec 9.6). `facts` are the
 * conditions that hold for it now; `undefined` while the object is still being
 * read, when an action with conditions waits hidden rather than flashing the
 * wrong button. A condition this client does not know counts as holding; the
 * server decides when the action runs.
 */
export function actionAvailability(action: OcAction, facts: ReadonlySet<string> | undefined): ActionAvailability {
  const requires = Array.isArray(action.requires) ? action.requires : [];
  if (!requires.length) return { state: "enabled" };
  if (!facts) return { state: "hidden" };
  const conditions: Readonly<Record<string, ActionCondition>> = ACTION_CONDITIONS;
  let reason = "";
  for (const name of requires) {
    const condition = conditions[name];
    if (!condition || facts.has(name)) continue;
    if (condition.kind === "applies") return { state: "hidden" };
    reason ||= condition.reason ?? "现在不能做。";
  }
  return reason ? { state: "disabled", reason } : { state: "enabled" };
}

/** The selection's actions without those that do not apply, each with its availability. */
export function availableActions(actions: readonly OcAction[], facts: ReadonlySet<string> | undefined): readonly {
  readonly action: OcAction; readonly availability: Exclude<ActionAvailability, { state: "hidden" }>;
}[] {
  return actions.flatMap((action) => {
    const availability = actionAvailability(action, facts);
    return availability.state === "hidden" ? [] : [{ action, availability }];
  });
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
 * The ribbon icon (ui/enterprise/ActionIcon). The catalog names one for every
 * action; an unknown name falls back to the old per-ref table, then to the
 * group's icon, so a new catalog row needs no client change to work.
 */
/** Icon names the ribbon draws (ui/enterprise/ActionIcon); kept here as names so views stay free of UI code. */
export type ActionIconName =
  | "archive" | "briefcase" | "circle-arrow-up" | "circle-check" | "circle-dot" | "clipboard" | "dot" | "file-plus"
  | "folder-input" | "folder-plus" | "funnel" | "hand" | "history" | "layers" | "lightbulb" | "list-tree" | "merge"
  | "message-circle-question-mark" | "message-square-plus" | "message-square-text" | "messages-square" | "pause" | "pencil"
  | "play" | "plug" | "plus" | "search" | "send" | "split" | "square" | "target" | "trash-2" | "unplug" | "upload" | "user-plus";

const ICON_NAMES: ReadonlySet<string> = new Set<ActionIconName>([
  "archive", "briefcase", "circle-arrow-up", "circle-check", "circle-dot", "clipboard", "dot", "file-plus", "folder-input",
  "folder-plus", "funnel", "hand", "history", "layers", "lightbulb", "list-tree", "merge", "message-circle-question-mark",
  "message-square-plus", "message-square-text", "messages-square", "pause", "pencil", "play", "plug", "plus", "search",
  "send", "split", "square", "target", "trash-2", "unplug", "upload", "user-plus",
]);

/** A group's icon for an action that names none this client draws. */
const GROUP_ICON: Readonly<Record<ActionGroup, ActionIconName>> = { new: "plus", use: "send", organize: "layers", review: "search" };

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
  "work.pause": "pause", "work.resume": "play", "work.stop": "square", "work.upgrade-profiles": "circle-arrow-up", "work.archive": "archive",
  "automation/review": "circle-check",
} as const satisfies Readonly<Record<string, ActionIconName>>;

export function actionIcon(action: OcAction): ActionIconName {
  // The catalog names the icon (spec 9.8); the table covers servers older than that field.
  if (typeof action.icon === "string" && ICON_NAMES.has(action.icon)) return action.icon as ActionIconName;
  const icons: Readonly<Record<string, ActionIconName>> = ICONS;
  return icons[action.command || action.ref] ?? icons[action.ref] ?? (action.group && ACTION_GROUPS.includes(action.group) ? GROUP_ICON[action.group] : "dot");
}
