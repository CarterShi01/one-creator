"use strict";

// CI-EPHEMERAL-ONLY. These tests run native product installers and real packaged
// Electron. Never use them on a shared workstation, developer profile or runner
// with an existing OC installation. No runtime transport is mocked.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const desktop = path.resolve(__dirname, "..");

function guard(platform) {
  assert.equal(process.platform, platform, `Run this lifecycle script natively on ${platform}.`);
  assert.equal(process.env.CI, "true", "Refusing native lifecycle operations without CI=true.");
  assert.equal(process.env.OC_DESKTOP_LIFECYCLE_CI, "ephemeral-only",
    "Set OC_DESKTOP_LIFECYCLE_CI=ephemeral-only only in a disposable CI VM/profile.");
  assert(!fs.existsSync(path.join(os.homedir(), ".oc")),
    "Existing ~/.oc detected. This test must never touch a current OC user/profile.");
  for (const key of ["OC_DESKTOP_TEST", "OC_DESKTOP_TEST_RUNTIME", "OC_DESKTOP_TEST_STATE",
    "OC_DESKTOP_TEST_CLOSE", "ELECTRON_RUN_AS_NODE"]) {
    assert(!process.env[key], `Unset ${key}; lifecycle verification must use the real packaged app.`);
  }
}

function artifact(value, extension) {
  assert(value, `Supply both initial and upgrade ${extension} artifacts.`);
  const file = path.resolve(value);
  assert(file.toLowerCase().endsWith(extension), `Expected a ${extension} artifact.`);
  assert(fs.lstatSync(file).isFile(), `Artifact is not a regular file: ${file}`);
  return file;
}

function native(file, args, { env = process.env, expectFailure = false, timeout = 600000 } = {}) {
  const result = spawnSync(file, args, {
    env, encoding: "utf8", windowsHide: true, shell: false,
    timeout, maxBuffer: 8 * 1024 * 1024,
  });
  assert(!result.error, `${path.basename(file)} could not complete: ${result.error?.code || "launch failed"}`);
  assert.equal(result.signal, null, `${path.basename(file)} terminated before completion.`);
  if (expectFailure) assert.notEqual(result.status, 0, "Unsafe uninstall unexpectedly succeeded.");
  else assert.equal(result.status, 0, `${path.basename(file)} failed (exit ${result.status}).`);
  return result.stdout.trim();
}

function fixture() {
  const root = fs.realpathSync.native(fs.mkdtempSync(path.join(fs.realpathSync.native(os.tmpdir()), "oc-native-lifecycle-")));
  const stateRoot = path.join(root, "isolated-product");
  fs.mkdirSync(stateRoot, { mode: 0o700 });
  const marker = path.join(stateRoot, "user-data-marker");
  fs.writeFileSync(marker, "OC native lifecycle preservation marker\n", { mode: 0o600 });
  return { root, stateRoot, marker };
}

function checkMarker(work) {
  assert.equal(fs.readFileSync(work.marker, "utf8"), "OC native lifecycle preservation marker\n",
    "Reinstall/uninstall changed user data.");
}

const preservationFixture = '{"schema":"oc.lifecycle-preservation-fixture/1","mustSurviveReplacement":true}\n';
function putReplacementFixture(work) {
  const file = path.join(work.stateRoot, "state.json");
  assert(!fs.existsSync(file), "The unconfigured app unexpectedly wrote connection metadata.");
  // Deliberately not valid domain state: a replacement must not run destructive
  // uninstall cleanup. A true uninstall must reject it and retain the binary.
  fs.writeFileSync(file, preservationFixture, { mode: 0o600 });
}

function checkReplacementFixture(work) {
  assert.equal(fs.readFileSync(path.join(work.stateRoot, "state.json"), "utf8"), preservationFixture,
    "Replacement changed retained lifecycle/recovery metadata.");
  checkMarker(work);
}

function removeReplacementFixture(work) {
  checkReplacementFixture(work);
  fs.unlinkSync(path.join(work.stateRoot, "state.json"));
}

async function firstWindow(executable, work, { prepare = false } = {}) {
  const { _electron: electron } = require(path.join(desktop, "node_modules", "playwright"));
  const { expect } = require(path.join(desktop, "node_modules", "@playwright", "test"));
  const app = await electron.launch({
    executablePath: executable,
    args: [`--oc-state-root=${work.stateRoot}`],
    timeout: 60000,
    env: { ...process.env },
  });
  try {
    const identity = await app.evaluate(({ app }) => ({
      packaged: app.isPackaged, version: app.getVersion(), argv: process.argv,
    }));
    assert.equal(identity.packaged, true, "This is not the installed/DMG packaged app.");
    assert(identity.argv.includes(`--oc-state-root=${work.stateRoot}`),
      "The actual app must receive the explicit isolated local state root.");
    const page = await app.firstWindow({ timeout: 60000 });
    try {
      await expect(page.locator("#phase")).toHaveText("尚未开始", { timeout: 60000 });
    } catch (error) {
      const detail = await page.locator("#feedback").textContent();
      throw new Error(`Packaged ${identity.version} first-window failure: ${detail || error.message}`);
    }
    // Releases up to 0.4.18 began with a sign-in page; an upgrade fixture built
    // from one still shows it. Current builds start with the two choices.
    if (await page.locator("#official-sign-in").count()) {
      await app.evaluate(({ shell }) => { shell.openExternal = async () => {}; });
      await page.locator("#official-sign-in").click();
      await page.locator("#sign-in-continue").click();
    }
    await expect(page.locator("#create-submit")).toBeVisible();
    await expect(page.locator("#choose-join")).toBeVisible();
    // The connection screen reads the status itself as it opens; the host runs
    // one operation at a time, so wait for that read instead of racing it.
    await expect.poll(() => page.evaluate(async () => {
      try { return (await window.oc.server.invoke("status")).phase; }
      catch { return "busy"; }
    }), { timeout: 60000, message: "The first window did not use the bundled runtime." }).toBe("unconfigured");
    await page.locator("#choose-join").click();
    await expect(page.locator("#endpoint")).toBeVisible();
    const refused = await page.evaluate(async () => {
      try {
        await window.oc.server.invoke("status", { stateRoot: "not-a-renderer-authority" });
        return false;
      } catch (error) {
        return typeof error.message === "string" && error.message.length > 0;
      }
    });
    assert.equal(refused, true, "Renderer input unexpectedly accepted a stateRoot override.");
    if (prepare) {
      const prepared = await page.evaluate(() => window.oc.server.invoke("prepare-uninstall", { confirmed: true }));
      assert.equal(prepared.safeToUninstall, true);
      assert.equal(prepared.dataPreserved, true);
      assert.equal(prepared.authority, "absent");
    }
    checkMarker(work);
    assert(!fs.existsSync(path.join(os.homedir(), ".oc")),
      "The isolated packaged launch touched the real default OC state.");
    return identity.version;
  } finally {
    // Graceful product quit, not a forced process kill or name-based cleanup.
    // The test never joins or creates an OC; it remains unconfigured.
    await app.close();
  }
}

module.exports = {
  assert, fs, os, path, guard, artifact, native, fixture, checkMarker,
  putReplacementFixture, checkReplacementFixture, removeReplacementFixture, firstWindow,
};
