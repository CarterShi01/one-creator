/**
 * Actions (`GET /v1/actions`): what a person can ask their Agent to do to one
 * kind of OC resource.
 *
 * OC has no model and performs nothing itself. A button copies `sentence`; the
 * person says it to their own Agent, which opens `ref` over MCP and carries the
 * procedure out. The procedure text never reaches a client.
 */

export type ActionModule = "agent" | "project" | "team" | "work" | "automation";

/** What a button sits on: `""` is the module's collection, otherwise one selected object. */
export type ActionTargetKind = "" | "project" | "task" | "agent" | "member" | "machine" | "session";

/** `agent` copies `sentence` for the person's Agent; `direct` is carried out by the page. */
export type ActionKind = "agent" | "direct";

/** Ribbon groups, in display order; they only decide where a button sits. */
export type ActionGroup = "new" | "use" | "organize" | "review";
export const ACTION_GROUPS: readonly ActionGroup[] = ["new", "use", "organize", "review"];

/** `?kind=` of `GET /v1/actions`; omitted means `agent`, so older clients never see direct actions. */
export type ActionKindFilter = ActionKind | "all";

export interface OcAction {
  /** MCP node the Agent opens, e.g. `project/organize`; for a direct action only a stable key. */
  readonly ref: string;
  readonly module: ActionModule;
  readonly name: string;
  /** Button label. */
  readonly title: string;
  /** One line to say to an Agent; `{target}` stands for the selected resource. Empty for a direct action. */
  readonly sentence: string;
  /** Kind of resource the button sits on; empty for the module's collection as a whole. */
  readonly target: ActionTargetKind;
  /**
   * The ribbon fields below are absent from servers older than the ribbon;
   * read them as `agent`, `use`, no hint, no command, order 0.
   */
  readonly kind?: ActionKind;
  readonly group?: ActionGroup;
  /** One or two Chinese sentences shown on hover. */
  readonly hint?: string;
  /**
   * Direct actions only: the page operation to run, e.g. `project.archive`.
   * A client shows a direct action only when it knows its command.
   */
  readonly command?: string;
  /** Position inside its group, ascending. */
  readonly order?: number;
  /**
   * The ribbon fields below (resource-experience spec 9.8) only decide how a
   * button looks and when it applies; servers older than them omit them.
   */
  /** Icon name from the client's icon set; absent means the group's default. */
  readonly icon?: string;
  /** Drawn large (icon above, name below) in its group. */
  readonly prominent?: boolean;
  /** Other ways of an Agent action; the first is the default and copies `sentence`. */
  readonly variants?: readonly OcActionVariant[];
  /** Facts about the selected object that must hold (`ACTION_CONDITIONS`). */
  readonly requires?: readonly string[];
  /** Cannot be undone or interrupts running work: last in its group, confirmed first. */
  readonly danger?: boolean;
}

/** One way of doing an Agent action (`variants[]`). */
export interface OcActionVariant {
  readonly name: string;
  /** The menu line, e.g. 「只查重叠」. */
  readonly title: string;
  /** One short sentence under the title. */
  readonly hint: string;
  /** What the person copies for this way; `{target}` as in `sentence`. */
  readonly sentence: string;
}

/**
 * The facts an action may require (resource-experience spec 9.6). One table for
 * the client and the server: `oc_app/tests/check_actions.py` reads it, and a
 * catalog row may only name a condition listed here.
 *
 * - `applies`: without it the action means nothing for this object; the button
 *   is not shown.
 * - `prerequisite`: the action makes sense but cannot run right now; the button
 *   stays, disabled, and says `reason`. This applies equally to direct and Agent
 *   actions, so a copied instruction never claims a missing UI selection.
 *
 * A client that does not know a condition treats it as holding; the server
 * decides when the action runs.
 */
export const ACTION_CONDITIONS = {
  "project.active": { kind: "applies", label: "项目在进行中" },
  "project.paused": { kind: "applies", label: "项目已暂停" },
  "project.open": { kind: "applies", label: "项目没有归档" },
  "project.page-selected": { kind: "prerequisite", label: "选中了一页", reason: "先在左侧目录打开一页材料。" },
  "project.item-selected": { kind: "prerequisite", label: "选中了一页或子目录", reason: "先选中一页材料或一个子目录。" },
  "task.unfinished": { kind: "applies", label: "任务还没完成" },
  "task.held": { kind: "prerequisite", label: "有 Agent 在做", reason: "还没有 Agent 在做这个任务。" },
  "task.controllable": { kind: "applies", label: "整件事，或已有执行者的步骤" },
  "task.paused": { kind: "applies", label: "推进已暂停或停止领取" },
  "task.continuing": { kind: "applies", label: "推进未暂停" },
  "task.upgrade-required": { kind: "applies", label: "成员有新版本" },
  "member.accepted": { kind: "applies", label: "已接纳的成员" },
  "agent.mcp": { kind: "applies", label: "通过 MCP 登录接入" },
  "agent.session-selected": { kind: "prerequisite", label: "选中了待归档 Session", reason: "先在 Agent 详情中勾选一个“待归档”的 Session。" },
  "session.discovered": { kind: "applies", label: "扫描发现、尚未准备归档" },
} as const satisfies Readonly<Record<string, ActionCondition>>;

export interface ActionCondition {
  readonly kind: "applies" | "prerequisite";
  /** What the fact means, for people reading the catalog. */
  readonly label: string;
  /** Prerequisites only: why the button is disabled. */
  readonly reason?: string;
}

export type ActionConditionName = keyof typeof ACTION_CONDITIONS;

export interface OcActionsPage {
  readonly actions: readonly OcAction[];
  readonly count: number;
}
