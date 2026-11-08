import { createHash } from "node:crypto";
import type { McpRoleMap } from "../../contract/role-map.js";
import { parseManagedTeamTree, TeamTreeActorMismatch, type ManagedTeamTreeSnapshot, type StaticTeamTreeSnapshot, type TeamTreeProfile } from "../../contract/team-tree.js";
import { redactPage } from "./project.js";

function record(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
}

function managedRoster(value: unknown): boolean {
  const roster = record(value);
  return Array.isArray(roster?.roles) && roster.roles.some((raw) => {
    const row = record(raw);
    return row !== null && "graph_version" in row;
  });
}

/** Compose the one browser-facing Team snapshot at the server boundary. */
export function buildTeamTreeSnapshot(roleMap: McpRoleMap, rosterResponse: unknown): StaticTeamTreeSnapshot {
  const value = record(rosterResponse) ?? {};
  if (managedRoster(rosterResponse)) {
    throw new Error("Managed roster requires an accepted Team tree; static composition refused");
  }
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

function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value != null && typeof value === "object") {
    const row = value as Record<string, unknown>;
    const compare = (a: string, b: string): number => {
      const left = Array.from(a, (item) => item.codePointAt(0)!);
      const right = Array.from(b, (item) => item.codePointAt(0)!);
      for (let i = 0; i < Math.min(left.length, right.length); i += 1) {
        if (left[i] !== right[i]) return left[i]! - right[i]!;
      }
      return left.length - right.length;
    };
    return `{${Object.keys(row).sort(compare).map((key) => `${JSON.stringify(key)}:${canonical(row[key])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

export function acceptManagedTeamTree(raw: unknown, actorId: string): ManagedTeamTreeSnapshot {
  const tree = parseManagedTeamTree(raw);
  if (tree.view.actor_id !== actorId) throw new TeamTreeActorMismatch();
  const { content_digest, ...body } = tree;
  const expected = `sha256:${createHash("sha256").update(canonical(body), "utf8").digest("hex")}`;
  if (content_digest !== expected) throw new Error("Accepted Team view digest mismatch");
  const { content_digest: catalogDigest, ...catalogBody } = tree.catalog;
  if (catalogDigest !== `sha256:${createHash("sha256").update(canonical(catalogBody), "utf8").digest("hex")}`) {
    throw new Error("Accepted Team catalog digest mismatch");
  }
  const safe = {
    ...tree,
    catalog: {
      ...tree.catalog,
      nodes: tree.catalog.nodes.map((node) => ({
        ...node, name: redactPage(node.name), description: redactPage(node.description),
      })),
    },
    roster: tree.roster.map((profile) => ({
      ...profile, division: redactPage(profile.division), description: redactPage(profile.description),
    })),
  };
  const { content_digest: _catalogDigest, ...safeCatalog } = safe.catalog;
  safe.catalog.content_digest = `sha256:${createHash("sha256").update(canonical(safeCatalog), "utf8").digest("hex")}`;
  const { content_digest: _digest, ...safeBody } = safe;
  safe.content_digest = `sha256:${createHash("sha256").update(canonical(safeBody), "utf8").digest("hex")}`;
  return safe;
}

export async function readTeamTreeSnapshot(
  loadStatic: () => McpRoleMap,
  read: (path: string) => Promise<unknown>,
  actorId: string,
  allowLegacyStatic = false,
): Promise<StaticTeamTreeSnapshot | ManagedTeamTreeSnapshot> {
  const accepted = await read("/v1/team/tree");
  const source = record(accepted);
  if (source?.schema === "oc.team-tree/2") return acceptManagedTeamTree(accepted, actorId);
  if (accepted === null && !allowLegacyStatic) throw new Error("Team source unsupported; explicit legacy static configuration required");
  if (accepted !== null && !(source?.schema === "oc.team-tree-source/1" && source.source === "static")) {
    throw new Error("Unsupported Team source");
  }
  const roster = await read("/v1/team/roster");
  if (roster == null) throw new Error("Team roster unavailable");
  if (managedRoster(roster)) throw new Error("Managed roster requires an accepted Team tree; static composition refused");
  return buildTeamTreeSnapshot(loadStatic(), roster);
}
