import test from "node:test";
import assert from "node:assert/strict";
import {
  acceptTaskMutation, normalizeTask, taskMutationTarget, taskRecordPage,
} from "../../src/query/views/project-tasks.ts";
import { projectResourceReadRequest } from "../../src/query/views/authority.ts";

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
  assert.equal(page.tasks[0]?.context_ref, "work://task/9/context");
  assert.equal(page.tasks[0]?.project, "demo");
});

test("Project Resource boundary accepts Task documents but rejects traversal", () => {
  const accepted = projectResourceReadRequest(new URL(
    "https://oc.test/api/projects/demo/resources/read?ref=" + encodeURIComponent(
      "project://demo/work/tasks/9/context/findings.md"),
  ), "demo");
  assert.equal("ref" in accepted, true);
  const rejected = projectResourceReadRequest(new URL(
    "https://oc.test/api/projects/demo/resources/read?ref=" + encodeURIComponent(
      "project://demo/work/tasks/9/context/../secret.md"),
  ), "demo");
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

test("automatic Task open to any Agent serving the Project maps to a bounded no-Team allocation", () => {
  const checked = acceptTaskMutation({
    action: "create", title: "Build", acceptance: ["checks pass"],
    execution_mode: "automatic", use_project_default_agent: true,
  });
  assert.equal(checked.ok, true);
  if (!checked.ok) return;
  const target = taskMutationTarget("demo", checked.value);
  assert.deepEqual(target.body.allocation, {
    state: "no_team_required", assignments: [], alternatives: [],
    rationale: "Founder chose to let any Agent serving this Project claim the Task.", capability_gaps: [],
  });
  assert.equal("use_project_default_agent" in target.body, false);
  assert.equal(acceptTaskMutation({
    action: "create", title: "Manual", acceptance: ["done"],
    execution_mode: "manual", use_project_default_agent: true,
  }).ok, false);
});

test("a Task without a Project normalizes to project null and work:// refs", () => {
  const task = normalizeTask({ id: "11", project: null, title: "Loose idea", status: "todo", execution: { mode: "manual" } });
  assert.equal(task?.project, null);
  assert.equal(task?.ref, "work://task/11");
  assert.equal(task?.context_ref, "work://task/11/context");
});

test("Work mutations: create carries the optional Project, the rest name the Task alone", () => {
  const checked = acceptTaskMutation({ action: "create", title: "Loose", acceptance: ["done"], execution_mode: "automatic", use_project_default_agent: true });
  assert.equal(checked.ok, true);
  if (!checked.ok) return;
  const loose = taskMutationTarget(null, checked.value);
  assert.equal(loose.path, "/v1/work/tasks");
  assert.equal("project" in loose.body, false);
  assert.match(loose.body.allocation.rationale, /any connected Agent/);
  assert.equal(taskMutationTarget("demo", checked.value).body.project, "demo");
  const move = acceptTaskMutation({ action: "move", task_id: "11", status: "done" });
  assert.equal(move.ok, true);
  if (!move.ok) return;
  assert.deepEqual(taskMutationTarget("demo", move.value), { path: "/v1/work/tasks/move", body: { task_id: "11", status: "done" } });
});
