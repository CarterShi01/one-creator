import assert from "node:assert/strict";
import test from "node:test";
import { draftImpactLines } from "../../src/query/views/resource-review.ts";

const empty = { complete: true, truncated: false, project_types: [], allocations: [], method_inputs: [], omissions: [] };

test("a draft with no usage read-out says nothing, and a complete empty one says nobody uses the member", () => {
  assert.deepEqual(draftImpactLines(undefined), []);
  assert.deepEqual(draftImpactLines(empty), ["目前没有项目或任务用到它。"]);
});

test("Projects that use the member as a Type and Tasks that lean on it are named once each", () => {
  const lines = draftImpactLines({ ...empty,
    project_types: [{ ref: "project://research", role: "goal" }, { ref: "project://launch", role: "goal" }],
    allocations: [{ ref: "work://task/7", role: "goal" }],
    method_inputs: [{ ref: "work://task/7", role: "goal" }, { ref: "work://task/9", role: "goal" }] });
  assert.equal(lines.length, 2);
  assert.match(lines[0], /research、launch/);
  assert.match(lines[1], /7、9$/);
});

test("a partial read-out never passes for the whole picture", () => {
  const lines = draftImpactLines({ ...empty, complete: false, omissions: [{ owner: "project", reason: "permission_limited" }] });
  assert.deepEqual(lines, ["还有你看不到或没列完的项目、任务可能也受影响。"]);
  const many = draftImpactLines({ ...empty, project_types: Array.from({ length: 8 }, (_, n) => ({ ref: `project://p${n}`, role: "goal" })) });
  assert.match(many[0], /等 8 个$/);
});
