import test from "node:test";
import assert from "node:assert/strict";
import {
  acceptTaskMutation, normalizeTask, taskMutationTarget,
} from "../dist/panel/src/project-tasks.js";

test("automatic Task normalization fails legacy material state closed", () => {
  const task = normalizeTask({
    id: "7", ref: "kanban://demo/_work/7", project: "demo", board: "demo/_work",
    title: "Build", status: "ready", execution: { mode: "automatic", hand: null },
  });
  assert.equal(task?.execution.materials_committed, false);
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
