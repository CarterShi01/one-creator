"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { Readable } = require("node:stream");
const { app, safeStorage } = require("electron");
const { readFixture, names, responseFile, writeReceipt, profileDigests } = require("./fixture.cjs");
const { createUpdater } = require("../../lib/updater.cjs");
const { createCredentialStore } = require("../../lib/credential-store.cjs");
const { createWindowState } = require("../../lib/window-state.cjs");

let value;
const fail = (error) => {
  console.error(error);
  if (value) writeReceipt(value, { phase: "failed", error: error.message });
  clearTimeout(deadline);
  app.exit(1);
};
const deadline = setTimeout(() => fail(new Error("Local update validation timed out.")), 180_000);

async function main() {
  assert(app.isPackaged, "The validation app must be installed.");
  value = readFixture(JSON.parse(fs.readFileSync(path.join(process.resourcesPath, "validation.json"), "utf8")).root);
  const identity = names(value);
  app.setName(identity.productName);
  for (const name of ["appData", "userData", "sessionData", "logs", "crashDumps"]) {
    const directory = path.join(value.root, name);
    fs.mkdirSync(directory, { recursive: true });
    app.setPath(name, directory);
  }
  process.env.LOCALAPPDATA = path.join(value.root, "cache");
  fs.mkdirSync(process.env.LOCALAPPDATA, { recursive: true });
  app.setAppUserModelId(identity.appId);
  await app.whenReady();
  assert(app.requestSingleInstanceLock(), "Another validation instance is already running.");
  const version = app.getVersion(), profile = app.getPath("userData"), origin = "https://validation.invalid";
  const scope = { server: origin, account: value.id, revision: "1" };
  const credentials = createCredentialStore({ file: path.join(profile, "sessions.json"),
    available: () => safeStorage.isEncryptionAvailable(),
    encrypt: (text) => safeStorage.encryptString(text), decrypt: (bytes) => safeStorage.decryptString(bytes) });
  const windows = await createWindowState({ file: path.join(profile, "windows.json"), log() {} });
  const digests = () => profileDigests(value);
  const preserved = path.join(value.root, "preserved.json");
  if (version === value.nextVersion) {
    assert.deepEqual(digests(), JSON.parse(fs.readFileSync(preserved, "utf8")));
    assert.equal(credentials.get(origin)?.token, `validation-only-${value.id}`);
    assert.equal(windows.restore(scope, [{ x: 0, y: 0, width: 1920, height: 1080 }])[0]?.route,
      `/cockpit?project=${value.id}`);
    assert.equal(JSON.parse(fs.readFileSync(path.join(profile, "data.json"), "utf8")).id, value.id);
    writeReceipt(value, { phase: "complete", version,
      preserved: digests(), productionSigningValidated: false, officialHTTPSValidated: false,
      businessRuntimeValidated: false });
    clearTimeout(deadline);
    app.quit();
    return;
  }
  assert.equal(version, value.initialVersion);
  assert(!fs.existsSync(preserved), "Refusing to overwrite an existing validation profile.");
  credentials.set(origin, { token: `validation-only-${value.id}`, account: value.id, label: "Validation only" });
  windows.save([{ id: value.id, route: `/cockpit?project=${value.id}`, maximized: false,
    bounds: { x: 100, y: 100, width: 1000, height: 800 } }], scope);
  fs.writeFileSync(path.join(profile, "data.json"), JSON.stringify({ id: value.id }), { flag: "wx" });
  fs.writeFileSync(preserved, JSON.stringify(digests()), { flag: "wx" });
  const { autoUpdater } = require("electron-updater");
  // Only this disposable app substitutes transport; production HTTPS and signing code are unchanged.
  autoUpdater.netSession.protocol.handle("https", (request) => {
    try {
      const file = responseFile(value, request);
      fs.appendFileSync(path.join(value.root, "requests.jsonl"), `${JSON.stringify({ path: new URL(request.url).pathname })}\n`);
      return new Response(Readable.toWeb(fs.createReadStream(file)), {
        headers: { "content-length": String(fs.statSync(file).size),
          "content-type": file.endsWith(".yml") ? "application/yaml" : "application/octet-stream" },
      });
    } catch (error) { fail(error); return Response.error(); }
  });
  autoUpdater.netSession.protocol.handle("http", () => {
    fail(new Error("Unexpected insecure updater request."));
    return Response.error();
  });
  const service = createUpdater({ updater: autoUpdater, packaged: app.isPackaged, arch: value.arch,
    beforeInstall: async () => {
      assert.deepEqual(digests(), JSON.parse(fs.readFileSync(preserved, "utf8")));
      writeReceipt(value, { phase: "installing", version: service.state.version });
    },
    changed() {}, log() {},
  });
  await service.check();
  assert.equal(service.state.version, value.nextVersion);
  await service.download();
  await service.install();
}

main().catch(fail);
