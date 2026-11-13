"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const { createFixture, readFixture, names, ownedFile, builderConfig, childEnvironment, updateInfo, responseFile, writeReceipt, profileDigests } = require("../scripts/local-update/fixture.cjs");
const { guard } = require("../scripts/local-update/run.cjs");
const { APPROVED_ORIGIN, validateUpdate } = require("../lib/updater.cjs");

function fixture(t) {
  const value = createFixture("0.4.1", "x64");
  t.after(() => { readFixture(value.root); fs.rmSync(value.root, { recursive: true }); });
  fs.mkdirSync(path.join(value.root, value.nextVersion));
  fs.writeFileSync(path.join(value.root, value.nextVersion, `OC-${value.nextVersion}-win-x64.exe`), "synthetic installer bytes");
  fs.writeFileSync(path.join(value.root, "latest.yml"), "{}");
  return value;
}

test("isolated update identity never inherits the production app ID protocol installer hook or release signing path", async (t) => {
  const value = fixture(t), electronDist = path.join(value.root, "electron");
  fs.mkdirSync(electronDist);
  fs.writeFileSync(path.join(electronDist, "version"), "42.11.18");
  const config = builderConfig(value, value.initialVersion, electronDist);
  assert.match(names(value).appId, /^org\.onecreator\.validation\.[a-f0-9]{32}$/);
  assert.notEqual(config.appId, require("../package.json").build.appId);
  assert.equal(config.forceCodeSigning, false);
  assert.deepEqual(config.protocols, []);
  assert.equal(config.beforePack, undefined);
  assert.equal(config.afterSign, undefined);
  assert.equal(config.nsis.include, undefined);
  assert.equal(config.nsis.perMachine, false);
  assert.equal(config.nsis.allowElevation, false);
  assert.equal(config.nsis.runAfterFinish, false);
  assert.equal(config.win.signAndEditExecutable, false);
  assert.equal(config.extraMetadata.main, "scripts/local-update/app.cjs");
  assert(!config.files.includes("main.cjs") && !config.files.includes("app/**"));
  assert.throws(() => builderConfig(value, "0.4.3", electronDist));
  const file = path.join(value.root, "builder.json");
  fs.writeFileSync(file, JSON.stringify(config));
  const { getConfig, validateConfiguration } = require("app-builder-lib/out/util/config/config");
  const { DebugLogger } = require("builder-util");
  const resolved = await getConfig(path.resolve(__dirname, ".."), file);
  await validateConfiguration(resolved, new DebugLogger(false));
  assert.equal(resolved.beforePack, undefined);
  assert.equal(resolved.afterSign, undefined);
  assert.equal(resolved.nsis.include, undefined);
  assert.deepEqual(resolved.protocols, []);
  assert.equal(resolved.extraResources.length, 1);
});

test("validation receipts replace atomically and preservation checks hash the actual retained profile", (t) => {
  const value = fixture(t);
  writeReceipt(value, { phase: "installing" });
  writeReceipt(value, { phase: "complete" });
  const receipt = JSON.parse(fs.readFileSync(path.join(value.root, "receipt.json"), "utf8"));
  assert.equal(receipt.id, value.id);
  assert.equal(receipt.pid, process.pid);
  assert.equal(receipt.phase, "complete");
  assert(!fs.readdirSync(value.root).some((file) => file.endsWith(".tmp")));
  const profile = path.join(value.root, "userData");
  fs.mkdirSync(profile);
  for (const name of ["sessions.json", "windows.json", "data.json"]) fs.writeFileSync(path.join(profile, name), "{}");
  const before = profileDigests(value);
  fs.writeFileSync(path.join(profile, "data.json"), '{"changed":true}');
  assert.notDeepEqual(profileDigests(value), before);
  fs.unlinkSync(path.join(profile, "data.json"));
  assert.throws(() => profileDigests(value));
  assert.throws(() => createFixture("invalid", "x64"));
  assert.throws(() => createFixture("0.4.1", "ia32"));
});

test("local update runner requires explicit consent a real distribution and refuses CI or production modes", (t) => {
  const value = fixture(t), electronDist = path.join(value.root, "electron");
  fs.mkdirSync(electronDist);
  fs.writeFileSync(path.join(electronDist, "electron.exe"), "not executed");
  fs.writeFileSync(path.join(electronDist, "version"), "42.11.18");
  const args = ["--execute-isolated", "--electron-dist", electronDist];
  assert.equal(guard(args, {}, "win32"), electronDist);
  assert.throws(() => guard(args, { CI: "true" }, "win32"));
  assert.throws(() => guard(args, { OC_DESKTOP_RELEASE: "1" }, "win32"));
  assert.throws(() => guard(args, {}, "darwin"));
  assert.throws(() => guard(args.slice(1), {}, "win32"));
  assert.throws(() => guard([...args, "--publish"], {}, "win32"));
});

test("builder and installed app child processes receive no signing private OC or CI credentials", () => {
  const env = childEnvironment({ Path: "tools", SystemRoot: "windows", TEMP: "tmp", CI: "true",
    OC_DESKTOP_RELEASE: "1", CSC_LINK: "private certificate", CSC_KEY_PASSWORD: "private password",
    GH_TOKEN: "private token", OC_APP_TOKEN: "private session", ELECTRON_RUN_AS_NODE: "1" });
  assert.deepEqual(env, { Path: "tools", SystemRoot: "windows", TEMP: "tmp", CSC_IDENTITY_AUTO_DISCOVERY: "false" });
});

test("fixture files cannot escape into the shared temp root a different profile or a linked file", (t) => {
  const value = fixture(t);
  assert.throws(() => readFixture(path.dirname(value.root)));
  assert.throws(() => readFixture(`${value.root}${path.sep}..${path.sep}${path.basename(value.root)}`));
  assert.throws(() => ownedFile(value, os.tmpdir()));
  const other = fixture(t);
  assert.throws(() => ownedFile(value, path.join(other.root, "latest.yml")));
  const nested = path.join(value.root, "linked");
  fs.symlinkSync(other.root, nested, process.platform === "win32" ? "junction" : "dir");
  try { assert.throws(() => ownedFile(value, path.join(nested, "latest.yml"))); }
  finally { fs.unlinkSync(nested); }
});

test("local feed uses real installer length SHA512 and exact official production path validation", async (t) => {
  const value = fixture(t), info = await updateInfo(value);
  assert.equal(validateUpdate(info, APPROVED_ORIGIN, "win32", "x64"), value.nextVersion);
  assert.equal(info.files[0].size, Buffer.byteLength("synthetic installer bytes"));
  assert.equal(Buffer.from(info.files[0].sha512, "base64").length, 64);
  fs.writeFileSync(path.join(value.root, value.nextVersion, `OC-${value.nextVersion}-win-x64.exe`), "different bytes");
  assert.notEqual((await updateInfo(value)).files[0].sha512, info.files[0].sha512);
});

test("test-only transport accepts exact metadata and artifacts and rejects credentials origins and path injection", (t) => {
  const value = fixture(t);
  const feed = `${APPROVED_ORIGIN}/downloads/updates/win32-x64/latest.yml`;
  const installer = `${APPROVED_ORIGIN}/downloads/oc/${value.nextVersion}/OC-${value.nextVersion}-win-x64.exe`;
  assert.equal(responseFile(value, new Request(`${feed}?noCache=123`)), path.join(value.root, "latest.yml"));
  assert.equal(responseFile(value, new Request(installer)), path.join(value.root, value.nextVersion, `OC-${value.nextVersion}-win-x64.exe`));
  for (const url of [feed.replace("https:", "http:"), feed.replace("oc.enjoyapier.cloud", "other.invalid"),
    `${feed}?token=private`, `${installer}?noCache=123`, `${APPROVED_ORIGIN}/v1/me`,
    installer.replace(`/${value.nextVersion}/`, "/0.4.0/")]) {
    assert.throws(() => responseFile(value, new Request(url)));
  }
  for (const headers of [{ authorization: "private" }, { cookie: "private" }]) {
    assert.throws(() => responseFile(value, new Request(feed, { headers })));
  }
  assert.throws(() => responseFile(value, new Request(feed, { method: "POST" })));
});
