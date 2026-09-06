import test from "node:test";
import assert from "node:assert/strict";
import { automationTodayMessages } from "../dist/panel/src/automation-today.js";

function task(id, status, title = `Task ${id}`) {
  return {
    id, project: "demo", title, status, revision: `rev-${id}`,
    execution: { mode: "automatic", hand: null },
  };
}

function runtime(sessions = [], policy = {}) {
  return {
    projects: [{ project: "demo", enabled: false, max_concurrency: 1,
      default_runner_ref: null, revision: 0, workspace: null, ...policy }],
    runners: [], sessions, attempts: [],
  };
}

test("automation attention reuses Task and Runtime truth without duplicate blocked items", () => {
  const waiting = {
    ref: "session-1", title: "Need input", category: "waiting_human",
    machine_ref: "machine://sg2", machine_name: "Singapore 2", agent_name: "Pi", harness: "pi",
    context: { origin: "automation", project: "demo", task_id: "1" },
    binding: { binding_id: "binding-1", project: "demo", task_id: "1", origin: "automation" },
    attempt: { attempt_id: "attempt-1" },
  };
  const messages = automationTodayMessages(runtime([waiting]), [{ tasks: [task("1", "blocked", "Fix API")] }]);
  assert.equal(messages.length, 1);
  assert.equal(messages[0].id, "automation-waiting:attempt-1");
  assert.equal(messages[0].severity, "critical");
  assert.equal(messages[0].resolution, "source");
  assert.match(messages[0].action_ref.href, /workbench=execution/);
});

test("automatic ready, running, and completed Tasks land in the intended Today views", () => {
  const sessions = [
    { ref: "session-2", category: "running", context: { origin: "automation", project: "demo", task_id: "2" }, binding: null, attempt: { attempt_id: "attempt-2" } },
    { ref: "session-3", category: "idle", context: { origin: "automation", project: "demo", task_id: "3" }, binding: null, attempt: { attempt_id: "attempt-3" } },
  ];
  const messages = automationTodayMessages(runtime(sessions), [{ tasks: [
    task("2", "running"), task("3", "done"), task("4", "ready"),
  ] }]);
  assert.equal(messages.find((row) => row.id === "automation-running:attempt-2")?.action_ref, undefined);
  assert.equal(messages.find((row) => row.id === "automation-review:attempt-3")?.group, "decision");
  assert.match(messages.find((row) => row.id.startsWith("automation-unroutable:"))?.action_ref.href, /runtime_view=schedules/);
});
