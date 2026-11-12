"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash, generateKeyPairSync, sign } = require("node:crypto");
const { createServer } = require("node:http");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  SIGNATURE_SCHEMA, authorizePreview, compareVersions, downloadArtifact, parseRelease,
  signatureMessage, verifyReleaseSignature,
} = require("../lib/update.cjs");
const { DesktopUpdater } = require("../lib/desktop-updater.cjs");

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
  const fetcher = async (url) => new Response(url.endsWith(".sig") ? proof : raw, {
    status: 200, headers: { "content-type": "application/json" },
  });
  const updater = new DesktopUpdater({ fetcher, currentVersion: "0.0.0", userData: os.tmpdir(),
    platform: "win32", arch: "x64" });
  const state = await updater.check();
  assert.equal(state.phase, "available");
  assert.equal(state.availableVersion, descriptor.version);
  assert.equal(state.needsPreviewCode, false);
  assert.equal(Object.hasOwn(state, "artifact"), false);
});

test("preview authorization sends the code only in one no-store HTTPS body", async () => {
  let request;
  const fetcher = async (url, init) => { request = { url, init }; return { status: 204 }; };
  assert.equal(await authorizePreview(fetcher, "OC-PREVIEW-1234567890"), true);
  assert.equal(request.url, "https://oc.enjoyapier.cloud/api/preview/access");
  assert.equal(request.init.credentials, "include");
  assert.deepEqual(JSON.parse(request.init.body), { code: "OC-PREVIEW-1234567890" });
  await assert.rejects(authorizePreview(fetcher, "short"), /格式/);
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
  const downloaded = await downloadArtifact(fetch, artifact, root, (value) => progress.push(value));
  assert.equal(fs.readFileSync(downloaded).toString(), bytes.toString());
  assert.equal(progress.at(-1), 1);
  await assert.rejects(downloadArtifact(fetch, { ...artifact, sha256: "0".repeat(64) }, root), /SHA-256/);
});
