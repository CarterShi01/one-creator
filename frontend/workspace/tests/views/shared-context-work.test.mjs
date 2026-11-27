import test from "node:test";
import assert from "node:assert/strict";
import { acceptTaskMutation, normalizeTask, taskDag, taskMutationTarget } from "../../src/query/views/project-tasks.ts";
import { buildWorkTree } from "../../src/query/views/work-tree.ts";

const task = (id, root = id, changes = {}) => ({
  id, title: `Task ${id}`, status: "todo", dependencies: [], project: null,
  execution: { mode: "manual" },
  dag: { root_id: root, root_ids: [root], role: id === root ? "root" : "task", size: 2 },
  ...changes,
});

test("manual work can be recorded before defining acceptance", () => {
  const checked = acceptTaskMutation({ action: "create", title: "Later" });
  assert.equal(checked.ok, true);
  const target = taskMutationTarget(null, checked.value);
  assert.equal("acceptance" in target.body, false);
  assert.equal("required_capabilities" in target.body, false);
  assert.equal(acceptTaskMutation({ action: "create", title: "Auto", execution_mode: "automatic" }).ok, false);
});

test("scoped prerequisites retain CAS and never become a group mutation", () => {
  const checked = acceptTaskMutation({ action: "add_dependency", task_id: "2", depends_on: "1",
    dependency_scope: "affair", expected_revision: "7" });
  assert.equal(checked.ok, true);
  assert.deepEqual(taskMutationTarget(null, checked.value).body, {
    task_id: "2", depends_on: "1", dependency_scope: "affair", expected_revision: "7",
  });
  assert.equal(acceptTaskMutation({ action: "add_dependency", task_id: "2", depends_on: "1", dependency_scope: "group" }).ok, false);
});

test("the Task projection retains selected inputs and whole-affair progress", () => {
  const row = normalizeTask(task("1", "1", {
    context_bindings: [{ ref: "project://a/context/notes/a.md", required: true,
      usage: "Evidence", version: { etag: "1".repeat(64) } }],
    affair_summary: { state: "running", members_total: 2, members_done: 0,
      running: 1, blocked: 0, ready: 0, integration_pending: true },
  }));
  assert.equal(row.context_bindings.length, 1);
  assert.equal(row.affair_summary.state, "running");
  assert.equal(row.status, "todo");
});

test("invalid whole-affair state is refused instead of displaying invented progress", () => {
  assert.throws(() => normalizeTask(task("1", "1", { affair_summary: { state: "done" } })), /summary/);
});

test("external prerequisites are separate from affair members", () => {
  const graph = taskDag({
    root_id: "2", selected_id: "2", cards: [task("2")], links: [], truncated: false,
    external_prerequisites: [{ ref: "work://task/1", id: "1", title: "Independent", available: true }],
  });
  assert.equal(graph.cards.length, 1);
  assert.equal(graph.external_prerequisites[0].id, "1");
});

test("steps without a handoff edge remain visible under their explicit affair", () => {
  const cards = [normalizeTask(task("1")), normalizeTask(task("2", "1"))];
  const rows = buildWorkTree({ tasks: cards, selected: "2", toggled: new Map(),
    families: new Map([["1", { root_id: "1", selected_id: "2", cards, links: [], truncated: false }]]) });
  assert.equal(rows.some((row) => row.taskId === "2" && row.kind === "task"), true);
});
