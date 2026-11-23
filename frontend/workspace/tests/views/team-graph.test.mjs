import assert from "node:assert/strict";
import test from "node:test";

import { buildTeamGraph } from "../../src/surfaces/operations/team-graph.ts";

const node = (ref, kind, members = []) => ({
  ref, name: ref.split("/").pop(), kind, description: "", presentation: null, plane: "model",
  parent_ref: ref.includes("/") ? ref.slice(0, ref.lastIndexOf("/")) : null, ordinal: 0, members, uses: [],
  dependents: [], extensions: {},
  role: kind === "role" ? { authored_instructions: "", effective_instructions: "", pre_process_ref: null, post_process_ref: null } : null,
  skill: kind === "skill" ? { authored_instructions: "", effective_instructions: "" } : null,
  tool: kind === "tool" ? { read_only: true, input_schema: { type: "object", properties: {} } } : null,
});

test("Team management Tools and Skills on the team root are not shown as members", () => {
  const nodes = [
    node("team", "role", [
      { ref: "team/dev", kind: "role", slot: "child" },
      { ref: "team/inspect-team", kind: "skill", slot: "skill" },
      { ref: "team/list-roster", kind: "tool", slot: "tool" },
      { ref: "team/create-draft", kind: "tool", slot: "tool" },
    ]),
    node("team/dev", "role", [{ ref: "team/dev/review", kind: "skill", slot: "skill" }]),
    node("team/dev/review", "skill"),
    node("team/inspect-team", "skill"),
    node("team/list-roster", "tool"),
    node("team/create-draft", "tool"),
  ];
  const roleMap = {
    schema: "oc.mcp-role-map/2", content_digest: "sha256:fixture",
    surfaces: [{
      id: "runtime", label: "Runtime", server_ref: "mcp://runtime", endpoint: "/mcp",
      execution: "runtime", gateway_tools: [], prompts: [],
      catalog: {
        schema: "contexture.node-catalog/v1", content_digest: "sha256:catalog",
        application: { name: "fixture", mode: "runtime", view: "model", detail: "definition", locale: null, execution_bound: true },
        roots: ["team"], counts: { role: 2, skill: 2, tool: 2 }, nodes,
      },
    }],
  };
  const graph = buildTeamGraph(roleMap);
  assert.ok(graph);
  const roles = graph.nodes.filter((row) => row.kind === "role");
  assert.deepEqual(roles.map((row) => row.ref), ["team/dev"]);
  assert.equal(graph.counts.roles, 1);
  assert.deepEqual(graph.byId.get(graph.rootId).childIds, [roles[0].id]);
  assert.ok(!graph.nodes.some((row) => ["team/list-roster", "team/create-draft", "team/inspect-team"].includes(row.ref)));
});
