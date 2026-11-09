import { createHash } from "node:crypto";

export function sealTeamTree(tree) {
  const canonical = (value) => {
    if (Array.isArray(value)) return value.map(canonical);
    if (value !== null && typeof value === "object") {
      return Object.fromEntries(Object.keys(value).sort().map((key) => [key, canonical(value[key])]));
    }
    return value;
  };
  const digest = (value) => `sha256:${createHash("sha256").update(JSON.stringify(canonical(value))).digest("hex")}`;
  delete tree.catalog.content_digest;
  tree.catalog.content_digest = digest(tree.catalog);
  delete tree.content_digest;
  tree.content_digest = digest(tree);
  return tree;
}

/** Explicit wire fixture; actual Journal wire is verified separately. */
export function managedTeamTreeFixture(second = false) {
  const graph = "oc.runtime.team-fixture";
  const generation = second ? "00000000-0000-4000-8000-000000000002" : "00000000-0000-4000-8000-000000000001";
  const revision = second ? "2" : "1";
  const ref = (id) => `ctxg:v1:${Buffer.from(graph).toString("base64url")}:${generation}:${Buffer.from(id).toString("base64url")}`;
  const node = (id, kind, name, parent, ordinal, members = []) => ({
    ref: ref(id), kind, name, description: `${name} description`, presentation: null, plane: "model",
    parent_ref: parent ? ref(parent) : null, ordinal, members, uses: [], dependents: [],
    role: null, skill: null, tool: null, extensions: {},
  });
  const nodes = [
    node("team-id", "role", "accepted-group", null, 0, [{ ref: ref("profile-id"), kind: "role", slot: "child" }]),
    node("profile-id", "role", second ? "renamed" : "worker", "team-id", 0, [
      { ref: ref("skill-id"), kind: "skill", slot: "skill" },
      ...(second ? [{ ref: ref("extra-id"), kind: "skill", slot: "skill" }] : []),
    ]),
    node("skill-id", "skill", "procedure", "profile-id", 0),
    ...(second ? [node("extra-id", "skill", "extra", "profile-id", 1)] : []),
  ];
  nodes[1].description = "Business Profile";
  return sealTeamTree({
    schema: "oc.team-tree/2", source: "accepted-graph", readiness: "read-only-metadata",
    observed_at: "2026-11-07T00:00:00+00:00",
    view: { actor_id: "actor", tenant_id: "tenant", authority_revision: "1", graph_id: graph, revision, generation_uuid: generation },
    root_ref: ref("team-id"),
    identities: nodes.map((item) => ({
      ref: item.ref, node_id: item.ref === ref("team-id") ? "team-id" : item.ref === ref("profile-id") ? "profile-id" : item.ref === ref("skill-id") ? "skill-id" : "extra-id",
      ...(item.ref === ref("profile-id") ? { profile_id: "worker" } : {}),
    })),
    catalog: {
      schema: "contexture.node-catalog/v1",
      application: { name: "Team", mode: "disclosure-only", view: "model", detail: "summary", locale: null, execution_bound: false },
      roots: [ref("team-id")], counts: { role: 2, skill: second ? 2 : 1, tool: 0 }, nodes,
    },
    roster: [{
      name: "worker", division: "Delivery", hand: "external-agent", description: "Business Profile",
      is_orchestrator: false, assignable: false,
      graph_version: { graph_id: graph, node_id: "profile-id", revision, generation_uuid: generation,
        skill_node_ids: second ? ["extra-id", "skill-id"] : ["skill-id"], reference: ref("profile-id") },
    }],
  });
}
