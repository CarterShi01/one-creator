"use strict";

const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const test = require("node:test");
const { createUpdater, updateFeed, validateUpdate, prepareUpdateRuntime, restoreUpdateRuntime, APPROVED_ORIGIN } = require("../lib/updater.cjs");

function info(version = "0.4.2", platform = "win32", arch = "x64") {
  const name = `OC-${version}-${platform === "win32" ? "win" : "mac"}-${arch}.${platform === "win32" ? "exe" : "zip"}`;
  return { version, files: [{ url: `/downloads/oc/${version}/${name}`, size: 1024, sha512: Buffer.alloc(64).toString("base64") }] };
}
function fixture() {
  const receipts = [], logs = [], scheduled = [];
  class Updater extends EventEmitter {
    requestHeaders = { authorization: "PRIVATE-INSTANCE-TOKEN" };
    setFeedURL(value) { this.feed = value; }
    async checkForUpdates() { this.emit("update-available", info()); }
    async downloadUpdate() {
      this.emit("download-progress", { percent: 45.4 });
      this.emit("update-downloaded", info());
      return ["PRIVATE-INSTALLER-PATH"];
    }
    quitAndInstall(...args) { receipts.push(args); }
  }
  const updater = new Updater();
  let stopped = 0;
  const service = createUpdater({ updater, packaged: true, platform: "win32", arch: "x64",
    beforeInstall: async () => { stopped += 1; }, changed() {}, log: (...args) => logs.push(args),
    later: (callback, delay) => { const task = { callback, delay }; scheduled.push(task); return task; },
    cancel: (task) => { task.cancelled = true; },
  });
  return { updater, service, receipts, logs, scheduled, stopped: () => stopped };
}

test("updater pins the official HTTPS source and validates each exact versioned artifact and SHA512", () => {
  assert.equal(updateFeed(APPROVED_ORIGIN, "win32", "x64"), `${APPROVED_ORIGIN}/downloads/updates/win32-x64/`);
  assert.equal(validateUpdate(info(), APPROVED_ORIGIN, "win32", "x64"), "0.4.2");
  assert.equal(validateUpdate(info("0.4.2", "darwin", "arm64"), APPROVED_ORIGIN, "darwin", "arm64"), "0.4.2");
  for (const origin of ["http://oc.enjoyapier.cloud", "https://private.example", `${APPROVED_ORIGIN}/`, "https://user:token@oc.enjoyapier.cloud"]) {
    assert.throws(() => updateFeed(origin, "win32", "x64"));
  }
  for (const url of ["https://other.example/installer.exe", "/v1/me", "/downloads/oc/0.4.2/other.exe",
    "/downloads/oc/0.4.2/OC-0.4.2-win-x64.exe?token=PRIVATE", "file:///C:/private.exe"]) {
    const invalid = info(); invalid.files[0].url = url;
    assert.throws(() => validateUpdate(invalid, APPROVED_ORIGIN, "win32", "x64"));
  }
  const invalid = info(); invalid.files[0].sha512 = "invalid";
  assert.throws(() => validateUpdate(invalid, APPROVED_ORIGIN, "win32", "x64"));
});

test("updates require explicit check download and verified receipt before controlled restart", async () => {
  const value = fixture();
  assert.deepEqual(value.updater.requestHeaders, {});
  assert.equal(value.updater.autoDownload, false);
  assert.equal(value.updater.autoInstallOnAppQuit, false);
  assert.equal(value.updater.allowDowngrade, false);
  assert.equal(value.updater.disableWebInstaller, true);
  assert.equal(value.updater.disableDifferentialDownload, true);
  await value.service.check();
  assert.equal(value.service.state.phase, "available");
  assert.equal(value.receipts.length, 0);
  await value.service.download();
  assert.equal(value.service.state.phase, "downloaded");
  assert.equal(value.service.state.percent, 100);
  await value.service.install();
  assert.equal(value.stopped(), 1);
  assert.deepEqual(value.receipts, [[false, true]]);
  assert.doesNotMatch(JSON.stringify({ state: value.service.state, logs: value.logs }), /PRIVATE/);
  value.service.close();
});

test("missing checksums forged download receipts and transport failures fail visibly instead of latest-version success", async () => {
  const value = fixture();
  value.updater.checkForUpdates = async () => { value.updater.emit("update-available", { version: "0.4.2", files: [] }); };
  await assert.rejects(value.service.check(), /更新没有完成/);
  assert.equal(value.service.state.phase, "error");
  await assert.rejects(value.service.download());
  assert.equal(value.receipts.length, 0);
  value.updater.checkForUpdates = async () => { throw new Error("PRIVATE network failure"); };
  await assert.rejects(value.service.check());
  assert.doesNotMatch(JSON.stringify({ state: value.service.state, logs: value.logs }), /PRIVATE/);
  value.service.close();
});

test("installation failure does not execute the installer and shutdown removes owned listeners and timers", async () => {
  const value = fixture();
  await assert.rejects(value.service.install());
  assert.equal(value.stopped(), 0);
  assert.equal(value.receipts.length, 0);
  value.service.schedule();
  assert.equal(value.scheduled[0].delay, 30_000);
  value.service.close();
  assert.equal(value.scheduled[0].cancelled, true);
  assert.equal(value.updater.listenerCount("update-available"), 0);
  await assert.rejects(value.service.check());
});

test("development and unsupported installs cannot download or claim an update succeeded", async () => {
  const updater = createUpdater({ updater: null, packaged: false, beforeInstall() {}, changed() {}, log() {} });
  assert.equal(updater.state.supported, false);
  assert.equal(updater.state.phase, "unsupported");
  await assert.rejects(updater.check(), /已安装客户端/);
  updater.close();
});

test("update restart stops only the owned local runtime and recovers its previous intent without clearing identity", async () => {
  let state = { mode: "create", phase: "ready" }, origin = "http://127.0.0.1:8932";
  const calls = [], persisted = [];
  const settings = { state: { resumeOrigin: null }, setUpdateResume(value) { this.state.resumeOrigin = value; persisted.push(value); } };
  const lifecycle = { getState: () => state, getOrigin: () => origin, settings,
    invoke: async (action) => {
      calls.push(action);
      if (action === "stop") state = { ...state, phase: "stopped" };
      if (action === "start") state = { ...state, phase: "ready" };
    },
  };
  await prepareUpdateRuntime(lifecycle);
  assert.deepEqual(calls, ["status", "stop"]);
  assert.equal(settings.state.resumeOrigin, origin);
  assert.equal(await restoreUpdateRuntime(lifecycle), true);
  assert.deepEqual(calls, ["status", "stop", "status", "start"]);
  assert.deepEqual(persisted, [origin, null]);
  state = { mode: "join", phase: "ready" };
  calls.length = 0;
  await prepareUpdateRuntime(lifecycle);
  assert.deepEqual(calls, ["status"]);
  settings.state.resumeOrigin = "http://127.0.0.1:8932";
  origin = "https://other.example";
  await assert.rejects(restoreUpdateRuntime(lifecycle), /connection changed/);
  assert.equal(calls.includes("start"), false);
});
