import assert from "node:assert/strict";
import test from "node:test";
import {
  CHANGE_STATUS_LABELS, changeVersionPath, normalizeChangeDiff, normalizeChangeOperation,
  normalizeChangeOperationDetail, readChangeDiff, readChangeOperation, readChangeOperations,
} from "../../src/query/views/change-history.ts";
import {
  activityFromChangeHistory, activityFromOperations, changeNotices, filterActivity, freshPaths, markReceipts,
} from "../../src/query/views/resource-activity.ts";

const id = `op_20261126_${"a".repeat(32)}`;
const secondId = `op_20261126_${"b".repeat(32)}`;
const delta = `mut_${"c".repeat(32)}`;
const wire = (extra = {}) => ({
  id, intent: "整理项目资料", actor: "principal://alice", status: "completed", source: "mcp",
  scope: ["projects/demo"], paths: ["projects/demo/resources/a.md", "projects/demo/resources/b.md"],
  started_at: "2026-11-26T10:00:00Z", updated_at: "2026-11-26T10:05:00Z",
  finished_at: "2026-11-26T10:05:00Z", mutation_count: 5, resource_count: 2, changed_count: 2,
  history_ids: ["h1", "h2", "h3", "h4", "h5"], errors: [], ...extra,
});
const reader = (value) => ({ get: async () => value, post: async () => value, account: async () => ({}) });

test("five raw history edges become one explicit report without relabeling legacy history", () => {
  const operation = normalizeChangeOperation(wire());
  const entries = ["h1", "h2", "h3", "h4", "h5", "legacy"].map((id) => ({
    id, path: "projects/demo/resources/a.md", actor: "alice", op: "write", source: "files",
    at: "2026-11-26T10:00:00Z", size: 2, before: null, after: "hash",
  }));
  const rows = activityFromChangeHistory([operation], entries);
  assert.equal(rows.length, 2);
  assert.equal(rows[0].operation.id, id);
  assert.equal(rows[0].operation.mutationCount, 5);
  assert.equal(rows[1].key, "legacy");
  assert.equal(rows[1].legacy, true);
  assert.equal(rows[1].operation, undefined);
  assert.equal(activityFromChangeHistory([], entries).length, 6);
});

test("two goals in one session remain two rows; multiple projects do not duplicate one goal", () => {
  const first = normalizeChangeOperation(wire({ scope: ["projects/demo", "projects/other"] }));
  const second = normalizeChangeOperation(wire({ id: secondId, intent: "另一个目标" }));
  const rows = filterActivity(activityFromOperations([first, second]), "project");
  assert.equal(rows.length, 2);
  assert.equal(rows[0].objects.length, 2);
  assert.equal(filterActivity(rows, "project", { kind: "project", id: "other" }).length, 1);
});

test("native Team definitions appear on their member and replace only their linked legacy native row", () => {
  const operation = normalizeChangeOperation(wire({
    source: "owner-commit", scope: ["team/members/worker/definition.json"],
    paths: ["team/members/worker/definition.json"], history_ids: [], owner_history_ids: ["team:2"],
  }));
  const rows = activityFromChangeHistory([operation], [
    { id: "team:1", source: "team", path: "team", op: "seed", at: "2026-11-25T10:00:00Z", actor: "system" },
    { id: "team:2", source: "team", path: "team", op: "commit", at: "2026-11-26T10:00:00Z", actor: "alice", profile: "worker" },
  ]);
  assert.equal(rows.length, 2);
  assert.equal(rows.filter((row) => row.key === "team:2").length, 0);
  assert.equal(filterActivity(rows, "team", { kind: "member", id: "worker" }).length, 1);
  assert.equal(filterActivity(rows, "team", { kind: "member", id: "other" }).length, 0);
});

test("an Operation notice marks only its own report, including every touched path", () => {
  const first = normalizeChangeOperation(wire());
  const second = normalizeChangeOperation(wire({ id: secondId, updated_at: "2026-11-26T11:00:00Z" }));
  const notices = changeNotices([{
    message: { message_type: "project.change", subject_refs: ["project://demo", `oc-app://change-operation/${id}`],
      occurred_at: "2026-11-26T10:00:00Z" }, unseen: true,
  }]);
  const rows = markReceipts(activityFromOperations([first, second]), notices);
  assert.deepEqual(rows.map((row) => row.receipt), [true, false]);
  assert.deepEqual([...freshPaths(rows)], wire().paths);
});

test("partial, failed, interrupted and no-net-change facts survive normalization", () => {
  for (const status of ["partial", "failed", "interrupted", "open", "completed"]) {
    const operation = normalizeChangeOperation(wire({ status, no_net_change: true, interleaved: true,
      errors: [{ type: "WriteError", message: "already committed", committed: true }] }));
    assert.equal(operation.status, status);
    assert.equal(operation.noNetChange, true);
    assert.equal(operation.interleaved, true);
    assert.equal(operation.errors[0].committed, true);
    assert.ok(CHANGE_STATUS_LABELS[status]);
  }
  assert.equal(normalizeChangeOperation(wire({ status: "made-up-success" })).status, "interrupted");
  assert.equal(normalizeChangeOperation({ id: "old-history-id" }), null);
});

test("detail retains resource delta and raw mutation evidence", () => {
  const detail = normalizeChangeOperationDetail({ operation: wire({
    deltas: [{ id: delta, path: "projects/demo/a.md", target: "projects/demo/b.md", kind: "file",
      change: "move", net_change: "unknown", interleaved: true, mutation_ids: ["one", "two"], segments: [{}, {}] }],
    mutations: [{ id: "one", path: "projects/demo/a.md", op: "write", state: "committed",
      before: "sha256:before", after: "sha256:after", history_id: "h1" }],
  }) });
  assert.equal(detail.deltas[0].segmentCount, 2);
  assert.equal(detail.deltas[0].netChange, "unknown");
  assert.equal(detail.deltas[0].change, "move");
  assert.equal(detail.mutations[0].historyId, "h1");
});

test("typed diff preserves CRLF, missing sides, budgets and concurrent segments", () => {
  const diff = normalizeChangeDiff({
    operation_id: id, delta_id: delta, interleaved: true, net_change: "unknown", next_segment: 10,
    segments: [
      { index: 0, kind: "text", unified: "-A\r\n+B\r\n", before: { exists: true, size: 3, newline: "crlf", encoding: "utf-8" },
        after: { exists: false, size: 0 }, truncated: true },
      { index: 1, kind: "binary", before: { exists: true, media_type: "image/png", size: 20 } },
      { index: 2, kind: "too_large", reason: "comparison_budget" },
      { index: 3, kind: "unavailable", reason: "mutation_commit_unconfirmed" },
    ],
  });
  assert.equal(diff.interleaved, true);
  assert.equal(diff.nextSegment, 10);
  assert.equal(diff.segments[0].before.newline, "crlf");
  assert.equal(diff.segments[0].after.exists, false);
  assert.equal(diff.segments[0].truncated, true);
  assert.equal(diff.segments[1].kind, "binary");
  assert.equal(diff.segments[2].reason, "comparison_budget");
  assert.equal(diff.segments[3].kind, "unavailable");
});

test("HTTP helpers use the real endpoints and preserve cancellation and not-found failures", async () => {
  const calls = [];
  const controller = new AbortController();
  const input = {
    ...reader(null), get: async (path, signal) => {
      calls.push({ path, signal });
      return path.includes("/operations?") ? { operations: [wire()], next_cursor: secondId }
        : path.includes("/operation?") ? { operation: wire() }
          : { operation_id: id, delta_id: delta, segments: [{ index: 10, kind: "unavailable" }] };
    },
  };
  const page = await readChangeOperations(input, "projects/demo", "", controller.signal);
  assert.equal(page.operations.length, 1);
  assert.equal(page.nextCursor, secondId);
  assert.equal(calls[0].path, "/v1/change-history/operations?path=projects%2Fdemo&limit=50");
  assert.equal(calls[0].signal, controller.signal);
  assert.equal((await readChangeOperation(input, id)).id, id);
  assert.equal((await readChangeDiff(input, id, delta, 10)).operationId, id);
  await assert.rejects(readChangeOperation(reader(null), id), (error) => error.status === 404);
  await assert.rejects(readChangeOperations(reader(null), "projects"), (error) => error.status === 404);
  await assert.rejects(readChangeOperations(reader({}), "projects"), (error) => error.status === 502);
  await assert.rejects(readChangeDiff(reader({}), id, delta), (error) => error.status === 502);
});

test("invalid paths and version ids are refused before sending a request", async () => {
  const noNetwork = { ...reader(null), get: async () => { throw new Error("must not send"); } };
  await assert.rejects(readChangeOperations(noNetwork, "../private"), (error) => error.status === 400);
  await assert.rejects(readChangeOperation(noNetwork, "../other"), (error) => error.status === 400);
  await assert.rejects(readChangeDiff(noNetwork, id, delta, -1), (error) => error.status === 400);
  assert.throws(() => changeVersionPath(id, delta, "after", -1));
  assert.throws(() => changeVersionPath(id, delta, "credential", 0));
  assert.match(changeVersionPath(id, delta, "before", 2), /side=before&segment=2$/);
});
