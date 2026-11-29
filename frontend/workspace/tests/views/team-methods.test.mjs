import assert from "node:assert/strict";
import test from "node:test";

import { parseTeamMethodRead, parseTeamMethods } from "../../../contract/team-tree.ts";
import { managedTeamTreeFixture, sealTeamTree } from "../../../contract/fixtures/managed-team-tree.mjs";
import { acceptManagedTeamTree } from "../../src/query/views/team-tree.ts";
import { buildTeamGraph } from "../../src/surfaces/operations/team-graph.ts";
import { readTeamMethod } from "../../src/surfaces/operations/team-method-read.ts";

function method() {
  const tree = managedTeamTreeFixture();
  const version = tree.roster[0].graph_version;
  return {
    ref: version.reference, node_id: version.node_id, name: "研究", kind: "role",
    description: "Preserve evidence", role: "research", role_ref: version.reference, origin: "captured",
    graph_version: {
      ...version, definition_digest: `sha256:${"a".repeat(64)}`, manifest_digest: `sha256:${"b".repeat(64)}`,
      profile_digest: `sha256:${"c".repeat(64)}`,
    },
  };
}

test("Team method index keeps native identity, exact version and origin without eager bodies", () => {
  const row = method();
  const parsed = parseTeamMethods({ schema: "oc.team-methods/1", methods: [{ ...row, content: "not an index field" }], count: 1, truncated: true });
  assert.deepEqual(parsed.methods, [row]);
  assert.equal(parsed.truncated, true);
  for (const corrupt of [
    { ...row, node_id: "different" },
    { ...row, kind: "tool" },
    { ...row, ref: row.role },
    { ...row, graph_version: { ...row.graph_version, definition_digest: "latest" } },
  ]) {
    assert.throws(() => parseTeamMethods({ schema: "oc.team-methods/1", methods: [corrupt], count: 1, truncated: false }));
  }
});

test("Team method bodies account UTF-8 bytes and never claim a truncated read is complete", () => {
  const row = method();
  const body = parseTeamMethodRead({ ...row, content: "查🙂", bytes: 7, total_bytes: 10, truncated: true });
  assert.equal(body.bytes, 7);
  assert.equal(body.truncated, true);
  assert.throws(() => parseTeamMethodRead({ ...row, content: "查🙂", bytes: 2, total_bytes: 10, truncated: true }));
  assert.throws(() => parseTeamMethodRead({ ...row, content: "查🙂", bytes: 7, total_bytes: 10, truncated: false }));
});

test("the Team page reader sends its exact default budget and forwards AbortSignal separately", async () => {
  const row = method();
  const content = "先核对一手来源，再把事实与推断分开。";
  const bytes = new TextEncoder().encode(content).byteLength;
  const controller = new AbortController();
  const calls = [];
  const client = {
    async get(path, signal) {
      calls.push({ path, signal });
      return { ...row, content, bytes, total_bytes: bytes, truncated: false, text_only: true };
    },
  };
  const body = await readTeamMethod(client, row.ref, { signal: controller.signal });
  assert.equal(bytes, 54);
  assert.equal(body.content, content);
  assert.equal(body.bytes, 54);
  assert.equal(calls.length, 1);
  const request = new URL(calls[0].path, "https://team.test");
  assert.equal(request.pathname, "/v1/team/method");
  assert.equal(request.searchParams.get("ref"), row.ref);
  assert.equal(request.searchParams.get("byte_budget"), "262144");
  assert.deepEqual([...request.searchParams.keys()], ["ref", "byte_budget"]);
  assert.equal(calls[0].signal, controller.signal);
  await assert.rejects(readTeamMethod(client, row.ref, { byteBudget: 53 }), /exceeds the requested byte budget/);
});

test("the Team page reader rejects the observed malformed 60-byte fixture without repairing it", async () => {
  const row = method();
  const client = {
    async get() {
      return { ...row, content: "先核对一手来源，再把事实与推断分开。",
        bytes: 60, total_bytes: 60, truncated: false, text_only: true };
    },
  };
  await assert.rejects(readTeamMethod(client, row.ref), /Invalid Team method byte budget/);
});

test("the Team page reader preserves zero budgets and refuses invalid or signal-as-budget arguments", async () => {
  const row = method();
  const calls = [];
  const client = {
    async get(path) {
      calls.push(path);
      return { ...row, content: "", bytes: 0, total_bytes: 54, truncated: true };
    },
  };
  const body = await readTeamMethod(client, row.ref, { byteBudget: 0 });
  assert.equal(body.bytes, 0);
  assert.equal(new URL(calls[0], "https://team.test").searchParams.get("byte_budget"), "0");
  for (const byteBudget of [-1, 1.5, 1048577, false, "262144", new AbortController().signal]) {
    await assert.rejects(readTeamMethod(client, row.ref, { byteBudget }), RangeError);
  }
  assert.equal(calls.length, 1);
});

test("the Team page reader refuses a different returned native generation", async () => {
  const row = method();
  const newer = managedTeamTreeFixture(true).roster[0].graph_version;
  const client = {
    async get() {
      return { ...row, ref: newer.reference, graph_version: { ...row.graph_version, ...newer },
        content: "Exact", bytes: 5, total_bytes: 5, truncated: false };
    },
  };
  await assert.rejects(readTeamMethod(client, row.ref), /方法返回了不同版本/);
});

test("accepted management Roles stay out of the business member model", async () => {
  const tree = managedTeamTreeFixture();
  const prefix = tree.root_ref.split(":").slice(0, 4).join(":");
  const ref = `${prefix}:${Buffer.from("management-id").toString("base64url")}`;
  const root = tree.catalog.nodes.find((node) => node.ref === tree.root_ref);
  const ordinal = root.members.length;
  root.members.push({ ref, kind: "role", slot: "child" });
  tree.catalog.nodes.push({
    ref, kind: "role", name: "system-management", description: "Not a business member",
    presentation: null, plane: "model", parent_ref: tree.root_ref, ordinal, members: [],
    uses: [], dependents: [], role: null, skill: null, tool: null, extensions: {},
  });
  tree.identities.push({ ref, node_id: "management-id" });
  tree.catalog.counts.role += 1;
  sealTeamTree(tree);
  const model = buildTeamGraph(await acceptManagedTeamTree(tree, "actor"));
  assert.equal(model.counts.roles, 1);
  assert.ok(!model.nodes.some((node) => node.label === "system-management"));
});
