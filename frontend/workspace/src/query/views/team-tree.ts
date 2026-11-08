import type { McpRoleMap } from "@oc/contract/role-map";
import { parseManagedTeamTree, TeamTreeActorMismatch, type ManagedTeamTreeSnapshot, type StaticTeamTreeSnapshot, type TeamTreeProfile } from "@oc/contract/team-tree";
import { redactPage } from "./project";

/** SHA-256 over UTF-8 via Web Crypto (browser, Electron renderer and Node 20+). */
async function sha256(text: string): Promise<string> {
  const digest = await globalThis.crypto.subtle.digest("SHA-256", new TextEncoder().encode(text));
  return `sha256:${Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("")}`;
}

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

/** Compose the one browser-facing Team snapshot (formerly at the Panel boundary). */
export async function buildTeamTreeSnapshot(roleMap: McpRoleMap, rosterResponse: unknown): Promise<StaticTeamTreeSnapshot> {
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
    content_digest: await sha256(JSON.stringify(body)),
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

export async function acceptManagedTeamTree(raw: unknown, actorId: string): Promise<ManagedTeamTreeSnapshot> {
  const tree = parseManagedTeamTree(raw);
  if (tree.view.actor_id !== actorId) throw new TeamTreeActorMismatch();
  const { content_digest, ...body } = tree;
  const expected = await sha256(canonical(body));
  if (content_digest !== expected) throw new Error("Accepted Team view digest mismatch");
  const { content_digest: catalogDigest, ...catalogBody } = tree.catalog;
  if (catalogDigest !== await sha256(canonical(catalogBody))) {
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
  safe.catalog.content_digest = await sha256(canonical(safeCatalog));
  const { content_digest: _digest, ...safeBody } = safe;
  safe.content_digest = await sha256(canonical(safeBody));
  return safe;
}

export async function readTeamTreeSnapshot(
  loadStatic: () => McpRoleMap | Promise<McpRoleMap>,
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
  return buildTeamTreeSnapshot(await loadStatic(), roster);
}
