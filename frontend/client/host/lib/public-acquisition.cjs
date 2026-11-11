"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { assertUnlinkedPath } = require("./path-integrity.cjs");

function nativeTarget(platform = process.platform, arch = process.arch) {
  if (platform === "win32" && arch === "x64") return "windows:x64";
  if (platform === "darwin" && ["x64", "arm64"].includes(arch)) return `macos:${arch}`;
  throw new Error(`Public native acquisition is unsupported on ${platform}:${arch}.`);
}

function digest(file) {
  const hash = createHash("sha256");
  const handle = fs.openSync(file, "r");
  const buffer = Buffer.allocUnsafe(1024 * 1024);
  try {
    let count;
    do {
      count = fs.readSync(handle, buffer, 0, buffer.length, null);
      if (count) hash.update(buffer.subarray(0, count));
    } while (count);
  } finally {
    fs.closeSync(handle);
  }
  return hash.digest("hex");
}

function assertVersionCoherent(releaseVersion, sourceVersion) {
  assert.equal(releaseVersion, sourceVersion,
    `Public release ${releaseVersion} differs from desktop source ${sourceVersion}; build a version-coherent candidate.`);
}

function releaseDescriptorFile(value, fallback) {
  const file = path.resolve(value || fallback);
  if (value) assert(path.isAbsolute(value) && !value.split(/[\\/]/).some((segment) => segment === "." || segment === ".."),
    "Explicit native release descriptor path must be absolute and normalized.");
  const details = fs.lstatSync(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size > 0 && details.size <= 1024 * 1024,
    "Native release descriptor must be one bounded owned regular file.");
  if (value) assertUnlinkedPath(file, "Native release descriptor path cannot traverse a linked directory.");
  const canonical = fs.realpathSync.native(file);
  return canonical;
}

function candidateCoordinates({ sourceSha, runId, version }, releaseVersion) {
  assert(/^[a-f0-9]{40}$/.test(sourceSha), "Candidate source SHA must contain 40 lowercase hexadecimal characters.");
  assert(/^[1-9][0-9]*$/.test(String(runId)), "Candidate workflow run ID must be a positive integer.");
  assert.equal(version, releaseVersion, "Candidate input version differs from the sealed release descriptor.");
  return { source_sha: sourceSha, workflow_run_id: String(runId), version };
}

function verifyAcquiredArtifact({ release, receipt, artifactDirectory, platform = process.platform,
  arch = process.arch, requireSigned = true }) {
  const target = nativeTarget(platform, arch);
  const artifact = release.artifacts.find((item) => `${item.platform}:${item.arch}` === target);
  assert(artifact, `Release ${release.version} does not contain ${target}.`);
  assert.equal(receipt.schema, "oc.public-acquisition/1", "Unknown public-acquisition receipt schema.");
  assert.equal(receipt.target, target, "Browser receipt target differs from this native runner.");
  assert.equal(receipt.release, release.version, "Browser receipt release differs from the sealed release descriptor.");
  assert.equal(receipt.filename, artifact.filename, "Browser receipt filename differs from the release descriptor.");
  assert.equal(receipt.size, artifact.size, "Browser receipt size differs from the release descriptor.");
  assert.equal(receipt.sha256, artifact.sha256, "Browser receipt digest differs from the release descriptor.");
  assert.equal(receipt.browser_downloaded, true, "Native acceptance requires a complete browser download.");
  assert.equal(receipt.artifact_handoff, artifact.filename, "Browser did not hand off the verified artifact.");
  const origin = new URL(receipt.origin);
  const page = new URL(receipt.page_url);
  assert.equal(origin.protocol, "https:", "Native acceptance must originate from HTTPS.");
  assert.equal(page.origin, origin.origin, "Browser receipt left the selected public origin.");
  assert(Number.isFinite(Date.parse(receipt.checked_at)), "Browser receipt has no valid observation time.");
  if (requireSigned) {
    assert(["release-candidate", "stable"].includes(release.channel), "Release acceptance refuses an unsigned preview channel.");
    const expected = artifact.platform === "windows" ? "authenticode" : "developer-id-notarized";
    assert.equal(artifact.signing, expected, `Release acceptance requires ${expected} for ${target}.`);
  }

  const requestedRoot = path.resolve(artifactDirectory);
  assertUnlinkedPath(requestedRoot, "Native acquisition directory cannot traverse a linked directory.");
  const root = fs.realpathSync.native(requestedRoot);
  assert.deepEqual(fs.readdirSync(root).sort(), [artifact.filename], "Native acquisition directory must contain only the expected browser download.");
  const file = path.join(root, artifact.filename);
  const before = fs.lstatSync(file);
  assert(before.isFile() && !before.isSymbolicLink(), "Acquired artifact is not a regular file.");
  assert.equal(before.size, artifact.size, "Acquired artifact has the wrong size.");
  assertUnlinkedPath(file, "Acquired artifact escaped its clean download directory.");
  assert.equal(digest(file), artifact.sha256, "Acquired artifact failed native-side SHA-256 verification.");
  const after = fs.lstatSync(file);
  assert.equal(after.size, before.size, "Acquired artifact changed during native-side verification.");
  assert.equal(after.mtimeMs, before.mtimeMs, "Acquired artifact timestamp changed during native-side verification.");
  return { target, artifact, file };
}

module.exports = { assertVersionCoherent, candidateCoordinates, digest, nativeTarget, releaseDescriptorFile, verifyAcquiredArtifact };
