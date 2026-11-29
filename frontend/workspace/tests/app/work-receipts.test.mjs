import assert from "node:assert/strict";
import test from "node:test";
import { QueryClient } from "@tanstack/react-query";

import { reconcileWorkTaskReceipt } from "../../src/query/work.receipts.ts";

const cached = {
  id: "41", ref: "work://task/41", context_ref: "work://task/41/context", project: "demo",
  title: "Ship", description: "", status: "running", assignee: null, dependencies: [],
  dag: { root_id: "41", root_ids: ["41"], role: "root", size: 1 },
  execution: { mode: "manual", hand: null, materials_committed: true, unattended: false, machine: null, agent: null },
  revision: "5", plan_pending: null, affair_control: null,
  affair_summary: { state: "running", members_total: 1, members_done: 0, running: 1, blocked: 0, ready: 0, integration_pending: false },
};

function receipt(revision, status = "todo") {
  return { ok: true, task: {
    id: "41", project: "demo", title: "Ship", description: "", status,
    execution: { mode: "manual" }, dependencies: [], revision,
  } };
}

test("a Work write receipt advances CAS state without erasing read-only DAG projections", () => {
  const client = new QueryClient();
  client.setQueryData(["work", "task", "41"], cached);

  reconcileWorkTaskReceipt(receipt("7"), client);
  const next = client.getQueryData(["work", "task", "41"]);
  assert.equal(next.revision, "7");
  assert.equal(next.status, "todo");
  assert.deepEqual(next.dag, cached.dag);
  assert.deepEqual(next.affair_summary, cached.affair_summary);

  reconcileWorkTaskReceipt(receipt("6", "blocked"), client);
  assert.equal(client.getQueryData(["work", "task", "41"]).revision, "7");
  assert.equal(client.getQueryData(["work", "task", "41"]).status, "todo");
});

test("a mutation receipt does not seed an incomplete Task read projection", () => {
  const client = new QueryClient();
  reconcileWorkTaskReceipt(receipt("7"), client);
  assert.equal(client.getQueryData(["work", "task", "41"]), undefined);
});
