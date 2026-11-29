import assert from "node:assert/strict";
import test from "node:test";

import { acceptManagedTeamTree, readTeamTreeSnapshot } from "../../src/query/views/team-tree.ts";
import { managedTeamTreeFixture, sealTeamTree } from "../../../contract/fixtures/managed-team-tree.mjs";
import { projectTeam } from "../../src/query/views/team.ts";

const roleMap = {
  schema: "oc.mcp-role-map/2",
  content_digest: "sha256:fixture",
  surfaces: [{
    id: "runtime", label: "Runtime", server_ref: "mcp://runtime", endpoint: "/mcp",
    execution: "runtime", gateway_tools: [], prompts: [],
    catalog: {
      schema: "contexture.node-catalog/v1", content_digest: "sha256:catalog",
      application: { name: "fixture", mode: "runtime", view: "model", detail: "definition", locale: null, execution_bound: true },
      roots: ["team"], counts: { role: 1, skill: 0, tool: 0 },
      nodes: [{ ref: "team", name: "team", kind: "role", description: "", presentation: null, plane: "model", parent_ref: null, ordinal: 0, members: [], uses: [], dependents: [], role: { authored_instructions: "", effective_instructions: "", pre_process_ref: null, post_process_ref: null }, skill: null, tool: null, extensions: {} }],
    },
  }],
};

test("accepted Team is independent of static RoleMap and carries one generation", async () => {
  const first = await acceptManagedTeamTree(managedTeamTreeFixture(), "actor");
  const second = await acceptManagedTeamTree(managedTeamTreeFixture(true), "actor");
  assert.equal(first.identities[1].node_id, second.identities[1].node_id);
  assert.equal(second.roster[0].name, "worker");
  assert.equal(second.catalog.nodes[1].name, "renamed");
  assert.deepEqual(second.roster[0].graph_version.skill_node_ids, ["extra-id", "skill-id"]);
  assert.deepEqual(projectTeam({ roles: second.roster }, null, null).portal.roles[0].graph_version, second.roster[0].graph_version);
});

test("the views layer reads only the managed Team tree; there is no static Team source", async () => {
  const paths = [];
  const tree = managedTeamTreeFixture(true);
  assert.deepEqual(await readTeamTreeSnapshot(async (path) => { paths.push(path); return tree; }, "actor"), tree);
  assert.deepEqual(paths, ["/v1/team/tree"]);
  await assert.rejects(readTeamTreeSnapshot(async () => null, "actor"), /Managed Team tree unavailable/);
  await assert.rejects(readTeamTreeSnapshot(async () => ({ schema: "oc.team-tree-source/1", source: "static" }), "actor"),
    /Managed Team tree unavailable/);
});

test("managed payload rejects missing/mixed/partial/duplicate identity and wrong actor", async () => {
  for (const mutate of [
    (tree) => { delete tree.roster[0].graph_version; },
    (tree) => { tree.roster[0].graph_version.revision = "1"; },
    (tree) => { tree.roster[0].graph_version.reference = tree.root_ref; },
    (tree) => { tree.roster[0].graph_version.skill_node_ids = []; },
    (tree) => { tree.identities.push(tree.identities[0]); },
    (tree) => { tree.catalog.nodes.push(tree.catalog.nodes[0]); },
    (tree) => { tree.catalog.nodes[1].parent_ref = null; },
    (tree) => { tree.catalog.nodes[1].members[0].kind = "tool"; },
    (tree) => { tree.catalog.nodes[1].uses = ["hidden"]; },
    (tree) => { tree.roster = []; },
    (tree) => { tree.view.generation_uuid = "bad"; },
    (tree) => { tree.source = "static"; },
    (tree) => { tree.readiness = "active"; },
    (tree) => { tree.roster[0].assignable = true; },
    (tree) => { tree.roster[0].is_orchestrator = true; },
    (tree) => { tree.roster[0].description = "different card"; },
    (tree) => { tree.catalog.application.execution_bound = true; },
    (tree) => { tree.catalog.nodes[0].role = { instructions: "unreviewed" }; },
  ]) {
    const tree = managedTeamTreeFixture(true);
    mutate(tree);
    sealTeamTree(tree);
    await assert.rejects(acceptManagedTeamTree(tree, "actor"));
  }
  await assert.rejects(acceptManagedTeamTree(managedTeamTreeFixture(), "other"), /actor differs/);
  const tampered = managedTeamTreeFixture();
  tampered.catalog.nodes[1].name = "source-write";
  await assert.rejects(acceptManagedTeamTree(tampered, "actor"), /digest mismatch/);
  const paths = managedTeamTreeFixture();
  paths.catalog.nodes[1].description = "/home/private-person/storage/draft";
  paths.roster[0].description = paths.catalog.nodes[1].description;
  sealTeamTree(paths);
  const redacted = await acceptManagedTeamTree(paths, "actor");
  assert.doesNotMatch(redacted.catalog.nodes[1].description, /private-person/);
  assert.equal(redacted.roster[0].graph_version.reference, paths.roster[0].graph_version.reference);
  assert.deepEqual(await acceptManagedTeamTree(redacted, "actor"), redacted);
});

test("native business Roles have stable role keys and no forged execution Hand", async () => {
  const tree = managedTeamTreeFixture(true);
  const identity = tree.identities.find((row) => row.profile_id === "worker");
  delete identity.profile_id;
  identity.role_id = "research";
  Object.assign(tree.roster[0], {
    name: "research", title: "研究做法", origin: "market", hand: "", execution_profile: false,
  });
  tree.catalog.nodes.find((node) => node.kind === "skill").name = "kanban-orchestrator";
  sealTeamTree(tree);
  const accepted = await acceptManagedTeamTree(tree, "actor");
  assert.equal(accepted.roster[0].name, "research");
  assert.equal(accepted.roster[0].hand, "");
  assert.equal(accepted.roster[0].execution_profile, false);
  assert.equal(accepted.identities[1].role_id, "research");
  const forged = structuredClone(tree);
  forged.roster[0].hand = "codex";
  sealTeamTree(forged);
  await assert.rejects(acceptManagedTeamTree(forged, "actor"), /cannot assert execution/);
});
