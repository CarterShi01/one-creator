import test from "node:test";
import assert from "node:assert/strict";
import {
  acceptTaskMutation, normalizeTask, taskMutationTarget, taskRecordPage,
} from "../dist/panel/src/project-tasks.js";
import { memoryReadRequest } from "../dist/panel/src/authority.js";

test("automatic Task normalization fails legacy material state closed", () => {
  const task = normalizeTask({
    id: "7", ref: "kanban://demo/_work/7", project: "demo", board: "demo/_work",
    title: "Build", status: "ready", execution: { mode: "automatic", hand: null },
  });
  assert.equal(task?.execution.materials_committed, false);
});

test("Task record projection retains archived Root Tasks", () => {
  const page = taskRecordPage("demo", { total: 1, tasks: [{
    id: "9", ref: "kanban://demo/_work/9", project: "demo", board: "demo/_work",
    title: "Released affair", status: "archived", execution: { mode: "manual" },
    dag: { role: "root", root_id: "9", root_ids: ["9"], size: 3 },
  }] });
  assert.equal(page.tasks[0]?.status, "archived");
  assert.equal(page.tasks[0]?.context_ref, "memory://project/demo/tasks/9/context");
});

test("Memory read boundary accepts Task Context documents but rejects traversal", () => {
  const principal = { kind: "account", id: "founder" };
  const accepted = memoryReadRequest(new URL(
    "https://oc.test/api/memory/read?ref=" + encodeURIComponent(
      "memory://project/demo/tasks/9/context/findings.md"),
  ), principal);
  assert.equal("ref" in accepted, true);
  const rejected = memoryReadRequest(new URL(
    "https://oc.test/api/memory/read?ref=" + encodeURIComponent(
      "memory://project/demo/tasks/9/context/../secret.md"),
  ), principal);
  assert.deepEqual(rejected, { error: "not_found" });
});

test("Task create request id maps only to the existing authority idempotency key", () => {
  const checked = acceptTaskMutation({
    action: "create", request_id: "33a52dce-04d2-4a8e-8f5d-868f691352d6",
    title: "Build", acceptance: ["checks pass"], execution_mode: "automatic",
  });
  assert.equal(checked.ok, true);
  if (!checked.ok) return;
  const target = taskMutationTarget("demo", checked.value);
  assert.equal(target.body.idempotency_key, "33a52dce-04d2-4a8e-8f5d-868f691352d6");
  assert.equal("request_id" in target.body, false);
});

test("automatic Task explicitly using the Project default Agent maps to a bounded no-Team allocation", () => {
  const checked = acceptTaskMutation({
    action: "create", title: "Build", acceptance: ["checks pass"],
    execution_mode: "automatic", use_project_default_agent: true,
  });
  assert.equal(checked.ok, true);
  if (!checked.ok) return;
  const target = taskMutationTarget("demo", checked.value);
  assert.deepEqual(target.body.allocation, {
    state: "no_team_required", assignments: [], alternatives: [],
    rationale: "Founder explicitly selected the Project default Agent in Cockpit Next.", capability_gaps: [],
  });
  assert.equal("use_project_default_agent" in target.body, false);
  assert.equal(acceptTaskMutation({
    action: "create", title: "Manual", acceptance: ["done"],
    execution_mode: "manual", use_project_default_agent: true,
  }).ok, false);
});
