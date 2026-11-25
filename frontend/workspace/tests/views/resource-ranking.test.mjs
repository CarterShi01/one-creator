import assert from "node:assert/strict";
import test from "node:test";

import {
  agentOnline, heatOf, lastActivityBy, mergeFrozen, rankAgents, rankMembers, rankOrder, rankProjects, updatedPhrase, waitingBy,
} from "../../src/query/views/resource-ranking.ts";

const now = new Date("2026-11-25T15:00:00+08:00");
const hoursAgo = (hours) => new Date(now.getTime() - hours * 3_600_000).toISOString();

test("what needs the person comes first, then recent activity, ties by id", () => {
  assert.deepEqual(rankOrder([
    { id: "b", need: 0, last: hoursAgo(1) },
    { id: "a", need: 0, last: hoursAgo(1) },
    { id: "old", need: 0, last: hoursAgo(400) },
    { id: "never", need: 0, last: null },
    { id: "waiting", need: 2, last: hoursAgo(300) },
  ]), ["waiting", "a", "b", "old", "never"]);
  // A tier orders inside a layer, never across layers.
  assert.deepEqual(rankOrder([
    { id: "paused", need: 0, tier: 1, last: hoursAgo(1) },
    { id: "active", need: 0, tier: 0, last: hoursAgo(50) },
    { id: "pausedWaiting", need: 1, tier: 1, last: null },
  ]), ["pausedWaiting", "active", "paused"]);
  // The same data always gives the same order.
  const rows = Array.from({ length: 30 }, (_, index) => ({ id: `p${index % 7}-${index}`, need: index % 3 === 0 ? 1 : 0, last: index % 4 ? hoursAgo(index) : null }));
  assert.deepEqual(rankOrder(rows), rankOrder([...rows].reverse()));
});

test("heat and the one-line reason", () => {
  assert.equal(heatOf({ need: 1, last: null }, now), "hot");
  assert.equal(heatOf({ need: 0, last: hoursAgo(30) }, now), "warm");
  assert.equal(heatOf({ need: 0, last: hoursAgo(100) }, now), "cold");
  assert.equal(heatOf({ need: 0, last: null }, now), "cold");
  assert.equal(updatedPhrase(hoursAgo(1), now), "今天有更新");
  assert.equal(updatedPhrase(hoursAgo(24), now), "昨天有更新");
  assert.equal(updatedPhrase(hoursAgo(72), now), "3 天前有更新");
  assert.equal(updatedPhrase(null, now), "");

  const projects = rankProjects([
    { slug: "quiet", status: "active", waiting: 0, last: null },
    { slug: "release", status: "active", waiting: 2, last: hoursAgo(26) },
    { slug: "site", status: "paused", waiting: 0, last: hoursAgo(1) },
    { slug: "docs", status: "active", waiting: 0, last: hoursAgo(2) },
  ], now);
  // Paused sinks below every active project, however recent its last change (spec 5.1).
  assert.deepEqual(projects.order, ["release", "docs", "quiet", "site"]);
  assert.deepEqual(projects.ranks.get("release"), { id: "release", heat: "hot", reason: "2 项待决定 · 昨天有更新", mark: "待决定" });
  assert.equal(projects.ranks.get("site").reason, "今天有更新 · 已暂停");
  assert.equal(projects.ranks.get("quiet").reason, "还没有动静");

  const members = rankMembers([
    { name: "writer", candidate: false, drafts: 0, last: hoursAgo(200) },
    { name: "release-manager", candidate: true, drafts: 0, last: null },
    { name: "reviewer", candidate: false, drafts: 1, last: hoursAgo(3) },
  ], now);
  assert.deepEqual(members.order, ["reviewer", "release-manager", "writer"]);
  assert.equal(members.ranks.get("release-manager").mark, undefined);
  assert.equal(members.ranks.get("reviewer").mark, "待审");
  assert.equal(members.ranks.get("reviewer").reason, "1 份草案待审 · 今天有更新");

  const agents = rankAgents([
    { key: "offline", pendingSessions: 0, lastSeen: hoursAgo(50), idleSeconds: 180_000 },
    { key: "online", pendingSessions: 0, lastSeen: hoursAgo(0.05), idleSeconds: 180 },
    { key: "filing", pendingSessions: 2, lastSeen: hoursAgo(5), idleSeconds: 18_000 },
    { key: "new", pendingSessions: 0, lastSeen: null, idleSeconds: null },
  ], now);
  assert.deepEqual(agents.order, ["filing", "online", "offline", "new"]);
  assert.equal(agents.ranks.get("online").reason.startsWith("在线 · "), true);
  assert.equal(agents.ranks.get("filing").reason.startsWith("2 段待归档"), true);
  assert.equal(agents.ranks.get("new").reason, "还没有调用过 OC");
  assert.equal(agentOnline({ idleSeconds: 599 }), true);
  assert.equal(agentOnline({ idleSeconds: null }), false);
});

test("a frozen order keeps cards in place and reports a fresher ranking", () => {
  assert.deepEqual(mergeFrozen(null, ["a", "b"]), { order: ["a", "b"], changed: false });
  assert.deepEqual(mergeFrozen(["a", "b", "c"], ["a", "b", "c"]), { order: ["a", "b", "c"], changed: false });
  // c rose to the top: it stays where it was, and the page says the ranking changed.
  assert.deepEqual(mergeFrozen(["a", "b", "c"], ["c", "a", "b"]), { order: ["a", "b", "c"], changed: true });
  // A removed card disappears; a new one joins at the end.
  assert.deepEqual(mergeFrozen(["a", "b", "c"], ["d", "a", "c"]), { order: ["a", "c", "d"], changed: true });
});

test("waiting items and activity are counted per object", () => {
  const items = [
    { objects: [{ kind: "project", id: "release" }] }, { objects: [{ kind: "project", id: "release" }, { kind: "task", id: "4" }] },
    { objects: [{ kind: "member", id: "reviewer" }] },
  ];
  assert.deepEqual([...waitingBy(items, "project")], [["release", 2]]);
  const entries = [
    { at: hoursAgo(5), objects: [{ kind: "project", id: "release" }] },
    { at: hoursAgo(1), objects: [{ kind: "project", id: "release" }] },
    { at: "not a time", objects: [{ kind: "project", id: "docs" }] },
  ];
  assert.equal(lastActivityBy(entries, "project").get("release"), hoursAgo(1));
});

test("with the usage ledger: used projects rise inside their layer and the card says how", async () => {
  const { usagePhrase } = await import("../../src/query/views/resource-ranking.ts");
  const usage = (score, week, lastRead = null, lastWrite = null) => ({
    score, last_read_at: lastRead, last_write_at: lastWrite, counts: { "7d": { read: week, write: 0 } },
  });
  const ranked = rankProjects([
    { slug: "quiet", status: "active", waiting: 0, last: hoursAgo(1) },
    { slug: "used", status: "active", waiting: 0, last: null, usage: usage(4.2, 5, hoursAgo(0.5)) },
    { slug: "waiting", status: "active", waiting: 1, last: null, usage: usage(0.1, 1) },
    { slug: "pausedButUsed", status: "paused", waiting: 0, last: null, usage: usage(9, 9) },
  ], now);
  // What needs the person still comes first; then use beats recency; paused still sinks.
  assert.deepEqual(ranked.order, ["waiting", "used", "quiet", "pausedButUsed"]);
  assert.equal(ranked.ranks.get("used").reason, "今天打开过 · 本周 5 次");
  assert.equal(ranked.ranks.get("used").heat, "warm");
  // A write in the ledger counts as the project's latest update.
  const written = rankProjects([{ slug: "a", status: "active", waiting: 0, last: null, usage: usage(1, 1, null, hoursAgo(2)) }], now);
  assert.equal(written.ranks.get("a").reason, "今天有更新");
  assert.equal(usagePhrase(undefined, now), "");
  assert.equal(usagePhrase(usage(0, 1, hoursAgo(30)), now), "");
  const members = rankMembers([
    { name: "a", candidate: false, drafts: 0, last: null },
    { name: "b", candidate: false, drafts: 0, last: null, usage: usage(2, 3, hoursAgo(1)) },
  ], now);
  assert.deepEqual(members.order, ["b", "a"]);
  assert.equal(members.ranks.get("b").reason, "今天打开过 · 本周 3 次");
});
