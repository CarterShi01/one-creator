import assert from "node:assert/strict";
import test from "node:test";

import { buildTeamTreeSnapshot } from "../dist/panel/src/team-tree.js";

const roleMap = {
  schema: "oc.mcp-role-map/1",
  content_digest: "sha256:fixture",
  surfaces: [{
    id: "runtime", label: "Runtime", server_ref: "mcp://runtime", endpoint: "/mcp",
    execution: "runtime", gateway_tools: [], prompts: [], counts: { role: 1, skill: 0, tool: 0 },
    roots: [{ ref: "role:founder", name: "Founder", description: "", instructions: "", uses: [], sources: [], roles: [], skills: [], tools: [] }],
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
