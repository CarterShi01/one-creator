"use strict";

const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { checkOwnedReleaseSource } = require("./check-owned-release-source.cjs");
const { releaseArtifactPaths } = require("./verify-release-artifact.cjs");

const desktop = path.resolve(__dirname, "..");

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
  } finally { fs.closeSync(handle); }
  return hash.digest("hex");
}

function regularFile(file, label) {
  const details = fs.lstatSync(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1,
    `${label} must be one owned regular file.`);
  return details;
}

function boundedJson(file, label) {
  const details = regularFile(file, label);
  assert(details.size > 0 && details.size <= 1024 * 1024, `${label} has an unsafe size.`);
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function exportOwnedRelease({ env = process.env, root = desktop, platform = process.platform, arch = process.arch,
  sourceVerifier = checkOwnedReleaseSource } = {}) {
  const source = sourceVerifier(env, path.resolve(root, "..", "..", ".."));
  assert.equal(source.authority, "operator-owned", "Native handoff export requires operator-owned release authority.");
  const version = require(path.join(root, "package.json")).version;
  const paths = releaseArtifactPaths(root, version, platform, arch);
  const artifact = regularFile(paths.artifact, "Signed native artifact");
  const artifactSha256 = digest(paths.artifact);
  const receiptPath = path.join(root, "test-results", "release-candidate", `${paths.target.replace(":", "-")}.json`);
  const receipt = boundedJson(receiptPath, "Native verification receipt");
  assert.deepEqual(Object.keys(receipt).sort(), ["filename", "release_trust", "schema", "security", "sha256",
    "size", "target", "verified_at", "version"].sort(), "Native verification receipt shape changed.");
  assert.equal(receipt.schema, "oc.desktop-release-artifact/1");
  assert.equal(receipt.version, version);
  assert.equal(receipt.target, paths.target);
  assert.equal(receipt.filename, path.basename(paths.artifact));
  assert.equal(receipt.size, artifact.size);
  assert.equal(receipt.sha256, artifactSha256);
  assert.equal(receipt.release_trust, "embedded-contextoctopus-ed25519-public-key");

  const evidence = [
    [receiptPath, "native-verification.json"],
    [path.join(root, "release-inputs", "receipt.json"), "personal-release-inputs.json"],
    [path.join(root, "release-inputs", "personal-release-verification.json"), "personal-release-verification.json"],
  ];
  for (const [file, name] of evidence) regularFile(file, name);
  const destination = path.resolve(String(env.OC_DESKTOP_OWNED_EXPORT_DIR || ""));
  assert(path.isAbsolute(String(env.OC_DESKTOP_OWNED_EXPORT_DIR || "")),
    "Operator-owned export requires an absolute OC_DESKTOP_OWNED_EXPORT_DIR.");
  assert(!fs.existsSync(destination), "Operator-owned export destination must not exist.");
  const parent = fs.realpathSync(path.dirname(destination));
  assert.equal(path.dirname(destination), parent, "Operator-owned export parent must be a canonical directory.");
  fs.mkdirSync(destination, { mode: 0o700 });
  const copiedArtifact = path.join(destination, path.basename(paths.artifact));
  fs.copyFileSync(paths.artifact, copiedArtifact, fs.constants.COPYFILE_EXCL);
  const copied = regularFile(copiedArtifact, "Exported native artifact");
  assert.equal(copied.size, artifact.size, "Exported native artifact size changed during copy.");
  assert.equal(digest(copiedArtifact), artifactSha256, "Exported native artifact changed during copy.");
  for (const [file, name] of evidence) fs.copyFileSync(file, path.join(destination, name), fs.constants.COPYFILE_EXCL);
  const handoff = {
    schema: "oc.desktop-owned-native-handoff/1",
    created_at: new Date().toISOString(),
    source_sha: source.sourceSha,
    source_ref: source.sourceRef,
    build_authority: source.authority,
    version,
    target: paths.target,
    artifact: { filename: receipt.filename, size: receipt.size, sha256: receipt.sha256 },
    evidence: evidence.map(([, name]) => name),
  };
  fs.writeFileSync(path.join(destination, "handoff.json"), `${JSON.stringify(handoff, null, 2)}\n`,
    { flag: "wx", mode: 0o600 });
  console.log(`Exported ${paths.target} signed release handoff to ${destination}.`);
  return handoff;
}

if (require.main === module) {
  try { exportOwnedRelease(); }
  catch (error) {
    console.error(`FAIL: export operator-owned native release: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { exportOwnedRelease };
