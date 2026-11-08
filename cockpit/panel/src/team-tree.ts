import { createHash } from "node:crypto";
import { parseManagedTeamTree, TeamTreeActorMismatch, type ManagedTeamTreeSnapshot } from "../../contract/team-tree.js";
import { redactPage } from "./project.js";

function record(value: unknown): Record<string, unknown> | null {
  return value != null && typeof value === "object" && !Array.isArray(value)
    ? value as Record<string, unknown> : null;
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
  read: (path: string) => Promise<unknown>,
  actorId: string,
): Promise<ManagedTeamTreeSnapshot> {
  // The managed graph is the only Team authority: there is no static Team tree.
  const accepted = await read("/v1/team/tree");
  if (record(accepted)?.schema !== "oc.team-tree/2") throw new Error("Managed Team tree unavailable");
  return acceptManagedTeamTree(accepted, actorId);
}
