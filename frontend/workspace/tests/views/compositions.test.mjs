import assert from "node:assert/strict";
import test from "node:test";

import { spaceIndexPage, spaceResourcePage } from "../../src/query/views/space.ts";
import { actionCatalog, allowedAccess, retryRecord } from "../../src/query/views/routes.ts";
import { taskBoardColumnPage } from "../../src/query/views/work.ts";

function fakeReader(routes, posts = []) {
  return {
    async get(path) {
      for (const [prefix, value] of Object.entries(routes)) {
        if (path.startsWith(prefix)) {
          if (value instanceof Error) throw value;
          return typeof value === "function" ? value(path) : value;
        }
      }
      return null;
    },
    async post(path, body) { posts.push([path, body]); return routes[`POST ${path}`] ?? { ok: true }; },
    async account(path, method, body) { posts.push([`${method} ${path}`, body]); return routes[`${method} ${path}`] ?? {}; },
  };
}

const founder = { id: "owner", kind: "founder", permissions: ["schedule.manage"] };
const projects = {
  projects: [
    { slug: "beta", title: "Beta", tags: ["x"], types: [] },
    { slug: "alpha", title: "Alpha", tags: ["y"], types: [] },
    { slug: "gamma", title: "Gamma", tags: ["x"], types: [] },
  ],
};

test("space index filters by tag, orders by slug and pages by slug cursor", async () => {
  const reader = fakeReader({ "/v1/projects": projects });
  const first = await spaceIndexPage(reader, founder, { kind: "projects", tag: "x", limit: 1 });
  assert.deepEqual(first.projects.map((row) => row.slug), ["beta"]);
  assert.equal(first.total, 2);
  assert.equal(first.next_cursor, "beta");
  const second = await spaceIndexPage(reader, founder, { kind: "projects", tag: "x", cursor: "beta", limit: 1 });
  assert.deepEqual(second.projects.map((row) => row.slug), ["gamma"]);
  assert.equal(second.next_cursor, null);
  await assert.rejects(spaceIndexPage(reader, founder, { kind: "roles" }), (error) => error.status === 400);
});

test("project resource page counts board totals", async () => {
  const reader = fakeReader({
    "/v1/projects": projects,
    "/v1/team/roster": { roles: [] },
    "/v1/work/board": (path) => ({ total: path.includes("status=running") ? 2 : path.includes("status=todo") ? 3 : 1 }),
  });
  const page = await spaceResourcePage(reader, founder, "project", "alpha");
  const alpha = page.projects.flatMap((group) => group.projects).find((row) => row.slug === "alpha");
  assert.equal(alpha.running, 2);
  assert.equal(alpha.blocked, 1);
  assert.equal(alpha.ready, 4);
});

test("task board keeps Panel query bounds and maps to the root-level work board", async () => {
  const seen = [];
  const reader = fakeReader({ "/v1/work/board": (path) => { seen.push(path); return { status: "running", tasks: [], total: 0 }; } });
  await taskBoardColumnPage(reader, { status: "running", project: "alpha", q: "x" });
  assert.match(seen[0], /^\/v1\/work\/board\?status=running&limit=20&level=root&project=alpha&query=x$/);
  await assert.rejects(taskBoardColumnPage(reader, { status: "weird" }), (error) => error.status === 400);
});

test("audit retry re-posts the same record to /v1/receipts with the caller credential", async () => {
  const posts = [];
  const record = { receipt_id: "r1", type: "change", timestamp: "t", actor: "cockpit", target_refs: [], outcome: "applied", evidence_refs: [] };
  const reader = fakeReader({ "POST /v1/receipts": { ok: true, ref: "records://r1" } }, posts);
  const status = await retryRecord(reader, record);
  assert.deepEqual(posts, [["/v1/receipts", record]]);
  assert.equal(status.state, "recorded");
  const failed = await retryRecord(fakeReader({ "POST /v1/receipts": { ok: false } }), record);
  assert.equal(failed.state, "pending");
  assert.deepEqual(failed.record, record);
  assert.equal("retry_token" in failed, false);
});

test("the allowed list shows one line per OAuth Agent, device sessions and older keys only", () => {
  const now = Date.parse("2026-11-22T10:00:00Z");
  const row = (kind, label, extra = {}) => ({ kind, label, engine: "mcp", issued_at: "2026-11-20T00:00:00Z",
    expires_at: null, last_seen: null, revoked: false, ...extra });
  const lines = allowedAccess([
    row("oauth_mcp", "oauth-1", { oauth_client_id: "c1", last_seen: "2026-11-21T00:00:00Z", expires_at: "2026-11-22T11:00:00Z" }),
    row("oauth_mcp", "oauth-2", { oauth_client_id: "c1", last_seen: "2026-11-22T09:00:00Z", expires_at: "2026-11-22T11:00:00Z" }),
    row("oauth_mcp", "oauth-old", { oauth_client_id: "c2", expires_at: "2026-11-21T00:00:00Z" }),
    row("app_session", "laptop", { engine: "client" }),
    row("hand", "old-key"),
    row("hand", "build-01-autopilot"),
    row("hand", "gone", { revoked: true }),
    row("bootstrap", "join-once"), row("client", "laptop-client"),
  ], new Map([["c1", "笔记本上的 Claude"]]), now);
  assert.deepEqual(lines.map((line) => [line.kind, line.name, line.ref, line.lastUsed]), [
    ["agent", "笔记本上的 Claude", "c1", "2026-11-22T09:00:00Z"],
    ["device", "laptop", "laptop", null],
    ["key", "old-key", "old-key", null],
  ]);
});

test("action catalog is the built-in closed set ranked for the audience", () => {
  const catalog = actionCatalog(founder, "not-a-view");
  assert.ok(Array.isArray(catalog.flows));
  assert.ok(catalog.flows.length > 0);
});
