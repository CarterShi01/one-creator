import type { AuthorityReadSet, TeamPortalRaw } from "@oc/contract/authority-read";
import { parseTeamGraphVersion } from "@oc/contract/team-tree";

type Row = Record<string, unknown>;

function rows(value: unknown, key: string): Row[] {
  if (value == null || typeof value !== "object" || Array.isArray(value)) return [];
  const found = (value as Row)[key];
  return Array.isArray(found) ? found.filter((item): item is Row => item != null && typeof item === "object" && !Array.isArray(item)) : [];
}

export function projectTeam(
  rosterResponse: unknown,
  resourceResponse: unknown,
  draftResponse: unknown,
  opsResponse: unknown = null,
): AuthorityReadSet["team"] {
  if (rosterResponse == null && resourceResponse == null && draftResponse == null && opsResponse == null) {
    return { roster: [] };
  }
  const roster = rows(rosterResponse, "roles");
  const resources = rows(resourceResponse, "resources");
  const drafts = rows(draftResponse, "drafts");
  const ops = opsResponse != null && typeof opsResponse === "object" && !Array.isArray(opsResponse)
    ? opsResponse as Record<string, unknown> : null;
  const roles = roster.map((row) => ({
    name: String(row.name ?? ""),
    ...(row.graph_version == null ? {} : { graph_version: parseTeamGraphVersion(row.graph_version) }),
    division: typeof row.division === "string" ? row.division : undefined,
    hand: typeof row.hand === "string" ? row.hand : undefined,
    project: typeof row.project === "string" ? row.project : undefined,
    is_orchestrator: row.is_orchestrator === true,
    does: typeof row.description === "string" ? row.description : "",
    resources: {
      skill: Array.isArray(row.skills) ? row.skills.map(String) : [],
      mcp: Array.isArray(row.mcp) ? row.mcp.map(String)
        : Array.isArray(row.connectors) ? row.connectors.map(String) : [],
      "cc-plugin": Array.isArray(row.plugins) ? row.plugins.map(String) : [],
    },
  }));
  const consumers = new Map<string, string[]>();
  for (const role of roles) {
    for (const [kind, names] of Object.entries(role.resources)) {
      for (const name of names) {
        const key = `${kind}\u0000${name}`;
        consumers.set(key, [...(consumers.get(key) ?? []), role.name]);
      }
    }
  }
  const resourceRows = resources.map((row) => {
    const kind = String(row.kind ?? "");
    const name = String(row.name ?? "");
    return {
      ...row,
      name,
      kind,
      consumers: [...(consumers.get(`${kind}\u0000${name}`) ?? [])].sort(),
      consumers_inherited: [],
    };
  });
  const byKind: Record<string, number> = {};
  for (const row of resourceRows) byKind[row.kind] = (byKind[row.kind] ?? 0) + 1;
  const portal = {
    stats: {
      roles: roles.length,
      resources: resourceRows.length,
      by_kind: byKind,
      marketplaces: 0,
      pending_drafts: drafts.length,
    },
    roles: roles as NonNullable<TeamPortalRaw["roles"]>,
    resources: resourceRows as NonNullable<TeamPortalRaw["resources"]>,
    drafts: drafts as unknown as TeamPortalRaw["drafts"],
    ...(ops == null ? {} : { ops: {
      providers: rows(ops, "providers"), runs: rows(ops, "runs"),
      routines: rows(ops, "routines"), tasksets: rows(ops, "tasksets"),
      stats: ops.stats != null && typeof ops.stats === "object" && !Array.isArray(ops.stats)
        ? ops.stats as NonNullable<TeamPortalRaw["ops"]>["stats"]
        : {},
    } }),
    health: {
      orphans: resourceRows.filter((row) => row.consumers.length === 0).map((row) => row.name),
      thin_roles: [],
      no_desc: [],
      dup_desc: [],
    },
  } as TeamPortalRaw;
  return { roster: roster as AuthorityReadSet["team"]["roster"], portal };
}
