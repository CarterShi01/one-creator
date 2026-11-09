#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { digest, releaseDescriptorFile } = require("../lib/public-acquisition.cjs");

const lanes = [
  ["windows:x64", "windows-x64", "windows-x64.json", "authenticode"],
  ["macos:x64", "macos-x64", "macos-x64.json", "developer-id-notarized"],
  ["macos:arm64", "macos-arm64", "macos-arm64.json", "developer-id-notarized"],
];

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} to verify public-native evidence.`);
  return value;
}

function readReceipt(file) {
  const details = fs.lstatSync(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size > 0 && details.size <= 1024 * 1024,
    `Public-native receipt is not an owned bounded file: ${file}`);
  assert.equal(path.relative(file, fs.realpathSync.native(file)), "", "Public-native receipt traverses a linked directory.");
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function checkPublicNativeEvidence({ root, candidateRunId, sourceSha, version, origin, descriptorPath }) {
  assert(/^[1-9][0-9]*$/.test(String(candidateRunId)), "Public-native candidate run ID must be a positive integer.");
  assert(/^[a-f0-9]{40}$/.test(sourceSha), "Public-native candidate source SHA is invalid.");
  assert(typeof version === "string" && version.length > 0, "Public-native candidate version is empty.");
  const canonicalRoot = fs.realpathSync.native(path.resolve(root));
  assert.equal(path.relative(path.resolve(root), canonicalRoot), "", "Public-native evidence root traverses a linked directory.");
  const expectedDirectories = lanes.map(([, slug]) => `public-native-${candidateRunId}-${slug}`).sort();
  assert.deepEqual(fs.readdirSync(canonicalRoot).sort(), expectedDirectories,
    "Public-native workflow evidence does not contain exactly the three native lanes.");
  const originUrl = new URL(origin);
  assert.equal(originUrl.protocol, "https:", "Public-native evidence origin must use HTTPS.");
  assert.equal(originUrl.username, "");
  assert.equal(originUrl.password, "");
  assert.equal(originUrl.pathname, "/");
  assert.equal(originUrl.search, "");
  assert.equal(originUrl.hash, "");
  const canonicalOrigin = originUrl.origin;
  const descriptorFile = releaseDescriptorFile(descriptorPath);
  const descriptor = JSON.parse(fs.readFileSync(descriptorFile, "utf8"));
  assert.equal(descriptor.version, version, "Public-native descriptor version differs from the candidate input.");
  assert.equal(descriptor.channel, "release-candidate", "Public-native descriptor is not a release candidate.");
  assert(Array.isArray(descriptor.artifacts), "Public-native descriptor has no artifacts.");
  assert.deepEqual(descriptor.artifacts.map((artifact) => `${artifact.platform}:${artifact.arch}`).sort(),
    lanes.map(([target]) => target).sort(), "Public-native descriptor does not contain exactly the three native targets.");
  const descriptorSha256 = digest(descriptorFile);
  const descriptorDigests = new Set();
  const artifactDigests = new Set();
  for (const [target, slug, receiptName, signing] of lanes) {
    const receipt = readReceipt(path.join(canonicalRoot, `public-native-${candidateRunId}-${slug}`,
      "frontend", "client", "host", "test-results", "public-native", receiptName));
    assert.equal(receipt.schema, "oc.public-native-acquisition/1");
    assert.equal(receipt.status, "passed", `${target} public-native lane did not pass.`);
    assert.equal(receipt.target, target);
    assert.equal(receipt.source_version, version);
    assert.equal(receipt.require_signed, true);
    assert(Number.isFinite(Date.parse(receipt.observed_at)), `${target} public-native timestamp is invalid.`);
    assert.deepEqual({
      source_sha: receipt.candidate?.source_sha,
      workflow_run_id: receipt.candidate?.workflow_run_id,
      version: receipt.candidate?.version,
    }, { source_sha: sourceSha, workflow_run_id: String(candidateRunId), version });
    assert(/^[a-f0-9]{64}$/.test(receipt.candidate?.descriptor_sha256), `${target} descriptor digest is invalid.`);
    assert.equal(receipt.candidate.descriptor_sha256, descriptorSha256,
      `${target} receipt did not execute the sealed candidate descriptor.`);
    descriptorDigests.add(receipt.candidate.descriptor_sha256);
    assert.equal(receipt.release, version);
    assert.equal(receipt.channel, "release-candidate");
    assert.equal(receipt.origin, canonicalOrigin);
    const artifact = descriptor.artifacts.find((item) => `${item.platform}:${item.arch}` === target);
    assert.deepEqual({ filename: receipt.filename, size: receipt.size, sha256: receipt.sha256, signing: receipt.signing },
      { filename: artifact.filename, size: artifact.size, sha256: artifact.sha256, signing: artifact.signing },
      `${target} receipt artifact differs from the sealed candidate descriptor.`);
    assert.equal(receipt.signing, signing, `${target} candidate has the wrong signing contract.`);
    assert(/^[a-f0-9]{64}$/.test(receipt.sha256), `${target} artifact digest is invalid.`);
    artifactDigests.add(receipt.sha256);
    for (const key of ["installed", "first_window", "uninstalled", "data_preserved"]) {
      assert.equal(receipt.lifecycle?.[key], true, `${target} lifecycle did not prove ${key}.`);
    }
    assert.equal(receipt.lifecycle?.version, version, `${target} installed version changed.`);
  }
  assert.equal(descriptorDigests.size, 1, "Public-native lanes used different candidate descriptors.");
  assert.equal(artifactDigests.size, 3, "Public-native lanes did not execute three distinct artifacts.");
  return { descriptor_sha256: [...descriptorDigests][0], lanes: lanes.length };
}

function main() {
  const result = checkPublicNativeEvidence({
    root: required("OC_PUBLIC_NATIVE_EVIDENCE_ROOT"),
    candidateRunId: required("OC_PUBLIC_CANDIDATE_RUN_ID"),
    sourceSha: required("OC_PUBLIC_CANDIDATE_SOURCE_SHA"),
    version: required("OC_PUBLIC_CANDIDATE_VERSION"),
    origin: required("OC_PUBLIC_ORIGIN"),
    descriptorPath: required("OC_PUBLIC_RELEASE_DESCRIPTOR"),
  });
  console.log(`PASS: ${result.lanes} public-native lanes share descriptor ${result.descriptor_sha256}.`);
}

if (require.main === module) {
  try { main(); } catch (error) {
    console.error(`FAIL: public-native evidence: ${error.message}`);
    process.exitCode = 1;
  }
}

module.exports = { checkPublicNativeEvidence };
