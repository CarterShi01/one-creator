import assert from "node:assert/strict";
import test from "node:test";

import { mobileNextWorkPage } from "../../src/query/views/mobile-next.ts";

const runtime = {
  partial: false,
  sessions: [{
    ref: "session-1", category: "running", pending_elicitations: 0, updated_at: 1_700_000_000_000,
    machine_name: "Mac mini", machine_ref: "host-1", agent_name: "Codex", agent_ref: "agent-1",
    context: { kind: "task", project: "one-creator", task_id: "12" },
  }],
  attempts: [{
    attempt_id: "attempt-1", project: "one-creator", task_id: "12", outcome: "waiting_human",
    resolved_machine_ref: "host-1", resolved_agent_ref: "agent-1", resolved_agent_harness: null,
    updated_at: "2026-09-15T10:00:00.000Z",
  }],
};

test("mobile work projection groups active child work under its root Task", async () => {
  const page = await mobileNextWorkPage(runtime, async (project, taskId) => ({
    project, root_id: "7", selected_id: taskId, cards: [
      { id: "7", title: "发布 Mobile Next", project, status: "running" },
      { id: taskId, title: "实现工作台", project, status: "running" },
    ],
  }));
  assert.equal(page.schema_version, "oc.mobile-next-work/1");
  assert.equal(page.partial, false);
  assert.equal(page.items.length, 1);
  assert.deepEqual(page.items[0], {
    project: "one-creator", root_task_id: "7", title: "发布 Mobile Next", status: "waiting_human",
    machine: "host-1", agent: "agent-1", updated_at: "2026-09-15T10:00:00.000Z", active_task_ids: ["12"],
  });
});

test("mobile work projection exposes unresolved Task graph as partial, never as no work", async () => {
  const page = await mobileNextWorkPage(runtime, async () => { throw new Error("not found"); });
  assert.equal(page.partial, true);
  assert.equal(page.sources.task_graph.availability, "unavailable");
  assert.deepEqual(page.items, []);
});
