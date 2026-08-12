import type { TeamResource, TeamRole } from "../../types";

/** The portal's pure functions (faceted stats, search matching), kept
 separate from that module's components to avoid breaking fast refresh. */

export const KIND_LABEL: Record<string, string> = {
  skill: "skill",
  mcp: "mcp",
  "cc-plugin": "plugin",
  command: "command",
  hook: "hook",
};

export function tally<T>(items: T[], pick: (x: T) => string | undefined): { key: string; count: number }[] {
  const m = new Map<string, number>();
  for (const x of items) {
    const k = pick(x);
    if (k) m.set(k, (m.get(k) ?? 0) + 1);
  }
  return [...m.entries()].sort((a, b) => b[1] - a[1]).map(([key, count]) => ({ key, count }));
}

export function matchRole(r: TeamRole, q: string): boolean {
  if (!q) return true;
  const s = q.toLowerCase();
  return (
    r.name.toLowerCase().includes(s) ||
    r.division.toLowerCase().includes(s) ||
    r.hand.toLowerCase().includes(s) ||
    r.does.toLowerCase().includes(s)
  );
}

export function matchResource(r: TeamResource, q: string): boolean {
  if (!q) return true;
  const s = q.toLowerCase();
  return (
    r.name.toLowerCase().includes(s) ||
    r.kind.toLowerCase().includes(s) ||
    (r.does ?? "").toLowerCase().includes(s) ||
    r.consumers.some((c) => c.toLowerCase().includes(s))
  );
}
