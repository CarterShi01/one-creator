"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { createAppUpdates, fromStable, installConfirmation } = require("../lib/app-updates.cjs");

function transactionalStub(initial = {}) {
  let state = { phase: "idle", currentVersion: "0.5.2", availableVersion: null, channel: "dev-preview", releaseNotes: [], progress: 0,
    rollbackReady: false, rollbackIssue: null, lastUpdate: null, error: null, ...initial };
  const calls = [];
  return {
    calls,
    status: () => state,
    check: async () => { calls.push("check"); state = { ...state, phase: "available", availableVersion: "0.5.3" }; return state; },
    download: async () => { calls.push("download"); state = { ...state, phase: "downloaded", progress: 1, rollbackReady: true }; return state; },
  };
}

function stableStub(supported, initial = {}) {
  let state = { supported, phase: supported ? "idle" : "unsupported", version: null, percent: null, error: null, ...initial };
  const calls = [];
  return {
    calls,
    get state() { return { ...state }; },
    check: async () => { calls.push("check"); state = { ...state, phase: "available", version: "0.5.3" }; },
    download: async () => { calls.push("download"); state = { ...state, phase: "downloaded", percent: 100 }; },
  };
}

test("a preview build updates through the transactional updater only", async () => {
  const transactional = transactionalStub();
  const stable = stableStub(false);
  const updates = createAppUpdates({ stable: () => stable, transactional, currentVersion: "0.5.2" });
  assert.equal(updates.channel(), "transactional");
  assert.equal((await updates.check()).phase, "available");
  assert.equal((await updates.download()).phase, "downloaded");
  assert.deepEqual(transactional.calls, ["check", "download"]);
  assert.deepEqual(stable.calls, []);
});

test("a stable build updates through electron-updater only, in the page's state shape", async () => {
  const transactional = transactionalStub();
  const stable = stableStub(true);
  const updates = createAppUpdates({ stable: () => stable, transactional, currentVersion: "0.5.2" });
  assert.equal(updates.channel(), "stable");
  const found = await updates.check();
  assert.equal(found.phase, "available");
  assert.equal(found.availableVersion, "0.5.3");
  assert.equal(found.currentVersion, "0.5.2");
  assert.equal(found.rollbackReady, false);
  const ready = await updates.download();
  assert.equal(ready.phase, "downloaded");
  assert.equal(ready.progress, 1);
  assert.equal(ready.rollbackReady, true);
  assert.deepEqual(transactional.calls, []);
});

test("before the stable updater exists, the transactional one answers", () => {
  const updates = createAppUpdates({ stable: () => undefined, transactional: transactionalStub(), currentVersion: "0.5.2" });
  assert.equal(updates.channel(), "transactional");
  assert.equal(updates.status().phase, "idle");
});

test("a failed recovery after the last update is shown until a newer error replaces it", () => {
  const updates = createAppUpdates({ stable: () => null, transactional: transactionalStub(), currentVersion: "0.5.2",
    resumeError: () => "这台电脑上的 OC 没有自动恢复" });
  assert.equal(updates.status().error, "这台电脑上的 OC 没有自动恢复");
  const failing = createAppUpdates({ stable: () => null, transactional: transactionalStub({ phase: "error", error: "下载失败" }), currentVersion: "0.5.2",
    resumeError: () => "这台电脑上的 OC 没有自动恢复" });
  assert.equal(failing.status().error, "下载失败");
});

test("stable phases map onto the page's phases", () => {
  assert.equal(fromStable({ phase: "current", version: "0.5.2" }, "0.5.2").phase, "up-to-date");
  assert.equal(fromStable({ phase: "current", version: "0.5.2" }, "0.5.2").availableVersion, null);
  assert.equal(fromStable({ phase: "downloading", percent: 40 }, "0.5.2").progress, 0.4);
  assert.equal(fromStable({ phase: "nonsense" }, "0.5.2").phase, "idle");
});

test("the install confirmation names what is updated and what is not", () => {
  const remote = installConfirmation({ local: false, host: "oc.example.cloud" });
  assert.match(remote.message, /这台电脑上的 OC 应用/);
  assert.match(remote.detail, /oc\.example\.cloud 上的 OC不会被更新/);
  const local = installConfirmation({ local: true, host: null });
  assert.match(local.detail, /这台电脑上的 OC 会一起更新/);
  assert.match(local.detail, /Agent 和其他设备暂时用不了/);
});
