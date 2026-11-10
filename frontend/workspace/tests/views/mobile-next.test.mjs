import assert from "node:assert/strict";
import test from "node:test";

import { mobileNextWorkPage } from "../../src/query/views/mobile-next.ts";

function lease(taskId, state, at, progress = null) {
  return {
    lease_id: `lease-${taskId}`, project: "one-creator", task_id: taskId, attempt_no: 1, state,
    expires_at: "2026-09-15T11:00:00.000Z", holder: { agent: "codex", label: "Codex · Mac mini", key: "k-1" },
    control: { desired: "continue", note: null, pause_reason: null, revision: 0 }, control_delivered: true,
    question: state === "waiting_human" ? { id: "q-1", text: "Ship?", options: [], asked_at: at } : null,
    answer: null, last_progress: progress ? { summary: progress, at } : null, close: null,
    created_at: "2026-09-15T09:00:00.000Z", updated_at: at,
  };
}

const project = "one-creator";
const dag = async (taskId) => ({
  project, root_id: "7", selected_id: taskId, cards: [
    { id: "7", title: "发布 Mobile Next", project, status: "running" },
    { id: "12", title: "实现工作台", project, status: "running" },
    { id: "13", title: "写测试", project, status: "running" },
  ],
});

test("held leases group under their root affair, a waiting question first", async () => {
  const page = await mobileNextWorkPage([
    lease("12", "active", "2026-09-15T10:00:00.000Z", "UI done"),
    lease("13", "waiting_human", "2026-09-15T09:30:00.000Z"),
  ], dag, "2026-09-15T10:05:00.000Z");
  assert.equal(page.schema_version, "oc.mobile-next-work/2");
  assert.equal(page.partial, false);
  assert.equal(page.items.length, 1);
  assert.deepEqual(page.items[0], {
    project: "one-creator", root_task_id: "7", title: "发布 Mobile Next", status: "waiting_human",
    agent: "Codex · Mac mini", progress: null, updated_at: "2026-09-15T09:30:00.000Z", active_task_ids: ["13", "12"],
  });
});

test("closed leases are not in progress", async () => {
  const page = await mobileNextWorkPage([lease("12", "succeeded", "2026-09-15T10:00:00.000Z")], dag);
  assert.deepEqual(page.items, []);
  assert.equal(page.partial, false);
});

test("an unresolved Task graph is partial, never as no work", async () => {
  const page = await mobileNextWorkPage([lease("12", "active", "2026-09-15T10:00:00.000Z")], async () => { throw new Error("not found"); });
  assert.equal(page.partial, true);
  assert.equal(page.sources.task_graph.availability, "unavailable");
  assert.deepEqual(page.items, []);
});

test("a Task without a Project groups by its root id and reads project null", async () => {
  const projectless = { ...lease("12", "active", "2026-09-15T10:00:00.000Z"), project: null };
  const page = await mobileNextWorkPage([projectless], async (taskId) => ({
    project: null, root_id: "7", selected_id: taskId, cards: [
      { id: "7", title: "整理想法", project: null, status: "running" },
      { id: "12", title: "写下来", project: null, status: "running" },
    ],
  }));
  assert.equal(page.items.length, 1);
  assert.equal(page.items[0].project, null);
  assert.equal(page.items[0].root_task_id, "7");
});
