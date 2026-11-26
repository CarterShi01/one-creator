import type { DirectoryAgent } from "@oc/contract/agent-setup";
import type { DispatchAgent } from "@oc/contract/work-dispatch";

const normalized = (value: string): string => value.trim().toLocaleLowerCase();

/** Every spelling the directory publishes resolves to one product name. */
export function agentKindNames(directory: readonly DirectoryAgent[]): ReadonlyMap<string, string> {
  const names = new Map<string, string>();
  for (const row of directory) {
    names.set(normalized(row.id), row.name);
    names.set(normalized(row.name), row.name);
  }
  return names;
}

/** A kind is product vocabulary, never a mixture of an id and a display name. */
export function agentKindLabel(agent: DispatchAgent, names: ReadonlyMap<string, string>): string {
  const kind = agent.agent && agent.agent !== "unknown" ? agent.agent.trim() : "";
  return (kind && names.get(normalized(kind)))
    || (kind && agent.registered !== false ? kind : "其他 Agent");
}

/**
 * Give repeated connection names a stable, human-readable identity.
 * Machine names win when they distinguish the rows; only otherwise do we add
 * a connection number. Internal OAuth ids and Agent keys never reach the UI.
 */
export function agentDisplayNames(agents: readonly DispatchAgent[]): ReadonlyMap<string, string> {
  const result = new Map<string, string>();
  const groups = new Map<string, DispatchAgent[]>();
  for (const agent of agents) {
    const base = (agent.label || agent.agent || "Agent").trim() || "Agent";
    const key = normalized(base);
    groups.set(key, [...(groups.get(key) ?? []), agent]);
  }
  for (const group of groups.values()) {
    const ordered = [...group].sort((left, right) => left.agent_key.localeCompare(right.agent_key));
    const base = (ordered[0]?.label || ordered[0]?.agent || "Agent").trim() || "Agent";
    if (ordered.length === 1) {
      result.set(ordered[0]!.agent_key, base);
      continue;
    }
    const machineCounts = new Map<string, number>();
    for (const agent of ordered) {
      const machine = (agent.machine_label || agent.machine || "").trim();
      if (machine) machineCounts.set(normalized(machine), (machineCounts.get(normalized(machine)) ?? 0) + 1);
    }
    ordered.forEach((agent, index) => {
      const machine = (agent.machine_label || agent.machine || "").trim();
      const suffix = machine && machineCounts.get(normalized(machine)) === 1
        ? machine : `连接 ${index + 1}`;
      result.set(agent.agent_key, `${base} · ${suffix}`);
    });
  }
  return result;
}
