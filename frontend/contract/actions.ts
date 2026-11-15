/**
 * Actions (`GET /v1/actions`): what a person can ask their Agent to do to one
 * kind of OC resource.
 *
 * OC has no model and performs nothing itself. A button copies `sentence`; the
 * person says it to their own Agent, which opens `ref` over MCP and carries the
 * procedure out. The procedure text never reaches a client.
 */

export type ActionModule = "agent" | "project" | "team" | "work" | "automation";

export interface OcAction {
  /** MCP node the Agent opens, e.g. `project/organize`. */
  readonly ref: string;
  readonly module: ActionModule;
  readonly name: string;
  /** Button label. */
  readonly title: string;
  /** One line to say to an Agent; `{target}` stands for the selected resource. */
  readonly sentence: string;
  /** Kind of resource the button sits on; empty for the module as a whole. */
  readonly target: "" | "project" | "task";
}

export interface OcActionsPage {
  readonly actions: readonly OcAction[];
  readonly count: number;
}
