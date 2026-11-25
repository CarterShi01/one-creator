import assert from "node:assert/strict";
import test from "node:test";

import { buildWorkTree } from "../../src/query/views/work-tree.ts";

/** A Task as the board returns it. */
const task = (id, title, project, deps, dag) => ({
  id, title, project, status: "todo", dependencies: deps, revision: 1, description: "", assignee: null,
  dag: { root_id: dag.root ?? null, root_ids: dag.roots ?? (dag.root ? [dag.root] : []), role: dag.role, size: null },
  execution: { mode: "manual", hand: null },
});

// One affair in "release": 10 (root) waits for 7 and 8; 8 waits for 7; 7 waits for 5.
// 7 is a prerequisite of both 10 and 8: it hangs under 10 (nearer the root) and notes 8.
const tasks = [
  task("10", "发布", "release", ["7", "8"], { root: "10", role: "root" }),
  task("8", "写说明", "release", ["7"], { root: "10", role: "task" }),
  task("7", "打包", "release", ["5"], { root: "10", role: "task" }),
  task("5", "定版本号", "release", [], { root: "10", role: "task" }),
  task("20", "另一件事", "release", [], { root: "20", role: "root" }),
  task("30", "无项目的事", null, [], { root: "30", role: "root" }),
  task("41", "上游没载入", "release", [], { root: "99", role: "task" }),
];

test("project, then the affair's root, then what must be done first; each Task once, nearest the root", () => {
  const rows = buildWorkTree({ tasks, families: new Map(), selected: "8", toggled: new Map() });
  assert.deepEqual(rows.map((row) => [row.depth, row.kind, row.label]), [
    [0, "project", "release"],
    [1, "root", "发布"],
    [2, "task", "打包"],
    [3, "task", "定版本号"],
    [2, "task", "写说明"],
    [1, "root", "另一件事"],
    [1, "loose", "上游没载入"],
    [0, "project", "无项目"],
  ]);
  const pack = rows.find((row) => row.taskId === "7");
  assert.deepEqual(pack.alsoBefore, [{ id: "8", title: "写说明" }]);
  // The opened Task's project and affair are open; another project stays closed until the person opens it.
  assert.equal(rows.find((row) => row.label === "无项目").expanded, false);
  assert.equal(rows.find((row) => row.taskId === "20").expanded, false);
});

test("the family read in full replaces what the board happened to load, and toggles are kept", () => {
  const family = {
    schema_version: "oc.task-dag/2", project: "release", root_id: "10", selected_id: "10", truncated: false,
    cards: [tasks[0], tasks[1], tasks[2], tasks[3], task("6", "签名", "release", [], { root: "10", role: "task" })],
    links: [{ parent: "7", child: "10" }, { parent: "8", child: "10" }, { parent: "7", child: "8" }, { parent: "5", child: "7" }, { parent: "6", child: "8" }],
  };
  const rows = buildWorkTree({ tasks: [tasks[0]], families: new Map([["10", family]]), selected: "10", toggled: new Map([["task:10:7", false]]) });
  assert.deepEqual(rows.map((row) => row.label), ["release", "发布", "打包", "写说明", "签名"]);
  assert.equal(rows.find((row) => row.taskId === "7").expanded, false);
  // Same input, same tree.
  assert.deepEqual(buildWorkTree({ tasks: [tasks[0]], families: new Map([["10", family]]), selected: "10", toggled: new Map() }).map((row) => row.id),
    buildWorkTree({ tasks: [tasks[0]], families: new Map([["10", { ...family, cards: [...family.cards].reverse(), links: [...family.links].reverse() }]]), selected: "10", toggled: new Map() }).map((row) => row.id));
});

test("a Task shared by two roots appears under each, marked", () => {
  const shared = task("3", "共用的准备", "release", [], { roots: ["10", "20"], role: "shared" });
  const a = task("10", "甲", "release", ["3"], { root: "10", role: "root" });
  const b = task("20", "乙", "release", ["3"], { root: "20", role: "root" });
  const rows = buildWorkTree({ tasks: [a, b, shared], families: new Map(), selected: "3", toggled: new Map() });
  const under = rows.filter((row) => row.taskId === "3");
  assert.equal(under.length, 2);
  assert.ok(under.every((row) => row.shared));
  assert.equal(new Set(under.map((row) => row.id)).size, 2);
});
