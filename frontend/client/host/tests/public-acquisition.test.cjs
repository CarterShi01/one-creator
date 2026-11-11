"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  assertVersionCoherent, candidateCoordinates, nativeTarget, releaseDescriptorFile, verifyAcquiredArtifact,
} = require("../lib/public-acquisition.cjs");
const { checkPublicNativeEvidence } = require("../scripts/check-public-native-evidence.cjs");
const { assertUnlinkedPath } = require("../lib/path-integrity.cjs");

function fixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-public-native-contract-"));
  const bytes = Buffer.from("verified public native artifact");
  const sha256 = createHash("sha256").update(bytes).digest("hex");
  const artifact = { platform: "windows", arch: "x64", filename: "OC-1.0.0-win-x64.exe",
    size: bytes.length, sha256, contentType: "application/vnd.microsoft.portable-executable", signing: "authenticode" };
  fs.writeFileSync(path.join(root, artifact.filename), bytes);
  const release = { schemaVersion: 2, product: "OC", scope: "windows-first", version: "1.0.0", channel: "stable",
    label: "CURRENT RELEASE", releaseNotes: ["fixture"], artifacts: [artifact] };
  const receipt = { schema: "oc.public-acquisition/1", checked_at: "2026-11-07T12:00:00Z",
    origin: "https://contextoctopus.com", page_url: "https://contextoctopus.com/", target: "windows:x64",
    release: "1.0.0", filename: artifact.filename, size: artifact.size, sha256,
    browser_downloaded: true, artifact_handoff: artifact.filename };
  return { root, release, receipt, artifact };
}

function nativeEvidenceFixture() {
  const fixtureRoot = fs.mkdtempSync(path.join(os.tmpdir(), "oc-public-native-evidence-"));
  const root = path.join(fixtureRoot, "evidence");
  fs.mkdirSync(root);
  const candidateRunId = "123456";
  const sourceSha = "a".repeat(40);
  const version = "1.2.3";
  const origin = "https://candidate.example.test/";
  const lanes = [["windows:x64", "windows-x64", "windows-x64.json", "authenticode", "1"]];
  const artifacts = lanes.map(([target, slug, , signing, digestDigit]) => {
    const [platform, arch] = target.split(":");
    return { platform, arch, filename: `${slug}.bin`, size: 10, sha256: digestDigit.repeat(64),
      contentType: platform === "windows" ? "application/vnd.microsoft.portable-executable" : "application/zip", signing };
  });
  const descriptorPath = path.join(fixtureRoot, "release.json");
  fs.writeFileSync(descriptorPath, `${JSON.stringify({
    schemaVersion: 2, product: "OC", scope: "windows-first", version, channel: "release-candidate", label: "RELEASE CANDIDATE",
    releaseNotes: ["fixture"], artifacts,
  })}\n`);
  const descriptorSha256 = createHash("sha256").update(fs.readFileSync(descriptorPath)).digest("hex");
  for (const [target, slug, file, signing, digestDigit] of lanes) {
    const directory = path.join(root, `public-native-${candidateRunId}-${slug}`, "frontend", "client", "host", "test-results", "public-native");
    fs.mkdirSync(directory, { recursive: true });
    fs.writeFileSync(path.join(directory, file), JSON.stringify({
      schema: "oc.public-native-acquisition/1", observed_at: "2026-11-07T12:00:00.000Z", target,
      source_version: version, require_signed: true, status: "passed",
      candidate: { source_sha: sourceSha, workflow_run_id: candidateRunId, version, descriptor_sha256: descriptorSha256 },
      release: version, channel: "release-candidate", origin: "https://candidate.example.test",
      filename: `${slug}.bin`, size: 10, sha256: digestDigit.repeat(64), signing,
      lifecycle: { version, installed: true, first_window: true, uninstalled: true, data_preserved: true },
    }));
  }
  return { fixtureRoot, root, candidateRunId, sourceSha, version, origin, descriptorPath, descriptorSha256 };
}

test("native target rejects platform substitution", () => {
  assert.equal(nativeTarget("win32", "x64"), "windows:x64");
  assert.equal(nativeTarget("darwin", "arm64"), "macos:arm64");
  assert.equal(nativeTarget("darwin", "x64"), "macos:x64");
  assert.throws(() => nativeTarget("linux", "x64"));
  assert.throws(() => nativeTarget("win32", "arm64"));
});

test("public native acceptance rejects a source/descriptor version split", () => {
  assert.doesNotThrow(() => assertVersionCoherent("1.0.0-rc.1", "1.0.0-rc.1"));
  assert.throws(() => assertVersionCoherent("0.2.1", "0.4.1"), /version-coherent candidate/);
});

test("public native acceptance binds one explicit candidate descriptor and workflow identity", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-public-native-descriptor-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const descriptor = path.join(root, "release.json");
  fs.writeFileSync(descriptor, "{}\n");
  assert.equal(releaseDescriptorFile(descriptor), fs.realpathSync.native(descriptor));
  assert.throws(() => releaseDescriptorFile(path.relative(process.cwd(), descriptor)), /absolute and normalized/);
  assert.throws(() => releaseDescriptorFile(`${root}${path.sep}child${path.sep}..${path.sep}release.json`), /normalized/);
  fs.writeFileSync(path.join(root, "oversized.json"), Buffer.alloc(1024 * 1024 + 1));
  assert.throws(() => releaseDescriptorFile(path.join(root, "oversized.json")), /bounded/);
  assert.deepEqual(candidateCoordinates({ sourceSha: "a".repeat(40), runId: "123", version: "1.2.3" }, "1.2.3"),
    { source_sha: "a".repeat(40), workflow_run_id: "123", version: "1.2.3" });
  assert.throws(() => candidateCoordinates({ sourceSha: "bad", runId: "123", version: "1.2.3" }, "1.2.3"), /source SHA/);
  assert.throws(() => candidateCoordinates({ sourceSha: "a".repeat(40), runId: "0", version: "1.2.3" }, "1.2.3"), /run ID/);
  assert.throws(() => candidateCoordinates({ sourceSha: "a".repeat(40), runId: "123", version: "1.2.4" }, "1.2.3"), /version/);
});

test("path integrity rejects linked components without comparing path spellings", (t) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-path-integrity-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const owned = path.join(root, "owned");
  const linked = path.join(root, "linked");
  fs.mkdirSync(owned);
  fs.writeFileSync(path.join(owned, "receipt.json"), "{}\n");
  assert.equal(assertUnlinkedPath(path.join(owned, "receipt.json")), path.resolve(owned, "receipt.json"));
  try {
    fs.symlinkSync(owned, linked, process.platform === "win32" ? "junction" : "dir");
  } catch (error) {
    if (process.platform === "win32" && ["EPERM", "EACCES"].includes(error.code)) {
      t.skip("This Windows account cannot create a junction for the linked-component regression test.");
      return;
    }
    throw error;
  }
  assert.throws(() => assertUnlinkedPath(path.join(linked, "receipt.json"), "linked path"), /linked path/);
});

test("native workflow consumes the same sealed candidate instead of the checked-in preview descriptor", () => {
  const workflow = fs.readFileSync(path.join(__dirname, "..", "..", "..", "..", ".github", "workflows",
    "public-native-acquisition-validate.yml"), "utf8");
  assert.match(workflow, /getWorkflowRun/);
  assert.match(workflow, /run-id: \$\{\{ inputs\.candidate_run_id \}\}/);
  assert.match(workflow, /npm --prefix official\/site run verify:release-candidate/);
  assert.match(workflow, /OC_PUBLIC_RELEASE_DESCRIPTOR: \$\{\{ github\.workspace \}\}\/candidate\/downloads\/release\.json/g);
  assert.match(workflow, /OC_PUBLIC_CANDIDATE_SOURCE_SHA/);
  assert.match(workflow, /OC_PUBLIC_CANDIDATE_RUN_ID/);
  assert.match(workflow, /OC_PUBLIC_CANDIDATE_VERSION/);
});

test("interactive allocation accepts the passed candidate-bound Windows-first lane", (t) => {
  const value = nativeEvidenceFixture();
  t.after(() => fs.rmSync(value.fixtureRoot, { recursive: true, force: true }));
  assert.deepEqual(checkPublicNativeEvidence(value), { descriptor_sha256: value.descriptorSha256, lanes: 1 });
});

test("interactive allocation rejects missing or candidate-split public-native evidence", (t) => {
  const missing = nativeEvidenceFixture();
  const split = nativeEvidenceFixture();
  const artifactSplit = nativeEvidenceFixture();
  t.after(() => {
    fs.rmSync(missing.fixtureRoot, { recursive: true, force: true });
    fs.rmSync(split.fixtureRoot, { recursive: true, force: true });
    fs.rmSync(artifactSplit.fixtureRoot, { recursive: true, force: true });
  });
  fs.rmSync(path.join(missing.root, `public-native-${missing.candidateRunId}-windows-x64`), { recursive: true });
  assert.throws(() => checkPublicNativeEvidence(missing), /active Windows-first lane/);
  const receipt = path.join(split.root, `public-native-${split.candidateRunId}-windows-x64`, "frontend", "client", "host", "test-results",
    "public-native", "windows-x64.json");
  const changed = JSON.parse(fs.readFileSync(receipt, "utf8"));
  changed.candidate.descriptor_sha256 = "e".repeat(64);
  fs.writeFileSync(receipt, JSON.stringify(changed));
  assert.throws(() => checkPublicNativeEvidence(split), /sealed candidate descriptor/);
  const artifactReceipt = path.join(artifactSplit.root, `public-native-${artifactSplit.candidateRunId}-windows-x64`,
    "frontend", "client", "host", "test-results", "public-native", "windows-x64.json");
  const changedArtifact = JSON.parse(fs.readFileSync(artifactReceipt, "utf8"));
  changedArtifact.sha256 = "f".repeat(64);
  fs.writeFileSync(artifactReceipt, JSON.stringify(changedArtifact));
  assert.throws(() => checkPublicNativeEvidence(artifactSplit), /artifact differs/);
});

test("native side independently verifies the browser receipt and clean artifact directory", (t) => {
  const value = fixture();
  t.after(() => fs.rmSync(value.root, { recursive: true, force: true }));
  const verified = verifyAcquiredArtifact({ release: value.release, receipt: value.receipt,
    artifactDirectory: value.root, platform: "win32", arch: "x64" });
  assert.equal(verified.file, path.join(fs.realpathSync.native(value.root), value.artifact.filename));

  const mutations = [
    { receipt: { ...value.receipt, browser_downloaded: false } },
    { receipt: { ...value.receipt, target: "macos:x64" } },
    { receipt: { ...value.receipt, page_url: "https://login.example.test/" } },
    { receipt: { ...value.receipt, sha256: "0".repeat(64) } },
    { release: { ...value.release, channel: "dev-preview" } },
  ];
  for (const mutation of mutations) assert.throws(() => verifyAcquiredArtifact({
    release: mutation.release ?? value.release, receipt: mutation.receipt ?? value.receipt,
    artifactDirectory: value.root, platform: "win32", arch: "x64",
  }));
});

test("native side rejects extra or changed browser download bytes", (t) => {
  const value = fixture();
  t.after(() => fs.rmSync(value.root, { recursive: true, force: true }));
  fs.writeFileSync(path.join(value.root, "unexpected.txt"), "not clean");
  assert.throws(() => verifyAcquiredArtifact({ release: value.release, receipt: value.receipt,
    artifactDirectory: value.root, platform: "win32", arch: "x64" }), /only the expected/);
  fs.rmSync(path.join(value.root, "unexpected.txt"));
  fs.appendFileSync(path.join(value.root, value.artifact.filename), "changed");
  assert.throws(() => verifyAcquiredArtifact({ release: value.release, receipt: value.receipt,
    artifactDirectory: value.root, platform: "win32", arch: "x64" }), /wrong size/);
});
