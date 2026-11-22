import assert from "node:assert/strict";
import test from "node:test";

import { filterReview, reviewFromAttention, reviewFromDrafts, reviewFromSessions } from "../../src/query/views/resource-review.ts";
import {
  activityFromAgentChanges, activityFromHistory, activityPath, actorLabel, changeNotices, filterActivity, freshPaths,
  markReceipts, whenLabel,
} from "../../src/query/views/resource-activity.ts";

const message = (type, subjects, extra = {}) => ({
  message: { ref: `message://${type}/${subjects.join(",")}`, message_type: type, subject_refs: subjects,
    summary: extra.summary ?? type, occurred_at: extra.at ?? "2026-11-22T09:00:00Z" },
  effective_disposition: extra.disposition ?? "unread", unseen: extra.unseen ?? false,
  decision: extra.decision ?? null, waiting_on: "you", module: "work",
});

const attention = [
  message("project.knowledge-promotion.pending", ["project://site", "work://task/12", "project-knowledge://p1"], { at: "2026-11-22T08:00:00Z" }),
  message("work.lease.waiting", ["project://site", "work://task/7", "task://lease/L1"]),
  message("work.lease.blocked", ["work://task/9"]),
  message("operations.component.red", []),
  message("automation.unclassified", [], { decision: { decision_id: "d1", confirm: "pending", task_ref: "work://task/30", note: "要不要开一个任务整理访谈？" } }),
];

test("attention kinds become Review cards; blocked tasks and alerts do not", () => {
  const items = reviewFromAttention(attention);
  assert.deepEqual(items.map((item) => item.kind), ["promotion", "question", "confirm"]);
  assert.equal(items[0].project, "site");
  assert.equal(items[0].promotionId, "p1");
  assert.equal(items[1].taskId, "7");
  assert.equal(items[2].decisionId, "d1");
  assert.equal(items[2].taskId, "30");
});

test("Review filters by resource and by the selected object", () => {
  const items = [
    ...reviewFromAttention(attention),
    ...reviewFromSessions([
      { session_ref: "r1", title: "讨论首屏文案", status: "pending", plan_digest: "sha", project: "site",
        agent: { client_id: "c1", label: "Claude Code", kind: "agent", agent_key: "connection-cc" },
        allowed_decisions: ["approve_exact", "dismiss"], updated_at: "2026-11-22T07:00:00Z",
        outputs: [{ kind: "page", ref: null, title: "首屏", state: "planned" }] },
      { session_ref: "r2", title: "旧的", status: "archived", plan_digest: "sha2", project: "site", agent: null,
        allowed_decisions: [], updated_at: "2026-11-22T07:00:00Z", outputs: [] },
    ]),
    ...reviewFromDrafts([
      { draft_id: "t1", kind: "role", status: "pending", title: "增加回滚检查", reason: "发布检查缺回滚", role: "release-check", targets: [] },
      { draft_id: "t2", kind: "role", status: "approved", title: "旧的", reason: "", targets: [] },
    ]),
  ];
  assert.deepEqual(filterReview(items, "project").map((item) => item.kind), ["promotion"]);
  assert.deepEqual(filterReview(items, "project", { kind: "project", id: "site" }).length, 1);
  assert.deepEqual(filterReview(items, "project", { kind: "project", id: "other" }), []);
  assert.deepEqual(filterReview(items, "work").map((item) => item.kind), ["question", "confirm"]);
  assert.deepEqual(filterReview(items, "work", { kind: "task", id: "7" }).map((item) => item.kind), ["question"]);
  const plans = filterReview(items, "agent", { kind: "agent", id: "connection-cc" });
  assert.equal(plans.length, 1);
  assert.equal(plans[0].text, "想把「讨论首屏文案」归入「site」：1 页。");
  assert.deepEqual(filterReview(items, "team", { kind: "member", id: "release-check" }).map((item) => item.key), ["draft:t1"]);
  assert.deepEqual(filterReview(items, "team").length, 1);
});

const history = [
  { id: "h1", source: "files", at: "2026-11-22T09:40:00Z", actor: "u1", op: "write", path: "projects/site/overview.md", size: 1, before: null, after: "a" },
  { id: "h2", source: "files", at: "2026-11-21T10:00:00Z", actor: "u1", op: "move", path: "projects/site/decisions/old.md", size: null, before: null, after: null },
  { id: "h3", source: "files", at: "2026-11-22T09:00:00Z", actor: "u1", op: "write", path: "projects/finance/plan.md", size: 1, before: null, after: "b" },
  { id: "h4", source: "files", at: "2026-11-22T09:10:00Z", actor: "u1", op: "write", path: "work/7/context/notes.md", size: 1, before: null, after: "c" },
  { id: "team:3", source: "team", at: "2026-11-20T10:00:00Z", actor: "u1", op: "commit", path: "team", size: null, before: null, after: "d", reason: "增加回滚检查" },
  { id: "team:4", source: "team", at: "2026-11-20T11:00:00Z", actor: "u1", op: "commit", path: "team", size: null, before: null, after: "e", reason: "加一项审查", profile: "dev", draft_id: "trd_1" },
];

test("history rows map to resources and objects with plain summaries", () => {
  const rows = activityFromHistory(history);
  assert.deepEqual(rows.map((row) => [row.module, row.objects[0]?.id ?? "", row.summary]), [
    ["project", "site", "更新了「overview」"],
    ["project", "site", "移动了「old」"],
    ["project", "finance", "更新了「plan」"],
    ["work", "7", "更新了「notes」"],
    ["team", "", "改动了团队：增加回滚检查"],
    ["team", "dev", "改动了成员「dev」：加一项审查"],
  ]);
  // A member's Activity holds the approved drafts that changed it.
  assert.deepEqual(filterActivity(rows, "team", { kind: "member", id: "dev" }).map((row) => row.key), ["team:4"]);
});

test("an unseen Agent change notice turns later rows of that object into receipts, on top, newest first", () => {
  const notices = changeNotices([
    message("project.change", ["project://site"], { at: "2026-11-22T09:30:00Z" }),
    message("work.change", ["work://task/7"], { at: "2026-11-22T09:00:00Z", disposition: "acknowledged" }),
    message("team.change", ["oc-app://team"], { at: "2026-11-19T00:00:00Z" }),
  ]);
  assert.deepEqual(notices.map((notice) => notice.module), ["project", "team"]);
  const rows = markReceipts(activityFromHistory(history), notices);
  const site = filterActivity(rows, "project", { kind: "project", id: "site" });
  assert.deepEqual(site.map((row) => [row.key, row.receipt]), [["h1", true], ["h2", false]]);
  assert.deepEqual(filterActivity(rows, "project").map((row) => row.key), ["h1", "h3", "h2"]);
  assert.deepEqual([...freshPaths(site)], ["projects/site/overview.md"]);
  assert.equal(filterActivity(rows, "work", { kind: "task", id: "7" })[0].receipt, false);
  assert.equal(filterActivity(rows, "team")[0].receipt, true);
});

test("Agent change notices from S3 become Agent rows", () => {
  const rows = activityFromAgentChanges([message("agent.change", ["agent://cc"], { summary: "Agent 归档了一段会话" }), message("project.change", ["project://x"])]);
  assert.equal(rows.length, 1);
  assert.deepEqual(filterActivity(rows, "agent", { kind: "agent", id: "cc" }).map((row) => row.summary), ["Agent 归档了一段会话"]);
});

test("history path per page, actor label and relative time", () => {
  assert.equal(activityPath("project"), "projects");
  assert.equal(activityPath("project", { kind: "project", id: "site" }), "projects/site");
  assert.equal(activityPath("work", { kind: "task", id: "7" }), "work/7");
  assert.equal(activityPath("team", { kind: "member", id: "x" }), "team");
  assert.equal(activityPath("agent"), null);
  assert.equal(actorLabel("principal://u1", "u1"), "你");
  assert.equal(actorLabel("u2", "u1"), "u2");
  const now = new Date(2026, 10, 22, 10, 0, 30);
  assert.equal(whenLabel(new Date(2026, 10, 22, 10, 0, 0).toISOString(), now), "刚刚");
  assert.equal(whenLabel(new Date(2026, 10, 22, 9, 40).toISOString(), now), "今天 09:40");
  assert.equal(whenLabel(new Date(2026, 10, 21, 9, 40).toISOString(), now), "昨天");
  assert.equal(whenLabel(new Date(2026, 10, 19, 9, 40).toISOString(), now), "3 天前");
  assert.equal(whenLabel(new Date(2026, 9, 2, 9, 40).toISOString(), now), "2026-10-02");
});
