import assert from "node:assert/strict";
import test from "node:test";

import { spaceIndexPage, spaceResourcePage } from "../../src/query/views/space.ts";
import { actionCatalog, cronAction, handInstallCommand, issueHand, retryRecord, scheduleTool } from "../../src/query/views/routes.ts";
import { readProjectIntentNode, taskBoardColumnPage } from "../../src/query/views/work.ts";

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

test("project resource page tolerates a missing intent graph and counts board totals", async () => {
  const reader = fakeReader({
    "/v1/projects": projects,
    "/v1/team/roster": { roles: [] },
    "/v1/project-intent/graph": null,
    "/v1/work/board": (path) => ({ total: path.includes("status=running") ? 2 : path.includes("status=todo") ? 3 : 1 }),
  });
  const page = await spaceResourcePage(reader, founder, "project", "alpha");
  const alpha = page.projects.flatMap((group) => group.projects).find((row) => row.slug === "alpha");
  assert.equal(alpha.running, 2);
  assert.equal(alpha.blocked, 1);
  assert.equal(alpha.ready, 4);
  assert.equal(alpha.project_intent, null);
});

test("task board keeps Panel query bounds and maps to the root-level work board", async () => {
  const seen = [];
  const reader = fakeReader({ "/v1/work/board": (path) => { seen.push(path); return { status: "running", tasks: [], total: 0 }; } });
  await taskBoardColumnPage(reader, { status: "running", project: "alpha", q: "x" });
  assert.match(seen[0], /^\/v1\/work\/board\?status=running&limit=20&level=root&project=alpha&query=x$/);
  await assert.rejects(taskBoardColumnPage(reader, { status: "weird" }), (error) => error.status === 400);
});

test("project intent reads are bounded and never become existence oracles", async () => {
  const reader = fakeReader({ "/v1/project-intent/read": { body: "héllo" } });
  const node = await readProjectIntentNode(reader, "project-intent://alpha/I-0123456789AB", 2);
  assert.equal(node.content, "h");
  assert.equal(node.truncated, true);
  await assert.rejects(readProjectIntentNode(reader, "project-intent://../x"), (error) => error.status === 404);
  const failing = fakeReader({ "/v1/project-intent/read": Object.assign(new Error("forbidden"), { status: 403 }) });
  await assert.rejects(readProjectIntentNode(failing, "project-intent://alpha/I-0123456789AB"), (error) => error.status === 404);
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

test("schedule actions keep the local schedule.manage check and audit applied changes", async () => {
  const partner = { id: "p", kind: "partner", permissions: [] };
  assert.deepEqual(await scheduleTool(fakeReader({}), partner, "list", {}),
    { ok: false, error: { code: "permission-required", message: "schedule.manage" } });
  await assert.rejects(cronAction(fakeReader({}), partner, { action: "cron.run", job_id: "abc123" }), (error) => error.status === 403);
  const posts = [];
  const reader = fakeReader({ "POST /v1/schedule/run": { ok: true, status: "running" }, "POST /v1/receipts": { ok: true } }, posts);
  const result = await cronAction(reader, founder, { action: "cron.run", job_id: "abc123" });
  assert.equal(result.status, "running");
  assert.deepEqual(posts.map(([path]) => path), ["/v1/schedule/run", "/v1/receipts"]);
});

test("hand install commands are built from the OC origin the user is on", async () => {
  assert.equal(handInstallCommand("https://oc.example/", "t0k"), "curl -fsSL https://oc.example/oc | OC_TOKEN=t0k sh");
  const reader = fakeReader({ "POST /v1/account/hands": { ok: true, token: "t0k", label: "lap", engine: "cc" } });
  const issued = await issueHand(reader, "https://oc.example", "lap", "");
  assert.equal(issued.install_command, "curl -fsSL https://oc.example/oc | OC_TOKEN=t0k sh");
  assert.equal(issued.token_shown_once, true);
});

test("action catalog is the built-in closed set ranked for the audience", () => {
  const catalog = actionCatalog(founder, "not-a-view");
  assert.ok(Array.isArray(catalog.flows));
  assert.ok(catalog.flows.length > 0);
});
