"use strict";

const assert = require("node:assert/strict");
const crypto = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { APPROVED_ORIGIN, updateFeed, validateUpdate } = require("../../lib/updater.cjs");

const SCHEMA = "oc.local-update-validation/1";
const PREFIX = "oc-update-validation-";

function readFixture(root) {
  const canonical = fs.realpathSync.native(root);
  assert.equal(canonical, root, "The validation root must be canonical.");
  assert.equal(path.dirname(root), fs.realpathSync.native(os.tmpdir()), "Only a direct temporary child is allowed.");
  assert(path.basename(root).startsWith(PREFIX), "Unexpected validation directory.");
  assert(!/\s/.test(root), "NSIS validation requires a TEMP path without whitespace.");
  assert(!fs.lstatSync(root).isSymbolicLink(), "Validation root cannot be a link.");
  const marker = path.join(root, "validation.json");
  assert(!fs.lstatSync(marker).isSymbolicLink(), "Validation marker cannot be a link.");
  const value = JSON.parse(fs.readFileSync(marker, "utf8"));
  assert.equal(value.schema, SCHEMA);
  assert.equal(value.root, root);
  assert.match(value.id, /^[a-f0-9]{32}$/);
  assert(["x64", "arm64"].includes(value.arch));
  assert.match(value.initialVersion, /^\d+\.\d+\.\d+$/);
  const [major, minor, patch] = value.initialVersion.split(".").map(Number);
  assert([major, minor, patch].every(Number.isSafeInteger));
  assert(Number.isSafeInteger(patch + 1));
  assert.equal(value.nextVersion, `${major}.${minor}.${patch + 1}`);
  return value;
}

function createFixture(version, arch = process.arch) {
  assert.equal(typeof version, "string");
  assert.match(version, /^\d+\.\d+\.\d+$/);
  assert(["x64", "arm64"].includes(arch));
  const temporary = fs.realpathSync.native(os.tmpdir());
  assert(!/\s/.test(temporary), "NSIS validation requires a TEMP path without whitespace.");
  const [major, minor, patch] = version.split(".").map(Number);
  assert([major, minor, patch, patch + 1].every(Number.isSafeInteger));
  const root = fs.mkdtempSync(path.join(temporary, PREFIX));
  const value = { schema: SCHEMA, root, id: crypto.randomBytes(16).toString("hex"), arch,
    initialVersion: version, nextVersion: `${major}.${minor}.${patch + 1}` };
  fs.writeFileSync(path.join(root, "validation.json"), JSON.stringify(value), { flag: "wx" });
  return readFixture(root);
}

function names(value) {
  return { appId: `org.onecreator.validation.${value.id}`, packageName: `oc-update-validation-${value.id}`,
    productName: `OC Update Validation ${value.id.slice(0, 8)}` };
}

function ownedFile(value, file) {
  const resolved = fs.realpathSync.native(file);
  const relative = path.relative(value.root, resolved);
  assert(relative && relative !== ".." && !relative.startsWith(`..${path.sep}`) && !path.isAbsolute(relative),
    "Validation files must stay inside their temporary root.");
  assert.equal(resolved, path.resolve(file), "Validation files cannot cross links.");
  assert(fs.statSync(resolved).isFile(), "Expected a validation file.");
  return resolved;
}

function builderConfig(value, version, electronDist) {
  assert([value.initialVersion, value.nextVersion].includes(version));
  const identity = names(value);
  return {
    extends: null, appId: identity.appId, productName: identity.productName, protocols: [], asar: true,
    forceCodeSigning: false, electronDist, npmRebuild: false, nodeGypRebuild: false,
    electronVersion: fs.readFileSync(path.join(electronDist, "version"), "utf8").trim().replace(/^v/, ""),
    directories: { output: path.join(value.root, version), buildResources: path.join(value.root, "resources") },
    extraMetadata: { name: identity.packageName, productName: identity.productName, version,
      main: "scripts/local-update/app.cjs" },
    files: ["scripts/local-update/app.cjs", "scripts/local-update/fixture.cjs", "lib/**", "package.json"],
    extraResources: [{ from: path.join(value.root, "validation.json"), to: "validation.json" }],
    artifactName: `OC-\${version}-win-\${arch}.exe`,
    publish: [{ provider: "generic", url: updateFeed(APPROVED_ORIGIN, "win32", value.arch) }],
    win: { target: ["nsis"], signAndEditExecutable: false },
    nsis: { oneClick: true, perMachine: false, allowElevation: false, runAfterFinish: false,
      createDesktopShortcut: false, createStartMenuShortcut: false, deleteAppDataOnUninstall: false },
  };
}

function writeReceipt(value, receipt) {
  const file = path.join(value.root, "receipt.json"), temporary = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(temporary, JSON.stringify({ ...receipt, schema: SCHEMA, id: value.id, pid: process.pid }), { flag: "wx" });
  fs.renameSync(temporary, file);
}

function profileDigests(value) {
  return Object.fromEntries(["sessions.json", "windows.json", "data.json"].map((name) => [name,
    crypto.createHash("sha256").update(fs.readFileSync(ownedFile(value, path.join(value.root, "userData", name)))).digest("hex")]));
}

function childEnvironment(env = process.env) {
  const allowed = new Set(["path", "systemroot", "windir", "temp", "tmp", "userprofile", "appdata",
    "localappdata", "programfiles", "programfiles(x86)", "programdata", "comspec", "number_of_processors",
    "processor_architecture"]);
  const result = Object.fromEntries(Object.entries(env).filter(([name]) => allowed.has(name.toLowerCase())));
  return { ...result, CSC_IDENTITY_AUTO_DISCOVERY: "false" };
}

function artifact(value) {
  return ownedFile(value, path.join(value.root, value.nextVersion, `OC-${value.nextVersion}-win-${value.arch}.exe`));
}

async function updateInfo(value) {
  const file = artifact(value), hash = crypto.createHash("sha512");
  for await (const chunk of fs.createReadStream(file)) hash.update(chunk);
  const info = { version: value.nextVersion, files: [{ size: fs.statSync(file).size,
    url: `/downloads/oc/${value.nextVersion}/OC-${value.nextVersion}-win-${value.arch}.exe`,
    sha512: hash.digest("base64") }] };
  validateUpdate(info, APPROVED_ORIGIN, "win32", value.arch);
  return info;
}

function responseFile(value, request) {
  const url = new URL(request.url);
  assert.equal(request.method, "GET");
  assert.equal(url.origin, APPROVED_ORIGIN);
  assert(!url.username && !url.password && !url.hash);
  assert(!request.headers.get("authorization") && !request.headers.get("cookie"), "Private credentials reached updater.");
  const feed = new URL(updateFeed(APPROVED_ORIGIN, "win32", value.arch));
  if (url.pathname === `${feed.pathname}latest.yml`) {
    assert([...url.searchParams.keys()].every((key) => key === "noCache"));
    return ownedFile(value, path.join(value.root, "latest.yml"));
  }
  assert.equal(url.search, "");
  assert.equal(url.pathname, `/downloads/oc/${value.nextVersion}/OC-${value.nextVersion}-win-${value.arch}.exe`);
  return artifact(value);
}

module.exports = { SCHEMA, createFixture, readFixture, names, ownedFile, builderConfig, childEnvironment,
  artifact, updateInfo, responseFile, writeReceipt, profileDigests };
