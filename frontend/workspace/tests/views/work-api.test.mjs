import assert from "node:assert/strict";
import test from "node:test";

import { mutateWorkTask, readTaskDag, taskBoardColumnPage, taskContext, workProjectFilter, workTask } from "../../src/query/views/work.ts";

function recorder(answer) {
  const calls = [];
  return {
    calls,
    reader: {
      get: async (path) => { calls.push({ method: "GET", path }); return answer(path); },
      post: async (path, body) => { calls.push({ method: "POST", path, body }); return { ok: true }; },
      account: async () => ({}),
    },
  };
}

const task = { id: "7", project: null, title: "Loose", status: "todo", execution: { mode: "manual" }, dag: { role: "root", root_id: "7", root_ids: ["7"], size: 1 } };

test("Work reads take an optional Project filter and address Tasks by id alone", async () => {
  const { calls, reader } = recorder((path) => path.startsWith("/v1/work/board")
    ? { status: "todo", tasks: [task] }
    : path.startsWith("/v1/work/dag") ? { project: null, root_id: "7", selected_id: "7", cards: [task], links: [] }
    : task);
  const all = await taskBoardColumnPage(reader, { status: "todo" });
  await taskBoardColumnPage(reader, { status: "todo", project: "none" });
  await taskBoardColumnPage(reader, { status: "todo", project: "demo", q: "x" });
  const dag = await readTaskDag(reader, "7");
  const one = await workTask(reader, "7");
  await taskContext(reader, "7");
  assert.equal(all.tasks[0].project, null);
  assert.equal(dag.project, null);
  assert.equal(one.ref, "work://task/7");
  assert.deepEqual(calls.map((call) => call.path), [
    "/v1/work/board?status=todo&limit=20&level=root",
    "/v1/work/board?status=todo&limit=20&level=root&project=none",
    "/v1/work/board?status=todo&limit=20&level=root&project=demo&query=x",
    "/v1/work/dag?task_id=7&limit=100",
    "/v1/work/task?task_id=7",
    "/v1/work/context?task_id=7&limit=262144",
  ]);
});

test("Work writes: create with or without a Project; malformed input never reaches OC", async () => {
  const { calls, reader } = recorder(() => null);
  await mutateWorkTask(reader, { action: "create", title: "Loose", acceptance: ["done"] });
  await mutateWorkTask(reader, { action: "create", title: "Scoped", acceptance: ["done"] }, "demo");
  await mutateWorkTask(reader, { action: "archive", task_id: "7" }, "demo");
  assert.equal("project" in calls[0].body, false);
  assert.equal(calls[1].body.project, "demo");
  assert.deepEqual(calls[2], { method: "POST", path: "/v1/work/tasks/archive", body: { task_id: "7" } });
  assert.throws(() => readTaskDag(reader, "../7"));
  await assert.rejects(workTask(reader, "x"));
  await assert.rejects(mutateWorkTask(reader, { action: "create", title: "x", acceptance: ["y"] }, "../etc"));
  await assert.rejects(taskBoardColumnPage(reader, { status: "todo", project: "a/b" }));
  assert.equal(calls.length, 3);
  assert.equal(workProjectFilter(undefined), "");
  assert.equal(workProjectFilter("none"), "none");
  assert.throws(() => workProjectFilter("a b"));
});
