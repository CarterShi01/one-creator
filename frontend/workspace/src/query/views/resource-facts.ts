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
export function taskFacts(task: {
  readonly status: string; readonly upgrade_required?: boolean;
  readonly dag?: { readonly role: string }; readonly affair_control?: string | null;
}, lease: { readonly state: string; readonly control?: { readonly desired: string } } | null | undefined): Facts {
  const unfinished = !["done", "archived"].includes(task.status);
  const held = Boolean(lease && ["active", "waiting_human"].includes(lease.state));
  const controllable = unfinished && (task.dag?.role === "root" || held);
  const paused = Boolean(task.affair_control) || held && lease?.control?.desired === "pause";
  return facts(
    ["task.unfinished", unfinished], ["task.held", held],
    ["task.controllable", controllable],
    ["task.paused", controllable && paused],
    ["task.continuing", controllable && !paused],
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
