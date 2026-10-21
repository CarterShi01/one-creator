import { createHash } from "node:crypto";
import type { McpRoleMap } from "../../contract/role-map.js";
import type { TeamTreeProfile, TeamTreeSnapshot } from "../../contract/team-tree.js";

function record(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

/** Compose the one browser-facing Team snapshot at the server boundary. */
export function buildTeamTreeSnapshot(roleMap: McpRoleMap, rosterResponse: unknown): TeamTreeSnapshot {
  const value = record(rosterResponse) ?? {};
  const roster: TeamTreeProfile[] = (Array.isArray(value.roles) ? value.roles : [])
    .map(record)
    .filter((row): row is Record<string, unknown> => row !== null)
    .map((row) => ({
      name: String(row.name ?? ""),
      division: String(row.division ?? ""),
      hand: String(row.hand ?? ""),
      ...(typeof row.project === "string" && row.project ? { project: row.project } : {}),
      is_orchestrator: row.is_orchestrator === true,
      description: typeof row.description === "string" ? row.description : "",
      assignable: row.assignable !== false,
    }))
    .filter((row) => row.name)
    .sort((left, right) => left.name.localeCompare(right.name, "en"));
  const body = { schema: "oc.team-tree/1" as const, surfaces: roleMap.surfaces, roster };
  return {
    ...body,
    content_digest: `sha256:${createHash("sha256").update(JSON.stringify(body), "utf8").digest("hex")}`,
  };
}
