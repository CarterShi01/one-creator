import assert from "node:assert/strict";
import test from "node:test";

import { ACTION_CONDITIONS } from "../../../contract/actions.ts";
import { agentFacts, memberFacts, projectFacts, taskFacts } from "../../src/query/views/resource-facts.ts";

const list = (set) => [...set].sort();

test("each fact a page reports is one of the shared conditions", () => {
  const reported = [
    ...projectFacts({ status: "active" }, { page: true, folder: true, writable: true }),
    ...projectFacts({ status: "paused" }, { page: false, folder: false, writable: false }),
    ...taskFacts({ status: "running", upgrade_required: true }, { state: "active" }),
    ...memberFacts({}), ...agentFacts({ client_id: "c" }),
  ];
  for (const name of reported) assert.ok(name in ACTION_CONDITIONS, name);
});

test("project facts follow its status and what is opened inside it", () => {
  assert.deepEqual(list(projectFacts({ status: "active" }, { page: false, folder: false, writable: false })), ["project.active", "project.open"]);
  assert.deepEqual(list(projectFacts({ status: "paused" }, { page: true, folder: false, writable: true })),
    ["project.item-selected", "project.open", "project.page-selected", "project.paused"]);
  // An archived Project's materials stay read-only regardless of folder.
  assert.deepEqual(list(projectFacts({ status: "archived" }, { page: true, folder: false, writable: false })), []);
  assert.deepEqual(list(projectFacts({ status: "active" }, { page: false, folder: true, writable: true })),
    ["project.active", "project.item-selected", "project.open"]);
});

test("task, member and Agent facts", () => {
  assert.deepEqual(list(taskFacts({ status: "todo" }, null)), ["task.unfinished"]);
  assert.deepEqual(list(taskFacts({ status: "running" }, { state: "waiting_human" })),
    ["task.continuing", "task.controllable", "task.held", "task.unfinished"]);
  assert.deepEqual(list(taskFacts({ status: "done", upgrade_required: true }, { state: "succeeded" })), ["task.upgrade-required"]);
  assert.deepEqual(list(memberFacts({ candidate: { title: "x" } })), []);
  assert.deepEqual(list(memberFacts({})), ["member.accepted"]);
  assert.deepEqual(list(agentFacts({ client_id: "" })), []);
  assert.deepEqual(list(agentFacts({ client_id: "oauth-1" })), ["agent.mcp"]);
});

test("whole-affair controls do not require a lease and pause and resume never appear together", () => {
  const task = { status: "ready", dag: { role: "root" } };
  assert.deepEqual(list(taskFacts(task, null)), ["task.continuing", "task.controllable", "task.unfinished"]);
  for (const affair_control of ["pause", "stop"]) {
    assert.deepEqual(list(taskFacts({ ...task, affair_control }, null)),
      ["task.controllable", "task.paused", "task.unfinished"]);
  }
  assert.deepEqual(list(taskFacts({ status: "ready", dag: { role: "task" } }, null)), ["task.unfinished"]);
  assert.deepEqual(list(taskFacts({ ...task, status: "archived" }, null)), []);
  const pausedStep = taskFacts({ status: "running", dag: { role: "task" } },
    { state: "active", control: { desired: "pause" } });
  assert.equal(pausedStep.has("task.paused"), true);
  assert.equal(pausedStep.has("task.continuing"), false);
});
