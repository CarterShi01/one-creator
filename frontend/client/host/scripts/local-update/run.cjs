"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { setTimeout: delay } = require("node:timers/promises");
const { createFixture, readFixture, names, ownedFile, builderConfig, childEnvironment, updateInfo, profileDigests, SCHEMA } = require("./fixture.cjs");

function native(file, args) {
  const result = spawnSync(file, args, { env: childEnvironment(), stdio: "inherit", timeout: 300_000, shell: false });
  if (result.error) throw result.error;
  assert.equal(result.status, 0, `Validation command failed: ${path.basename(file)}`);
}

function guard(argv, env = process.env, platform = process.platform) {
  assert.equal(platform, "win32", "Local installed-update validation is Windows-only.");
  assert.notEqual(env.CI, "true", "Do not repurpose the CI-only installer lifecycle entry.");
  assert.notEqual(env.OC_DESKTOP_RELEASE, "1", "Never build this fixture as a production release.");
  assert.equal(argv.length, 3, "Usage: --execute-isolated --electron-dist <existing distribution directory>");
  assert.equal(argv[0], "--execute-isolated", "Explicit isolated-install consent is required.");
  assert.equal(argv[1], "--electron-dist");
  const electronDist = fs.realpathSync.native(path.resolve(argv[2]));
  assert(fs.statSync(path.join(electronDist, "electron.exe")).isFile(), "Existing Windows Electron distribution required.");
  assert.match(fs.readFileSync(path.join(electronDist, "version"), "utf8").trim(), /^v?\d+\.\d+\.\d+(?:-[a-zA-Z0-9.-]+)?$/);
  return electronDist;
}

async function main() {
  if (process.argv[2] === "--build-child") {
    assert.equal(process.platform, "win32");
    assert.equal(process.argv.length, 4);
    const request = JSON.parse(fs.readFileSync(process.argv[3], "utf8"));
    const value = readFixture(request.root);
    assert.equal(ownedFile(value, process.argv[3]), path.join(value.root, "build-request.json"));
    const { build, Platform, Arch } = require("electron-builder");
    for (const version of [value.initialVersion, value.nextVersion]) {
      const config = path.join(value.root, `builder-${version}.json`);
      fs.writeFileSync(config, JSON.stringify(builderConfig(value, version, request.electronDist)), { flag: "wx" });
      await build({ targets: Platform.WINDOWS.createTarget("nsis", Arch[value.arch]), publish: "never",
        projectDir: path.resolve(__dirname, "..", ".."),
        config });
    }
    return;
  }
  const electronDist = guard(process.argv.slice(2));
  const value = createFixture(require("../../package.json").version);
  console.log(`Isolated unsigned update validation: ${value.root}`);
  try {
    const request = path.join(value.root, "build-request.json");
    fs.writeFileSync(request, JSON.stringify({ root: value.root, electronDist }), { flag: "wx" });
    native(process.execPath, [__filename, "--build-child", request]);
    fs.writeFileSync(path.join(value.root, "latest.yml"), JSON.stringify(await updateInfo(value)), { flag: "wx" });
    const initial = ownedFile(value, path.join(value.root, value.initialVersion, `OC-${value.initialVersion}-win-${value.arch}.exe`));
    const installDir = path.join(value.root, "installed");
    assert(!fs.existsSync(installDir), "Refusing an existing install directory.");
    native(initial, ["/S", "/currentuser", `/D=${installDir}`]);
    const executable = ownedFile(value, path.join(installDir, `${names(value).productName}.exe`));
    native(executable, []);
    const receiptFile = path.join(value.root, "receipt.json"), deadline = Date.now() + 180_000;
    let receipt;
    while (Date.now() < deadline) {
      if (fs.existsSync(receiptFile)) {
        receipt = JSON.parse(fs.readFileSync(receiptFile, "utf8"));
        assert.equal(receipt.schema, SCHEMA);
        assert.equal(receipt.id, value.id);
        assert.notEqual(receipt.phase, "failed", receipt.error);
        if (receipt.phase === "complete") break;
      }
      await delay(500);
    }
    assert.equal(receipt?.phase, "complete", "The installed upgrade did not return a completion receipt.");
    assert.equal(receipt.version, value.nextVersion);
    assert(Number.isSafeInteger(receipt.pid) && receipt.pid > 0, "Invalid upgraded application PID.");
    native("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
      `$ErrorActionPreference = 'Stop'; if (Get-Process -Id ${receipt.pid} -ErrorAction SilentlyContinue) { Wait-Process -Id ${receipt.pid} -Timeout 30 }`]);
    const requests = fs.readFileSync(path.join(value.root, "requests.jsonl"), "utf8").trim().split("\n").map(JSON.parse);
    assert(requests.some((entry) => entry.path.endsWith("/latest.yml")), "No real metadata request was observed.");
    assert(requests.some((entry) => entry.path.endsWith(".exe")), "No real installer download was observed.");
    const uninstall = ownedFile(value, path.join(installDir, `Uninstall ${names(value).productName}.exe`));
    const copy = path.join(value.root, "uninstall-validation.exe");
    fs.copyFileSync(uninstall, copy);
    native(copy, ["/S", "/currentuser", `_?=${installDir}`]);
    assert(!fs.existsSync(executable), "The isolated validation app was not removed.");
    assert.deepEqual(profileDigests(value), receipt.preserved, "Uninstall changed or deleted the synthetic profile.");
    fs.writeFileSync(path.join(value.root, "result.json"), JSON.stringify({ ...receipt, uninstalled: true }));
    console.log(`PASS: installed ${value.initialVersion} downloaded and replaced itself with ${value.nextVersion}; synthetic identity/data/windows preserved.`);
    console.log(`Evidence retained at ${value.root}; this is not production signing, official TLS, or OC runtime evidence.`);
  } catch (error) {
    console.error(`Validation failed; its isolated files are retained at ${value.root}.`);
    throw error;
  }
}

module.exports = { guard };
if (require.main === module) main().catch((error) => { console.error(error); process.exitCode = 1; });
