import { parseManagedTeamTree, TeamTreeActorMismatch, type ManagedTeamTreeSnapshot } from "@oc/contract/team-tree";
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

/** Code-point key order (Python `sorted`), without allocating per comparison. */
function compareCodePoints(a: string, b: string): number {
  if (a === b) return 0;
  for (let i = 0; i < a.length && i < b.length;) {
    const left = a.codePointAt(i)!;
    const right = b.codePointAt(i)!;
    if (left !== right) return left - right;
    i += left > 0xffff ? 2 : 1;
  }
  return a.length - b.length;
}

function canonical(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value != null && typeof value === "object") {
    const row = value as Record<string, unknown>;
    return `{${Object.keys(row).sort(compareCodePoints).map((key) => `${JSON.stringify(key)}:${canonical(row[key])}`).join(",")}}`;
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
  read: (path: string) => Promise<unknown>,
  actorId: string,
): Promise<ManagedTeamTreeSnapshot> {
  // The managed graph is the only Team authority: there is no static Team tree.
  const accepted = await read("/v1/team/tree");
  if (record(accepted)?.schema !== "oc.team-tree/2") throw new Error("Managed Team tree unavailable");
  return acceptManagedTeamTree(accepted, actorId);
}
