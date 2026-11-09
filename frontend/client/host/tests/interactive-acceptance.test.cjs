"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  captureInteractiveDownload, evidenceFiles, finalizeInteractiveEvidence, prepareInteractiveEvidence,
  validateInteractiveEvidence,
} = require("../lib/interactive-acceptance.cjs");

function sha(value) {
  return createHash("sha256").update(value).digest("hex");
}

function candidateFixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-interactive-contract-"));
  const version = "1.2.3-rc.1";
  const artifactBytes = [Buffer.alloc(1000, 1), Buffer.alloc(1001, 2), Buffer.alloc(1002, 3)];
  const artifacts = [
    ["windows", "x64", `OC-${version}-win-x64.exe`, "application/vnd.microsoft.portable-executable", "authenticode"],
    ["macos", "arm64", `OC-${version}-mac-arm64.zip`, "application/zip", "developer-id-notarized"],
    ["macos", "x64", `OC-${version}-mac-x64.zip`, "application/zip", "developer-id-notarized"],
  ].map(([platform, arch, filename, contentType, signing], index) => ({
    platform, arch, filename, size: artifactBytes[index].length, sha256: sha(artifactBytes[index]), contentType, signing,
  }));
  const release = { schemaVersion: 1, product: "OC", version, channel: "release-candidate", label: "RELEASE CANDIDATE",
    releaseNotes: ["Interactive fixture."], artifacts };
  const descriptorPath = path.join(root, "release.json");
  fs.writeFileSync(descriptorPath, `${JSON.stringify(release)}\n`);
  const sourceSha = "a".repeat(40);
  const runId = "123456";
  const publicationPath = path.join(root, "publication.json");
  fs.writeFileSync(publicationPath, JSON.stringify({
    schema: "oc.desktop-publication-candidate/1", source_sha: sourceSha, workflow_run_id: runId,
    release: { version, descriptor_sha256: sha(fs.readFileSync(descriptorPath)) },
  }));
  const labConfigPath = path.join(root, "lab.json");
  fs.writeFileSync(labConfigPath, JSON.stringify({
    schema: "oc.interactive-lab/1", target: "windows:x64", machine_id: "win11-lab-01", automation_version: "winapp-ui-0.2",
    disposable: true, profile_dedicated: true, snapshot_restore_required: true, ui_automation_authorized: true,
    screen_recording_authorized: true,
  }));
  return {
    root, release, artifactBytes, descriptorPath, publicationPath, labConfigPath,
    options: {
      evidenceRoot: path.join(root, "evidence"), descriptorPath, publicationPath, labConfigPath,
      expectedTarget: "windows:x64", expectedSourceSha: sourceSha, expectedRunId: runId,
      expectedVersion: version, expectedOrigin: "https://candidate.example.test/",
    },
  };
}

function writePng(file) {
  const bytes = Buffer.alloc(128);
  Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]).copy(bytes);
  fs.writeFileSync(file, bytes);
}

function completeEvidence(fixture) {
  const root = fixture.options.evidenceRoot;
  for (const [, file] of evidenceFiles) {
    const target = path.join(root, file);
    if (file.endsWith(".png")) writePng(target);
    else if (file === "journey.mp4") {
      const bytes = Buffer.alloc(1024);
      bytes.writeUInt32BE(24, 0);
      bytes.write("ftyp", 4, "ascii");
      fs.writeFileSync(target, bytes);
    } else if (file.endsWith(".log")) fs.writeFileSync(target, `${file} fixture\n`);
  }
  const artifact = fixture.release.artifacts[0];
  if (!fs.existsSync(path.join(root, "download-receipt.json"))) {
    fs.writeFileSync(path.join(root, "download-receipt.json"), JSON.stringify({
      schema: "oc.public-acquisition/1", checked_at: "2026-11-07T12:00:00.000Z",
      origin: "https://candidate.example.test", page_url: "https://candidate.example.test/", target: "windows:x64",
      release: fixture.release.version, filename: artifact.filename, size: artifact.size, sha256: artifact.sha256,
      browser_downloaded: true, artifact_handoff: artifact.filename,
    }));
  }
  if (!fs.existsSync(path.join(root, "quarantine-receipt.json"))) {
    fs.writeFileSync(path.join(root, "quarantine-receipt.json"), JSON.stringify({
      schema: "oc.interactive-quarantine/1", target: "windows:x64", filename: artifact.filename,
      mechanism: "zone-identifier", present: true, details: "ZoneId=3",
    }));
  }
  fs.writeFileSync(path.join(root, "cleanup-receipt.json"), JSON.stringify({
    schema: "oc.interactive-cleanup/1", target: "windows:x64", app_removed: true, process_stopped: true,
    protocol_handler_removed: true, product_data_preserved: true, snapshot_restore_required: true,
  }));
  const templatePath = path.join(root, "journey.template.json");
  const journey = JSON.parse(fs.readFileSync(templatePath, "utf8"));
  journey.status = "passed";
  journey.observed_at = "2026-11-07T12:30:00.000Z";
  Object.assign(journey.environment, {
    os_version: "11 24H2", fresh_snapshot_id: "fresh-001", upgrade_snapshot_id: "upgrade-001",
    browser_version: "Edge 142.0",
  });
  for (const key of Object.keys(journey.observations)) {
    if (typeof journey.observations[key] === "boolean") journey.observations[key] = true;
  }
  Object.assign(journey.observations, {
    signer_identity: "CN=One Creator", security_result: "prompt-allowed", upgrade_from_version: "1.2.2",
  });
  journey.operator = { reviewer: "release-reviewer", completed_at: "2026-11-07T12:45:00.000Z", notes: "Fixture pass." };
  fs.writeFileSync(templatePath, `${JSON.stringify(journey, null, 2)}\n`);
}

test("interactive browser bytes, quarantine and evidence are candidate-bound and independently reverifiable", async (t) => {
  const fixture = candidateFixture();
  t.after(() => fs.rmSync(fixture.root, { recursive: true, force: true }));
  const prepared = await prepareInteractiveEvidence(fixture.options);
  assert.equal(prepared.required_files.length, 13);
  const downloadRoot = path.join(fixture.root, "download");
  fs.mkdirSync(downloadRoot);
  const artifact = fixture.release.artifacts[0];
  fs.writeFileSync(path.join(downloadRoot, artifact.filename), Buffer.alloc(artifact.size, 9));
  await assert.rejects(() => captureInteractiveDownload({ ...fixture.options, downloadRoot }, {
    platform: "win32", readQuarantine: () => "[ZoneTransfer]\r\nZoneId=3\r\n",
  }), /SHA-256/);
  fs.writeFileSync(path.join(downloadRoot, artifact.filename), fixture.artifactBytes[0]);
  await assert.rejects(() => captureInteractiveDownload({ ...fixture.options, downloadRoot }, {
    platform: "win32", readQuarantine: () => "[ZoneTransfer]\r\nZoneId=2\r\n",
  }), /ZoneId=3/);
  const captured = await captureInteractiveDownload({ ...fixture.options, downloadRoot }, {
    platform: "win32", readQuarantine: () => "[ZoneTransfer]\r\nZoneId=3\r\n",
  });
  assert.equal(captured.downloadReceipt.sha256, artifact.sha256);
  assert.equal(captured.quarantineReceipt.mechanism, "zone-identifier");
  completeEvidence(fixture);
  const finalized = await finalizeInteractiveEvidence(fixture.options);
  assert.equal(finalized.status, "passed");
  assert.equal(finalized.candidate.workflow_run_id, fixture.options.expectedRunId);
  const verified = await validateInteractiveEvidence(fixture.options);
  assert.equal(verified.environment.machine_id, "win11-lab-01");
});

test("interactive evidence rejects mutation, wrong candidate and incomplete human claims", async (t) => {
  const mutated = candidateFixture();
  const incomplete = candidateFixture();
  t.after(() => {
    fs.rmSync(mutated.root, { recursive: true, force: true });
    fs.rmSync(incomplete.root, { recursive: true, force: true });
  });
  await prepareInteractiveEvidence(mutated.options);
  completeEvidence(mutated);
  await finalizeInteractiveEvidence(mutated.options);
  fs.appendFileSync(path.join(mutated.options.evidenceRoot, "automation-trace.log"), "changed");
  await assert.rejects(() => validateInteractiveEvidence(mutated.options), /inventory or digest/);
  await assert.rejects(() => validateInteractiveEvidence({ ...mutated.options, expectedRunId: "999" }), /run ID/);

  await prepareInteractiveEvidence(incomplete.options);
  completeEvidence(incomplete);
  const templatePath = path.join(incomplete.options.evidenceRoot, "journey.template.json");
  const journey = JSON.parse(fs.readFileSync(templatePath, "utf8"));
  journey.observations.keyboard_navigation_passed = false;
  fs.writeFileSync(templatePath, JSON.stringify(journey));
  await assert.rejects(() => finalizeInteractiveEvidence(incomplete.options), /keyboard_navigation_passed/);
});

test("interactive workflow targets three protected human-visible native labs", () => {
  const workflow = fs.readFileSync(path.join(__dirname, "..", "..", "..", "..", ".github", "workflows",
    "interactive-native-acceptance.yml"), "utf8");
  assert.match(workflow, /environment: oc-desktop-interactive/);
  assert.match(workflow, /\["self-hosted","oc-ui","windows-11","x64"\]/);
  assert.match(workflow, /\["self-hosted","oc-ui","macos","x64"\]/);
  assert.match(workflow, /\["self-hosted","oc-ui","macos","arm64"\]/);
  assert.match(workflow, /check-interactive-lab\.cjs/);
  assert.match(workflow, /interactive-acceptance-evidence\.cjs prepare/);
  assert.match(workflow, /interactive-acceptance-evidence\.cjs wait/);
  assert.match(workflow, /RESET REQUIRED/);
  assert.match(workflow, /getWorkflowRun/);
  assert.match(workflow, /check-public-native-evidence\.cjs/);
  assert.match(workflow, /OC_PUBLIC_RELEASE_DESCRIPTOR: \$\{\{ github\.workspace \}\}\/candidate\/downloads\/release\.json/);
  assert.match(workflow, /stagingOrigin/);
  assert.doesNotMatch(workflow, /runner\.temp/,
    "Job-level interactive paths must use a context accepted before runner allocation.");
});
