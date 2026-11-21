"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash, generateKeyPairSync, sign } = require("node:crypto");
const { createServer } = require("node:http");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  SIGNATURE_SCHEMA, compareVersions, downloadArtifact, parseRelease,
  signatureMessage, verifyReleaseSignature,
} = require("../lib/update.cjs");
const { DesktopUpdater, lastUpdateResult } = require("../lib/desktop-updater.cjs");

function release(version = "0.4.4") {
  const filename = `OC-${version}-win-x64.exe`;
  return {
    schemaVersion: 2, product: "OC", scope: "windows-first", version,
    channel: "dev-preview", label: "DEV PREVIEW", releaseNotes: ["Private preview fixture."],
    artifacts: [{ platform: "windows", arch: "x64", filename, size: 7,
      sha256: createHash("sha256").update("fixture").digest("hex"),
      contentType: "application/vnd.microsoft.portable-executable", signing: "unsigned", available: true }],
  };
}

function signed(raw) {
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  const rawPublic = Buffer.from(publicKey.export({ format: "jwk" }).x, "base64url");
  const publicBase64 = rawPublic.toString("base64");
  const digest = createHash("sha256").update(raw).digest("hex");
  const document = Buffer.from(JSON.stringify({
    schema: SIGNATURE_SCHEMA, algorithm: "ed25519",
    key_id: `sha256:${createHash("sha256").update(rawPublic).digest("hex")}`,
    manifest_sha256: digest, signature: sign(null, signatureMessage(digest), privateKey).toString("base64"),
  }));
  return { document, publicBase64 };
}

test("desktop releases are pinned to the OC key and one exact Windows artifact", () => {
  const raw = Buffer.from(JSON.stringify(release()));
  const proof = signed(raw);
  assert.match(verifyReleaseSignature(raw, proof.document, proof.publicBase64), /^[a-f0-9]{64}$/);
  assert.throws(() => verifyReleaseSignature(Buffer.concat([raw, Buffer.from(" ")]), proof.document, proof.publicBase64),
    /签名/);
  const parsed = parseRelease(raw, { currentVersion: "0.4.3", platform: "win32", arch: "x64" });
  assert.equal(parsed.updateAvailable, true);
  assert.equal(parsed.artifact.url, "https://oc.enjoyapier.cloud/downloads/oc/0.4.4/OC-0.4.4-win-x64.exe");
  assert.equal(parseRelease(raw, { currentVersion: "0.4.4", platform: "win32", arch: "x64" }).updateAvailable, false);
  assert.throws(() => parseRelease(raw, { currentVersion: "0.4.3", platform: "linux", arch: "x64" }), /Windows x64/);
  const changed = release();
  changed.artifacts[0].filename = "other.exe";
  assert.throws(() => parseRelease(Buffer.from(JSON.stringify(changed)),
    { currentVersion: "0.4.3", platform: "win32", arch: "x64" }), /元数据/);
});

test("version ordering treats a stable build as newer than its prerelease", () => {
  assert.equal(compareVersions("0.4.4", "0.4.3"), 1);
  assert.equal(compareVersions("0.4.4", "0.4.4"), 0);
  assert.equal(compareVersions("0.4.4-rc.1", "0.4.4"), -1);
  assert.equal(compareVersions("0.4.4-rc.2", "0.4.4-rc.1"), 1);
});

test("the desktop updater accepts the website's pinned signed feed", async () => {
  const raw = fs.readFileSync(path.join(__dirname, "..", "..", "..", "..", "official", "site", "downloads", "release.json"));
  const proof = fs.readFileSync(path.join(__dirname, "..", "..", "..", "..", "official", "site", "downloads", "release.json.sig"));
  const descriptor = JSON.parse(raw);
  const requests = [];
  const fetcher = async (url, init) => {
    requests.push({ url, init });
    return new Response(url.endsWith(".sig") ? proof : raw, {
      status: 200, headers: { "content-type": "application/json" },
    });
  };
  const updater = new DesktopUpdater({ fetcher, currentVersion: "0.0.0", userData: os.tmpdir(),
    platform: "win32", arch: "x64" });
  const state = await updater.check();
  assert.equal(state.phase, "available");
  assert.equal(state.availableVersion, descriptor.version);
  assert.equal(Object.hasOwn(state, "artifact"), false);
  assert.equal(requests.length, 2);
  assert(requests.every(({ init }) => init.credentials === "omit"));
});

test("the updater downloads exact bytes and refuses a changed artifact", async (context) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-client-update-"));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const bytes = Buffer.from("MZ-private-update-fixture");
  const server = createServer((request, response) => {
    response.writeHead(200, { "content-type": "application/vnd.microsoft.portable-executable",
      "content-length": String(bytes.length) });
    response.end(bytes);
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  context.after(() => new Promise((resolve) => server.close(resolve)));
  const url = `http://127.0.0.1:${server.address().port}/OC-1.0.0-win-x64.exe`;
  const artifact = { filename: "OC-1.0.0-win-x64.exe", size: bytes.length,
    sha256: createHash("sha256").update(bytes).digest("hex"),
    contentType: "application/vnd.microsoft.portable-executable", url };
  const progress = [];
  const fetches = [];
  const anonymousFetch = (requestUrl, init) => {
    fetches.push(init);
    return fetch(requestUrl, init);
  };
  const downloaded = await downloadArtifact(anonymousFetch, artifact, root, (value) => progress.push(value));
  assert.equal(fs.readFileSync(downloaded).toString(), bytes.toString());
  assert.equal(progress.at(-1), 1);
  assert(fetches.every((init) => init.credentials === "omit"));
  const electronNetFetch = async (requestUrl, init) => {
    const response = await fetch(requestUrl, init);
    // Electron net.fetch returns an empty Response.url for this direct request.
    return new Response(response.body, { status: response.status, headers: response.headers });
  };
  const electronDownloaded = await downloadArtifact(electronNetFetch, artifact, root);
  assert.equal(fs.readFileSync(electronDownloaded).toString(), bytes.toString());
  await assert.rejects(downloadArtifact(anonymousFetch, { ...artifact, sha256: "0".repeat(64) }, root), /SHA-256/);
});

test("a verified installed version becomes an immutable rollback transaction", async (context) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-client-rollback-"));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const userData = path.join(root, "profile");
  const resources = path.join(root, "resources");
  const installed = path.join(root, "installed");
  const stateRoot = path.join(root, "state");
  const executable = path.join(installed, "OC.exe");
  const currentInstaller = path.join(userData, "updates", "installed", "OC-0.4.6-win-x64.exe");
  const updateScript = path.join(resources, "updates", "windows-apply-update.ps1");
  for (const directory of [path.dirname(currentInstaller), path.join(resources, "runtime"),
    path.dirname(updateScript), installed, stateRoot]) fs.mkdirSync(directory, { recursive: true });
  fs.writeFileSync(currentInstaller, "MZ-current-installer");
  fs.writeFileSync(executable, "MZ-current-executable");
  fs.writeFileSync(updateScript, "# fixture");
  fs.writeFileSync(path.join(resources, "runtime", "runtime.json"), JSON.stringify({
    schema: "contextoctopus.native-bundle/1", release_id: "0.4.6-44075f66935c",
  }));
  const updater = new DesktopUpdater({
    fetcher: async () => { throw new Error("not used"); }, currentVersion: "0.4.6", userData,
    platform: "win32", arch: "x64", packaged: true, resourcesPath: resources,
    executablePath: executable, verifySignature: async () => "NotSigned",
    inspectVersion: async () => "0.4.6.0",
  });
  const currentSha = createHash("sha256").update("MZ-current-installer").digest("hex");
  const pinned = await updater.pinCurrentInstaller({
    artifact: { sha256: currentSha }, release: { channel: "dev-preview" },
    manifestSha256: "a".repeat(64),
  });
  assert.equal(pinned.ready, true);
  assert.deepEqual(JSON.parse(fs.readFileSync(pinned.files.descriptor, "utf8")), {
    schema: "oc.windows-update-baseline/1", app_version: "0.4.6",
    runtime_release: "0.4.6-44075f66935c", installer: "OC-0.4.6-win-x64.exe",
    sha256: currentSha, authenticode: "NotSigned", release_manifest_sha256: "a".repeat(64),
  });

  const candidate = path.join(root, "OC-0.4.7-win-x64.exe");
  fs.writeFileSync(candidate, "MZ-candidate-installer");
  const candidateSha = createHash("sha256").update("MZ-candidate-installer").digest("hex");
  updater.state = { ...updater.state, phase: "downloaded", availableVersion: "0.4.7",
    channel: "dev-preview", downloadedPath: candidate, artifact: { sha256: candidateSha } };
  const plan = await updater.installPlan({
    resourcesPath: resources, installDirectory: installed, stateRoot, executablePath: executable,
    parentPid: 123, receiptPath: path.join(userData, "updates", "last-update.json"),
  });
  assert.equal(plan.file, "powershell.exe");
  assert(plan.args.includes("-AllowUnsignedPrivateCandidate"));
  assert(plan.args.includes("-AllowUnsignedPrivateRollback"));
  assert.equal(plan.args.includes("-CustomStateRoot"), false,
    "a normal update must resume in the existing %APPDATA% browser profile");
  for (const expected of ["-ExpectedAppVersion", "0.4.7", "-ExpectedRollbackAppVersion", "0.4.6",
    "-ExpectedRollbackRuntimeRelease", "0.4.6-44075f66935c", "-StateRoot", stateRoot]) {
    assert(plan.args.includes(expected), `transaction plan lost ${expected}`);
  }
  const rollback = plan.args[plan.args.indexOf("-RollbackInstaller") + 1];
  assert.equal(fs.readFileSync(rollback, "utf8"), "MZ-current-installer");

  updater.state.phase = "downloaded";
  const customPlan = await updater.installPlan({
    resourcesPath: resources, installDirectory: installed, stateRoot, executablePath: executable,
    parentPid: 123, receiptPath: path.join(userData, "updates", "last-update.json"), customStateRoot: true,
  });
  assert(customPlan.args.includes("-CustomStateRoot"),
    "an explicitly isolated installation must keep using its custom browser profile");

  fs.appendFileSync(currentInstaller, "changed");
  await assert.rejects(updater.installPlan({
    resourcesPath: resources, installDirectory: installed, stateRoot, executablePath: executable,
    parentPid: 123, receiptPath: path.join(userData, "updates", "last-update.json"),
  }), /发生变化/);
  assert.equal(updater.status().phase, "error");
});

test("only a closed client update receipt becomes user-visible", (context) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-update-receipt-"));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const directory = path.join(root, "updates");
  const filename = path.join(directory, "last-update.json");
  fs.mkdirSync(directory, { recursive: true });
  const receipt = {
    schema: "oc.windows-client-update/2", observed_at: "2026-11-12T14:37:28Z", status: "accepted",
    candidate: { app_version: "0.4.7" }, rollback: { app_version: "0.4.6" },
    preserved: { ok: true }, health: { phase: "ready" }, failure: null,
  };
  fs.writeFileSync(filename, JSON.stringify(receipt));
  assert.deepEqual(lastUpdateResult(root), {
    status: "accepted", observedAt: receipt.observed_at,
    candidateVersion: "0.4.7", rollbackVersion: "0.4.6", failure: null,
  });
  fs.writeFileSync(filename, JSON.stringify({ ...receipt, health: { ok: true, mode: null, phase: "unconfigured" } }));
  assert.equal(lastUpdateResult(root)?.status, "accepted");
  fs.writeFileSync(filename, JSON.stringify({ ...receipt, status: "accepted", preserved: { ok: false } }));
  assert.equal(lastUpdateResult(root), null);
  fs.writeFileSync(filename, JSON.stringify({ ...receipt, unexpected: true }));
  assert.equal(lastUpdateResult(root), null);
});
