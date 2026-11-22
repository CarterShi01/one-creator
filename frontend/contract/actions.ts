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
export type ActionTargetKind = "" | "project" | "task" | "agent" | "member";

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
}

export interface OcActionsPage {
  readonly actions: readonly OcAction[];
  readonly count: number;
}
