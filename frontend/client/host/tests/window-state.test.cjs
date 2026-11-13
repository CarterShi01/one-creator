"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { createWindowState, visibleBounds, workspaceRoute } = require("../lib/window-state.cjs");

const areas = [{ x: 0, y: 0, width: 1920, height: 1080 }];
const identity = { server: "https://oc.invalid", account: "alice", revision: "account:1:0" };
const record = { id: "window-one", route: "/cockpit?v=work&task=1",
  bounds: { x: 100, y: 100, width: 1200, height: 800 }, maximized: false };

test("resource windows retain their route and bounds only within the same identity", async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "oc-window-state-"));
  try {
    const file = path.join(directory, "windows.json");
    const state = await createWindowState({ file, log() {} });
    state.save([record], identity);
    const reopened = await createWindowState({ file, log() {} });
    assert.deepEqual(reopened.restore(identity, areas)[0], record);
    assert.equal(reopened.restore({ ...identity, account: "bob" }, areas)[0].route, null);
    assert.equal(reopened.restore({ ...identity, server: "https://other.invalid" }, areas)[0].route, null);
    assert.equal(reopened.restore({ ...identity, revision: "account:1:2" }, areas)[0].route, null);
    assert.equal(reopened.restore(null, areas)[0].route, null);
    reopened.clearRoutes();
    assert.doesNotMatch(fs.readFileSync(file, "utf8"), /task=1|alice/);
  } finally { fs.rmSync(directory, { recursive: true, force: true }); }
});

test("removed screens, offscreen positions and small work areas are clamped visibly", () => {
  const moved = visibleBounds({ x: -3000, y: -2000, width: 2500, height: 2000 }, areas);
  assert.deepEqual(moved, { x: 0, y: 0, width: 1920, height: 1080 });
  assert.deepEqual(visibleBounds(null, [{ x: 20, y: 40, width: 800, height: 600 }]),
    { x: 20, y: 40, width: 800, height: 600 });
});

test("main-owned window navigation rejects outside, credential-bearing and non-workspace routes", () => {
  assert.equal(workspaceRoute("oc-app://workspace/cockpit?v=projects&project=demo"), "/cockpit?v=projects&project=demo");
  assert.equal(workspaceRoute("/connect?endpoint=https%3A%2F%2Foc.invalid", { connection: true }),
    "/connect?endpoint=https%3A%2F%2Foc.invalid");
  for (const route of ["https://evil.invalid/cockpit", "javascript:alert(1)", "/v1/me", "/connect",
    "oc-app://name:password@workspace/cockpit", "/cockpit?token=private", "/cockpit?password=private", "/cockpit\u0000"]) {
    assert.throws(() => workspaceRoute(route), route);
  }
});

test("corrupt restoration records are diagnosed and do not prevent opening a new window", async () => {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "oc-window-corrupt-"));
  try {
    const file = path.join(directory, "windows.json"), diagnostics = [];
    fs.writeFileSync(file, "{broken");
    const state = await createWindowState({ file, log: (...args) => diagnostics.push(args), warn() {} });
    assert.equal(diagnostics[0][1].event, "window-state-error");
    assert.deepEqual(state.restore(identity, areas), []);
    state.save([record], null);
    assert.doesNotMatch(fs.readFileSync(file, "utf8"), /task=1/);
  } finally { fs.rmSync(directory, { recursive: true, force: true }); }
});
