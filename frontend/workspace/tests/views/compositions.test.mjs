import assert from "node:assert/strict";
import test from "node:test";

import { projectTaskCounts, spaceIndexPage, spaceResourcePage } from "../../src/query/views/space.ts";
import { actionCatalog, allowedAccess } from "../../src/query/views/routes.ts";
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

test("space index filters by tag and orders by slug in one read", async () => {
  const reader = fakeReader({ "/v1/projects": projects });
  const all = await spaceIndexPage(reader, founder, { kind: "projects", tag: "x" });
  assert.deepEqual(all.projects.map((row) => row.slug), ["beta", "gamma"]);
  assert.equal(all.total, 2);
  await assert.rejects(spaceIndexPage(reader, founder, { kind: "roles" }), (error) => error.status === 400);
});

test("an unavailable Project authority is retryable, never a successful zero-Project page", async () => {
  const unavailable = Object.assign(new Error("upstream unavailable"), { status: 503 });
  const reader = fakeReader({ "/v1/projects": unavailable });
  await assert.rejects(spaceIndexPage(reader, founder, { kind: "projects" }), (error) =>
    error.status === 503 && error.retryable === true && /project_source_unavailable/.test(error.message));
});

test("project resource page counts board totals", async () => {
  const reader = fakeReader({
    "/v1/projects": projects,
    "/v1/team/roster": { roles: [] },
    "/v1/work/board": (path) => {
      assert.match(path, /&level=all$/);
      return { total: path.includes("status=running") ? 2 : path.includes("status=todo") ? 3 : 1 };
    },
  });
  const page = await spaceResourcePage(reader, founder, "project", "alpha");
  const alpha = page.projects.flatMap((group) => group.projects).find((row) => row.slug === "alpha");
  assert.equal(alpha.running, 2);
  assert.equal(alpha.blocked, 1);
  assert.equal(alpha.ready, 1);
  assert.equal(alpha.todo, 3);
});

test("a project's Task totals are their own read and start with its authorities, not after them", async () => {
  const order = [];
  let releaseProjects;
  const projectsGate = new Promise((resolve) => { releaseProjects = resolve; });
  const reader = fakeReader({
    "/v1/projects": async () => { order.push("projects"); await projectsGate; return projects; },
    "/v1/team/roster": { roles: [] },
    "/v1/work/board": (path) => { order.push("board"); return { total: path.includes("status=blocked") ? 4 : 0 }; },
  });
  const pending = spaceResourcePage(reader, founder, "project", "alpha");
  await new Promise((resolve) => setImmediate(resolve));
  // The four board reads went out while the Project authority was still unanswered.
  assert.equal(order.filter((name) => name === "board").length, 4);
  releaseProjects();
  const alpha = (await pending).projects.flatMap((group) => group.projects).find((row) => row.slug === "alpha");
  assert.equal(alpha.blocked, 4);

  const counts = await projectTaskCounts(fakeReader({ "/v1/work/board": { total: 2 } }), "alpha");
  assert.deepEqual(counts, { running: 2, blocked: 2, ready: 2, todo: 2 });
  // A board this OC does not serve counts as no Tasks, as before.
  const missing = Object.assign(new Error("gone"), { status: 404 });
  assert.deepEqual(await projectTaskCounts(fakeReader({ "/v1/work/board": missing }), "alpha"), { running: 0, blocked: 0, ready: 0, todo: 0 });
  await assert.rejects(projectTaskCounts(fakeReader({}), "../x"), (error) => error.status === 404);
});

test("task board keeps Panel query bounds and maps to the root-level work board", async () => {
  const seen = [];
  const reader = fakeReader({ "/v1/work/board": (path) => { seen.push(path); return { status: "running", tasks: [], total: 0 }; } });
  await taskBoardColumnPage(reader, { status: "running", project: "alpha", q: "x" });
  assert.match(seen[0], /^\/v1\/work\/board\?status=running&limit=20&level=root&project=alpha&query=x$/);
  await assert.rejects(taskBoardColumnPage(reader, { status: "weird" }), (error) => error.status === 400);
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
    row("hand", "build-01-hosting"),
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
