#!/usr/bin/env node
"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  captureInteractiveDownload, finalizeInteractiveEvidence, prepareInteractiveEvidence, validateInteractiveEvidence,
} = require("../lib/interactive-acceptance.cjs");

function required(name) {
  const value = process.env[name];
  if (!value) throw new Error(`Set ${name} for interactive native acceptance.`);
  return value;
}

function environmentOptions() {
  return {
    evidenceRoot: required("OC_INTERACTIVE_EVIDENCE_ROOT"),
    descriptorPath: required("OC_PUBLIC_RELEASE_DESCRIPTOR"),
    publicationPath: required("OC_PUBLICATION_MANIFEST"),
    labConfigPath: process.env.OC_INTERACTIVE_LAB_CONFIG || path.join(os.homedir(), ".oc-interactive-lab.json"),
    expectedTarget: required("OC_PUBLIC_TARGET"),
    expectedSourceSha: required("OC_PUBLIC_CANDIDATE_SOURCE_SHA"),
    expectedRunId: required("OC_PUBLIC_CANDIDATE_RUN_ID"),
    expectedVersion: required("OC_PUBLIC_CANDIDATE_VERSION"),
    expectedOrigin: required("OC_PUBLIC_ORIGIN"),
  };
}

function contextPath(root) {
  return path.join(path.resolve(root), ".oc-interactive-context.json");
}

function readFinalizeContext(root) {
  const file = contextPath(root);
  const details = fs.lstatSync(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size > 0 && details.size <= 64 * 1024,
    "Interactive finalizer context is not an owned bounded file.");
  const options = JSON.parse(fs.readFileSync(file, "utf8"));
  assert.deepEqual(Object.keys(options).sort(), ["descriptorPath", "downloadRoot", "evidenceRoot", "expectedOrigin", "expectedRunId",
    "expectedSourceSha", "expectedTarget", "expectedVersion", "labConfigPath", "publicationPath"].sort(),
  "Interactive finalizer context contains unexpected fields.");
  assert.equal(path.resolve(root), options.evidenceRoot, "Interactive finalizer root differs from prepared context.");
  return { file, options };
}

async function waitForEvidence(options) {
  const seconds = Number(process.env.OC_INTERACTIVE_WAIT_SECONDS || "5400");
  assert(Number.isSafeInteger(seconds) && seconds >= 60 && seconds <= 7200,
    "OC_INTERACTIVE_WAIT_SECONDS must be an integer from 60 to 7200.");
  const deadline = Date.now() + seconds * 1000;
  let lastMessage = 0;
  let lastError = null;
  while (Date.now() < deadline) {
    if (fs.existsSync(path.join(options.evidenceRoot, "journey.complete"))) {
      try {
        return await validateInteractiveEvidence(options);
      } catch (error) {
        lastError = error;
      }
    }
    if (Date.now() - lastMessage >= 60_000) {
      console.log(`Waiting for finalized interactive evidence in ${options.evidenceRoot}`);
      lastMessage = Date.now();
    }
    await new Promise((resolve) => setTimeout(resolve, 5000));
  }
  throw new Error(`Interactive evidence did not validate before timeout${lastError ? `: ${lastError.message}` : "."}`);
}

async function main() {
  const mode = process.argv[2];
  assert(["prepare", "capture-download", "finalize", "validate", "wait"].includes(mode),
    "Usage: interactive-acceptance-evidence.cjs prepare|capture-download <evidence-root>|finalize <evidence-root>|validate|wait");
  if (mode === "capture-download") {
    assert.equal(process.argv.length, 4, "Capture-download requires exactly one prepared evidence root.");
    const { options } = readFinalizeContext(process.argv[3]);
    const captured = await captureInteractiveDownload(options);
    console.log(`Captured ${captured.downloadReceipt.filename} and ${captured.quarantineReceipt.mechanism} metadata.`);
    return;
  }
  if (mode === "finalize") {
    assert.equal(process.argv.length, 4, "Finalize requires exactly one prepared evidence root.");
    const { file, options } = readFinalizeContext(process.argv[3]);
    const journey = await finalizeInteractiveEvidence(options);
    fs.unlinkSync(file);
    console.log(`Finalized interactive ${journey.environment.target} evidence for ${journey.candidate.version}.`);
    return;
  }
  assert.equal(process.argv.length, 3, `${mode} accepts environment inputs only.`);
  const options = environmentOptions();
  if (mode === "prepare") {
    const prepared = await prepareInteractiveEvidence(options);
    const finalizerOptions = {
      ...options, evidenceRoot: prepared.root, downloadRoot: required("OC_INTERACTIVE_DOWNLOAD_DIR"),
    };
    fs.writeFileSync(contextPath(prepared.root), `${JSON.stringify(finalizerOptions, null, 2)}\n`, { flag: "wx", mode: 0o600 });
    console.log(`Prepared interactive evidence workspace: ${prepared.root}`);
    console.log(`Capture these exact files: ${prepared.required_files.join(", ")}`);
    console.log(`After the browser download run: node frontend/client/host/scripts/interactive-acceptance-evidence.cjs capture-download ${JSON.stringify(prepared.root)}`);
    console.log(`Edit journey.template.json, then run: node frontend/client/host/scripts/interactive-acceptance-evidence.cjs finalize ${JSON.stringify(prepared.root)}`);
    return;
  }
  if (mode === "validate") {
    const journey = await validateInteractiveEvidence(options);
    console.log(`PASS: interactive ${journey.environment.target} evidence is complete and candidate-bound.`);
    return;
  }
  const journey = await waitForEvidence(options);
  console.log(`PASS: interactive ${journey.environment.target} evidence arrived and is candidate-bound.`);
}

main().catch((error) => {
  console.error(`FAIL: interactive native evidence: ${error.message}`);
  process.exitCode = 1;
});
