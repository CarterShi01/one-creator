/**
 * The facts a page reports about its selected object (resource-experience spec
 * 9.6). Pages never decide which button to hide; they say which conditions of
 * `ACTION_CONDITIONS` hold, and `actionAvailability` does the rest.
 */
import type { ActionConditionName } from "@oc/contract/actions";

type Facts = ReadonlySet<ActionConditionName>;

const facts = (...pairs: readonly (readonly [ActionConditionName, boolean])[]): Facts =>
  new Set(pairs.filter(([, holds]) => holds).map(([name]) => name));

/** A Project and what is selected inside it (`writable` = the opened page or folder may be edited). */
export function projectFacts(project: { readonly status: string }, selection: {
  readonly page: boolean; readonly folder: boolean; readonly writable: boolean;
}): Facts {
  return facts(
    ["project.active", project.status === "active"],
    ["project.paused", project.status === "paused"],
    ["project.open", project.status !== "archived"],
    ["project.page-selected", selection.page && selection.writable],
    ["project.item-selected", (selection.page || selection.folder) && selection.writable],
  );
}

/** A Task and its lease, if any. */
export function taskFacts(task: { readonly status: string; readonly upgrade_required?: boolean },
                          lease: { readonly state: string } | null | undefined): Facts {
  return facts(
    ["task.unfinished", task.status !== "done"],
    ["task.held", Boolean(lease && ["active", "waiting_human"].includes(lease.state))],
    ["task.upgrade-required", task.upgrade_required === true],
  );
}

/** A Team member: a candidate is not a member yet. */
export function memberFacts(member: { readonly candidate?: unknown }): Facts {
  return facts(["member.accepted", !member.candidate]);
}

/** A connected Agent: only an MCP sign-in can be renamed or disconnected here. */
export function agentFacts(agent: { readonly client_id?: string | null }): Facts {
  return facts(["agent.mcp", Boolean(agent.client_id)]);
}

/** A scanned Session can be prepared exactly once; later states have their own review flow. */
export function sessionFacts(session: { readonly status: string }): Facts {
  return facts(["session.discovered", session.status === "discovered"]);
}
