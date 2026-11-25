import assert from "node:assert/strict";
import test from "node:test";

import { sessionCounts, sessionOutputDestination, sessionStatusTone } from "../../src/query/views/agent-sessions.ts";

const session = (status) => ({ status });

test("Session status counts and tones keep discovery separate from review", () => {
  assert.deepEqual(sessionCounts([
    session("discovered"), session("discovered"), session("pending"), session("archived"), session("not_archived"),
  ]), { discovered: 2, pending: 1, archived: 1, not_archived: 1 });
  assert.deepEqual(sessionStatusTone, {
    discovered: "attention", pending: "attention", archived: "ok", not_archived: "idle",
  });
});

test("archive output pointers open their owning resource without a reverse index", () => {
  const project = sessionOutputDestination({ kind: "page", ref: "project://demo/context/resources/releases/plan.md" });
  assert.equal(project.label, "打开项目资料");
  assert.match(project.href, /v=projects/);
  assert.match(project.href, /obj=project%3Ademo/);
  assert.match(project.href, /path=releases/);
  assert.deepEqual(sessionOutputDestination({ kind: "task", ref: "work://task/42" }),
    { href: "/cockpit?v=work&work_view=dag&task=42&sel=42", label: "打开工作" });
  assert.deepEqual(sessionOutputDestination({ kind: "team_draft", ref: "draft-7" }),
    { href: "/cockpit?v=team", label: "打开团队" });
  assert.equal(sessionOutputDestination({ kind: "page", ref: "project://bad/path" }), null);
  assert.equal(sessionOutputDestination({ kind: "task", ref: "not-a-task" }), null);
});
