import assert from "node:assert/strict";
import test from "node:test";

import { buildTeamTreeSnapshot } from "../dist/panel/src/team-tree.js";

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

test("Team tree snapshot normalizes roster once and has a portable content digest", () => {
  const first = buildTeamTreeSnapshot(roleMap, { roles: [
    { name: "Worker", division: "Delivery", hand: "worker", assignable: false },
    null,
    { name: "Founder", division: "Company", hand: "founder", project: "one-creator", is_orchestrator: true },
    { division: "ignored" },
  ] });
  const second = buildTeamTreeSnapshot(roleMap, { roles: [
    { name: "Worker", division: "Delivery", hand: "worker", assignable: false },
    { name: "Founder", division: "Company", hand: "founder", project: "one-creator", is_orchestrator: true },
  ] });
  assert.equal(first.schema, "oc.team-tree/1");
  assert.deepEqual(first.roster.map((row) => [row.name, row.assignable]), [["Founder", true], ["Worker", false]]);
  assert.equal(first.content_digest, second.content_digest);
  assert.match(first.content_digest, /^sha256:[0-9a-f]{64}$/);
});
