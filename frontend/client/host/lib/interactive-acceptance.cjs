"use strict";

const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { spawnSync } = require("node:child_process");
const { pathToFileURL } = require("node:url");
const { digest, releaseDescriptorFile } = require("./public-acquisition.cjs");

const repository = path.resolve(__dirname, "..", "..", "..", "..");
const evidenceFiles = [
  ["homepage_screenshot", "homepage.png"],
  ["download_receipt", "download-receipt.json"],
  ["quarantine_receipt", "quarantine-receipt.json"],
  ["installer_screenshot", "installer.png"],
  ["security_result_screenshot", "security-result.png"],
  ["first_window_screenshot", "first-window.png"],
  ["relaunch_screenshot", "relaunch.png"],
  ["upgrade_screenshot", "upgrade.png"],
  ["uninstall_screenshot", "uninstall.png"],
  ["interaction_video", "journey.mp4"],
  ["automation_trace", "automation-trace.log"],
  ["system_security_log", "system-security.log"],
  ["cleanup_receipt", "cleanup-receipt.json"],
];
const screenshotKinds = new Set(evidenceFiles.filter(([, file]) => file.endsWith(".png")).map(([kind]) => kind));

function exactKeys(value, keys, label) {
  assert(value && typeof value === "object" && !Array.isArray(value), `${label} must be an object.`);
  assert.deepEqual(Object.keys(value).sort(), [...keys].sort(), `${label} contains unexpected or missing fields.`);
}

function boundedJson(file, label) {
  const details = fs.lstatSync(file);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size > 0 && details.size <= 1024 * 1024,
    `${label} must be one bounded owned regular file.`);
  return JSON.parse(fs.readFileSync(file, "utf8"));
}

function canonicalRoot(root, { create = false } = {}) {
  const requested = path.resolve(root);
  assert(path.isAbsolute(root) && !root.split(/[\\/]/).some((segment) => segment === "." || segment === ".."),
    "Interactive evidence root must be absolute and normalized.");
  if (create) {
    assert(!fs.existsSync(requested), "Interactive evidence root already exists; restore a clean lab snapshot or choose a new run.");
    const parent = path.dirname(requested);
    assert.equal(path.relative(parent, fs.realpathSync.native(parent)), "", "Interactive evidence parent cannot traverse a linked directory.");
    fs.mkdirSync(requested, { mode: 0o700 });
  }
  const details = fs.lstatSync(requested);
  assert(details.isDirectory() && !details.isSymbolicLink(), "Interactive evidence root must be an owned directory.");
  assert.equal(path.relative(requested, fs.realpathSync.native(requested)), "", "Interactive evidence root cannot be linked.");
  return requested;
}

function canonicalDownloadRoot(root) {
  const requested = path.resolve(root);
  assert(path.isAbsolute(root) && !root.split(/[\\/]/).some((segment) => segment === "." || segment === ".."),
    "Interactive browser download root must be absolute and normalized.");
  const details = fs.lstatSync(requested);
  assert(details.isDirectory() && !details.isSymbolicLink(), "Interactive browser download root must be an owned directory.");
  assert.equal(path.relative(requested, fs.realpathSync.native(requested)), "",
    "Interactive browser download root cannot traverse a linked directory.");
  return requested;
}

function nativeQuarantine(file, target, runtime = {}) {
  const expectedPlatform = target === "windows:x64" ? "win32" : "darwin";
  assert.equal(runtime.platform || process.platform, expectedPlatform,
    "Interactive quarantine must be captured on the matching native operating system.");
  const mechanism = target === "windows:x64" ? "zone-identifier" : "com.apple.quarantine";
  let details;
  if (runtime.readQuarantine) {
    details = runtime.readQuarantine(file, mechanism);
  } else if (expectedPlatform === "win32") {
    const result = spawnSync("powershell.exe", ["-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
      "$value = Get-Content -LiteralPath $env:OC_INTERACTIVE_DOWNLOAD_FILE -Stream Zone.Identifier -Raw -ErrorAction Stop; [Console]::Out.Write($value)"], {
      encoding: "utf8", env: { ...process.env, OC_INTERACTIVE_DOWNLOAD_FILE: file }, maxBuffer: 8192,
      shell: false, timeout: 30_000,
    });
    assert(!result.error && result.status === 0,
      `Windows browser download has no Zone.Identifier stream: ${(result.stderr || result.error?.message || "").trim()}`);
    details = result.stdout;
  } else {
    const result = spawnSync("/usr/bin/xattr", ["-p", "com.apple.quarantine", file], {
      encoding: "utf8", maxBuffer: 8192, shell: false, timeout: 30_000,
    });
    assert(!result.error && result.status === 0,
      `Mac browser download has no com.apple.quarantine attribute: ${(result.stderr || result.error?.message || "").trim()}`);
    details = result.stdout;
  }
  assert(typeof details === "string" && details.trim() && Buffer.byteLength(details) <= 8192,
    "Interactive quarantine metadata is empty or oversized.");
  const value = details.trim();
  if (expectedPlatform === "win32") {
    assert(/(?:^|\r?\n)ZoneId=3(?:\r?\n|$)/.test(value),
      "Windows browser download is missing Internet-zone Mark-of-the-Web (ZoneId=3).");
  }
  return { mechanism, details: value };
}

function labConfig(file, expectedTarget) {
  const canonical = releaseDescriptorFile(file);
  const config = boundedJson(canonical, "Interactive lab marker");
  exactKeys(config, ["schema", "target", "machine_id", "automation_version", "disposable", "profile_dedicated",
    "snapshot_restore_required", "ui_automation_authorized", "screen_recording_authorized"],
    "Interactive lab marker");
  assert.equal(config.schema, "oc.interactive-lab/1", "Unknown interactive lab marker schema.");
  assert.equal(config.target, expectedTarget, "Interactive lab marker target differs from the requested lane.");
  assert(typeof config.machine_id === "string" && /^[A-Za-z0-9._-]{3,100}$/.test(config.machine_id), "Interactive lab machine ID is invalid.");
  assert(typeof config.automation_version === "string" && config.automation_version.trim(), "Interactive lab automation version is empty.");
  for (const key of ["disposable", "profile_dedicated", "snapshot_restore_required", "ui_automation_authorized",
    "screen_recording_authorized"]) {
    assert.equal(config[key], true, `Interactive lab marker must set ${key}=true.`);
  }
  return config;
}

function normalizedOrigin(value) {
  const url = new URL(value);
  assert.equal(url.protocol, "https:", "Interactive journey origin must use HTTPS.");
  assert.equal(url.username, "");
  assert.equal(url.password, "");
  assert.equal(url.pathname, "/", "Interactive journey must start from an origin.");
  assert.equal(url.search, "");
  assert.equal(url.hash, "");
  return url.origin;
}

async function candidateContext(options) {
  const descriptorPath = releaseDescriptorFile(options.descriptorPath);
  const publicationPath = releaseDescriptorFile(options.publicationPath);
  const release = boundedJson(descriptorPath, "Interactive candidate descriptor");
  const contract = await import(pathToFileURL(path.join(repository, "official", "site", "src", "release-contract.js")));
  contract.validateReleaseDescriptor(release);
  assert.equal(release.version, options.expectedVersion, "Interactive candidate version differs from the requested version.");
  assert.equal(release.channel, "release-candidate", "Interactive acceptance requires a release-candidate descriptor.");
  const publication = boundedJson(publicationPath, "Interactive publication manifest");
  assert.equal(publication.schema, "oc.desktop-publication-candidate/1", "Unknown publication manifest schema.");
  assert.equal(publication.source_sha, options.expectedSourceSha, "Interactive publication source SHA changed.");
  assert.equal(publication.workflow_run_id, String(options.expectedRunId), "Interactive publication run ID changed.");
  assert.equal(publication.release?.version, release.version, "Interactive publication version differs from its descriptor.");
  const descriptorSha256 = digest(descriptorPath);
  assert.equal(publication.release?.descriptor_sha256, descriptorSha256, "Interactive descriptor digest differs from publication manifest.");
  const artifact = release.artifacts.find((item) => `${item.platform}:${item.arch}` === options.expectedTarget);
  assert(artifact, `Interactive descriptor has no ${options.expectedTarget} artifact.`);
  return {
    release, artifact, descriptorSha256, publication,
    origin: normalizedOrigin(options.expectedOrigin),
    lab: labConfig(options.labConfigPath, options.expectedTarget),
  };
}

async function captureInteractiveDownload(options, runtime = {}) {
  const context = await candidateContext(options);
  const root = canonicalRoot(options.evidenceRoot);
  assert(fs.existsSync(path.join(root, "journey.template.json")) && !fs.existsSync(path.join(root, "journey.json")),
    "Prepare an unfinished interactive evidence workspace before capturing the browser download.");
  const downloadRoot = canonicalDownloadRoot(options.downloadRoot);
  assert.deepEqual(fs.readdirSync(downloadRoot).sort(), [context.artifact.filename],
    "Interactive browser download directory must contain exactly the selected candidate artifact.");
  const file = path.join(downloadRoot, context.artifact.filename);
  const before = fs.lstatSync(file);
  assert(before.isFile() && !before.isSymbolicLink() && before.nlink === 1,
    "Interactive browser download is not an owned regular file.");
  assert.equal(fs.realpathSync.native(file), file, "Interactive browser download escaped its clean directory.");
  assert.equal(before.size, context.artifact.size, "Interactive browser download size differs from the sealed candidate.");
  assert.equal(digest(file), context.artifact.sha256, "Interactive browser download SHA-256 differs from the sealed candidate.");
  const quarantine = nativeQuarantine(file, options.expectedTarget, runtime);
  const after = fs.lstatSync(file);
  assert.equal(after.size, before.size, "Interactive browser download changed during receipt capture.");
  assert.equal(after.mtimeMs, before.mtimeMs, "Interactive browser download timestamp changed during receipt capture.");

  const downloadReceipt = {
    schema: "oc.public-acquisition/1", checked_at: new Date().toISOString(), origin: context.origin,
    page_url: `${context.origin}/`, target: options.expectedTarget, release: context.release.version,
    filename: context.artifact.filename, size: context.artifact.size, sha256: context.artifact.sha256,
    browser_downloaded: true, artifact_handoff: context.artifact.filename,
  };
  const quarantineReceipt = {
    schema: "oc.interactive-quarantine/1", target: options.expectedTarget, filename: context.artifact.filename,
    mechanism: quarantine.mechanism, present: true, details: quarantine.details,
  };
  assert(!fs.existsSync(path.join(root, "download-receipt.json"))
    && !fs.existsSync(path.join(root, "quarantine-receipt.json")),
  "Interactive browser download receipts already exist; restore the clean evidence workspace before retrying.");
  fs.writeFileSync(path.join(root, "download-receipt.json"), `${JSON.stringify(downloadReceipt, null, 2)}\n`,
    { flag: "wx", mode: 0o600 });
  fs.writeFileSync(path.join(root, "quarantine-receipt.json"), `${JSON.stringify(quarantineReceipt, null, 2)}\n`,
    { flag: "wx", mode: 0o600 });
  return { downloadReceipt, quarantineReceipt, file };
}

function evidenceEntry(root, kind, file) {
  const target = path.join(root, file);
  const details = fs.lstatSync(target);
  assert(details.isFile() && !details.isSymbolicLink() && details.nlink === 1 && details.size > 0,
    `Interactive evidence ${file} is not an owned regular file.`);
  assert.equal(path.relative(target, fs.realpathSync.native(target)), "", `Interactive evidence ${file} traverses a link.`);
  if (screenshotKinds.has(kind)) {
    assert(details.size >= 100, `Interactive screenshot ${file} is implausibly small.`);
    assert(fs.readFileSync(target).subarray(0, 8).equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10])),
      `Interactive screenshot ${file} is not PNG.`);
  }
  if (kind === "interaction_video") {
    assert(details.size >= 1024, "Interactive journey video is implausibly small.");
    const header = Buffer.alloc(12);
    const handle = fs.openSync(target, "r");
    try { fs.readSync(handle, header, 0, header.length, 0); } finally { fs.closeSync(handle); }
    assert.equal(header.subarray(4, 8).toString("ascii"), "ftyp", "Interactive journey video is not an MP4 container.");
  }
  return { kind, path: file, size: details.size, sha256: digest(target) };
}

function validateReceiptFiles(root, journey, context) {
  const download = boundedJson(path.join(root, "download-receipt.json"), "Interactive download receipt");
  assert.equal(download.schema, "oc.public-acquisition/1");
  assert(Number.isFinite(Date.parse(download.checked_at)), "Interactive download receipt has no valid timestamp.");
  assert.equal(download.origin, context.origin);
  assert.equal(new URL(download.page_url).origin, context.origin);
  assert.equal(download.target, journey.environment.target);
  assert.equal(download.release, context.release.version);
  assert.equal(download.filename, context.artifact.filename);
  assert.equal(download.size, context.artifact.size);
  assert.equal(download.sha256, context.artifact.sha256);
  assert.equal(download.browser_downloaded, true);
  assert.equal(download.artifact_handoff, context.artifact.filename);

  const quarantine = boundedJson(path.join(root, "quarantine-receipt.json"), "Interactive quarantine receipt");
  exactKeys(quarantine, ["schema", "target", "filename", "mechanism", "present", "details"], "Interactive quarantine receipt");
  assert.equal(quarantine.schema, "oc.interactive-quarantine/1");
  assert.equal(quarantine.target, journey.environment.target);
  assert.equal(quarantine.filename, context.artifact.filename);
  assert.equal(quarantine.mechanism, journey.environment.target === "windows:x64" ? "zone-identifier" : "com.apple.quarantine");
  assert.equal(quarantine.present, true);
  assert(typeof quarantine.details === "string" && quarantine.details.trim(), "Interactive quarantine details are empty.");

  const cleanup = boundedJson(path.join(root, "cleanup-receipt.json"), "Interactive cleanup receipt");
  exactKeys(cleanup, ["schema", "target", "app_removed", "process_stopped", "protocol_handler_removed",
    "product_data_preserved", "snapshot_restore_required"], "Interactive cleanup receipt");
  assert.equal(cleanup.schema, "oc.interactive-cleanup/1");
  assert.equal(cleanup.target, journey.environment.target);
  for (const key of ["app_removed", "process_stopped", "protocol_handler_removed", "product_data_preserved", "snapshot_restore_required"]) {
    assert.equal(cleanup[key], true, `Interactive cleanup did not prove ${key}.`);
  }
}

function validateJourney(journey, root, context, options) {
  exactKeys(journey, ["schema", "status", "observed_at", "origin", "candidate", "environment", "observations", "evidence", "operator"],
    "Interactive journey");
  assert.equal(journey.schema, "oc.interactive-native-acceptance/1");
  assert.equal(journey.status, "passed");
  assert(Number.isFinite(Date.parse(journey.observed_at)), "Interactive journey has no valid timestamp.");
  assert.equal(journey.origin, context.origin);

  exactKeys(journey.candidate, ["source_sha", "workflow_run_id", "version", "descriptor_sha256", "filename", "size", "sha256"],
    "Interactive candidate identity");
  assert.deepEqual(journey.candidate, {
    source_sha: options.expectedSourceSha,
    workflow_run_id: String(options.expectedRunId),
    version: options.expectedVersion,
    descriptor_sha256: context.descriptorSha256,
    filename: context.artifact.filename,
    size: context.artifact.size,
    sha256: context.artifact.sha256,
  });

  exactKeys(journey.environment, ["target", "os_name", "os_version", "architecture", "machine_id", "fresh_snapshot_id",
    "upgrade_snapshot_id", "browser", "browser_version", "automation", "automation_version", "interactive_session", "disposable",
    "clean_start", "profile_dedicated"], "Interactive environment");
  assert.equal(journey.environment.target, options.expectedTarget);
  assert.equal(journey.environment.machine_id, context.lab.machine_id);
  assert.equal(journey.environment.automation_version, context.lab.automation_version);
  for (const key of ["os_version", "browser_version", "fresh_snapshot_id", "upgrade_snapshot_id"]) {
    assert(typeof journey.environment[key] === "string" && journey.environment[key].trim(), `Interactive environment ${key} is empty.`);
  }
  assert.notEqual(journey.environment.fresh_snapshot_id, journey.environment.upgrade_snapshot_id,
    "Fresh-install and upgrade passes must use separately restored snapshots.");
  for (const key of ["interactive_session", "disposable", "clean_start", "profile_dedicated"]) {
    assert.equal(journey.environment[key], true, `Interactive environment must set ${key}=true.`);
  }
  if (options.expectedTarget === "windows:x64") {
    assert.equal(journey.environment.os_name, "Windows 11");
    assert.equal(journey.environment.architecture, "x64");
    assert.equal(journey.environment.browser, "Microsoft Edge");
    assert.equal(journey.environment.automation, "winapp-ui");
  } else {
    assert.equal(journey.environment.os_name, "macOS");
    assert.equal(journey.environment.architecture, options.expectedTarget.split(":")[1]);
    assert.equal(journey.environment.browser, "Safari");
    assert.equal(journey.environment.automation, "xcuiautomation");
  }

  exactKeys(journey.observations, ["homepage_without_login", "platform_choices_visible", "architecture_explicit", "same_origin_download",
    "quarantine_present", "global_security_unchanged", "visible_install_completed", "signer_identity", "security_result",
    "first_window_visible", "create_join_account_boundaries", "agent_install_not_claimed", "keyboard_navigation_passed",
    "screen_reader_smoke_passed", "relaunch_passed", "upgrade_from_version", "upgrade_passed", "uninstall_passed",
    "product_data_preserved", "human_copy_reviewed"], "Interactive observations");
  for (const [key, value] of Object.entries(journey.observations)) {
    if (!["signer_identity", "security_result", "upgrade_from_version"].includes(key)) {
      assert.equal(value, true, `Interactive observation did not pass: ${key}`);
    }
  }
  assert(typeof journey.observations.signer_identity === "string" && journey.observations.signer_identity.trim(),
    "Interactive signer identity is empty.");
  assert(["allowed-without-warning", "prompt-allowed"].includes(journey.observations.security_result),
    "Interactive OS security result did not allow the signed candidate.");
  assert(typeof journey.observations.upgrade_from_version === "string" && journey.observations.upgrade_from_version.trim()
    && journey.observations.upgrade_from_version !== options.expectedVersion, "Interactive upgrade baseline is missing or identical.");

  exactKeys(journey.operator, ["reviewer", "completed_at", "notes"], "Interactive operator record");
  assert(typeof journey.operator.reviewer === "string" && journey.operator.reviewer.trim(), "Interactive reviewer is empty.");
  assert(Number.isFinite(Date.parse(journey.operator.completed_at)), "Interactive completion time is invalid.");
  assert(typeof journey.operator.notes === "string", "Interactive operator notes must be a string.");

  const expectedEvidence = evidenceFiles.map(([kind, file]) => evidenceEntry(root, kind, file));
  assert.deepEqual(journey.evidence, expectedEvidence, "Interactive evidence file inventory or digest differs.");
  validateReceiptFiles(root, journey, context);
}

function template(context, options) {
  const [platform, architecture] = options.expectedTarget.split(":");
  return {
    schema: "oc.interactive-native-acceptance/1", status: "draft", observed_at: "",
    origin: context.origin,
    candidate: {
      source_sha: options.expectedSourceSha, workflow_run_id: String(options.expectedRunId), version: options.expectedVersion,
      descriptor_sha256: context.descriptorSha256, filename: context.artifact.filename, size: context.artifact.size,
      sha256: context.artifact.sha256,
    },
    environment: {
      target: options.expectedTarget, os_name: platform === "windows" ? "Windows 11" : "macOS", os_version: "",
      architecture, machine_id: context.lab.machine_id, fresh_snapshot_id: "", upgrade_snapshot_id: "",
      browser: platform === "windows" ? "Microsoft Edge" : "Safari", browser_version: "",
      automation: platform === "windows" ? "winapp-ui" : "xcuiautomation",
      automation_version: context.lab.automation_version, interactive_session: true,
      disposable: true, clean_start: true, profile_dedicated: true,
    },
    observations: {
      homepage_without_login: false, platform_choices_visible: false, architecture_explicit: false, same_origin_download: false,
      quarantine_present: false, global_security_unchanged: false, visible_install_completed: false, signer_identity: "",
      security_result: "", first_window_visible: false, create_join_account_boundaries: false, agent_install_not_claimed: false,
      keyboard_navigation_passed: false, screen_reader_smoke_passed: false, relaunch_passed: false,
      upgrade_from_version: "", upgrade_passed: false, uninstall_passed: false, product_data_preserved: false,
      human_copy_reviewed: false,
    },
    evidence: [], operator: { reviewer: "", completed_at: "", notes: "" },
  };
}

async function prepareInteractiveEvidence(options) {
  const context = await candidateContext(options);
  const root = canonicalRoot(options.evidenceRoot, { create: true });
  fs.writeFileSync(path.join(root, "journey.template.json"), `${JSON.stringify(template(context, options), null, 2)}\n`,
    { flag: "wx", mode: 0o600 });
  return { root, required_files: evidenceFiles.map(([, file]) => file), context };
}

async function finalizeInteractiveEvidence(options) {
  const context = await candidateContext(options);
  const root = canonicalRoot(options.evidenceRoot);
  const templatePath = path.join(root, "journey.template.json");
  assert(!fs.existsSync(path.join(root, "journey.json")) && !fs.existsSync(path.join(root, "journey.complete")),
    "Interactive evidence was already finalized.");
  const journey = boundedJson(templatePath, "Interactive journey template");
  journey.evidence = evidenceFiles.map(([kind, file]) => evidenceEntry(root, kind, file));
  validateJourney(journey, root, context, options);
  const finalPath = path.join(root, "journey.json");
  fs.writeFileSync(finalPath, `${JSON.stringify(journey, null, 2)}\n`, { flag: "wx", mode: 0o600 });
  fs.unlinkSync(templatePath);
  fs.writeFileSync(path.join(root, "journey.complete"), `${digest(finalPath)}\n`, { flag: "wx", mode: 0o600 });
  return journey;
}

async function validateInteractiveEvidence(options) {
  const context = await candidateContext(options);
  const root = canonicalRoot(options.evidenceRoot);
  const journeyPath = path.join(root, "journey.json");
  const journey = boundedJson(journeyPath, "Interactive journey");
  const completePath = path.join(root, "journey.complete");
  const completeDetails = fs.lstatSync(completePath);
  assert(completeDetails.isFile() && !completeDetails.isSymbolicLink() && completeDetails.nlink === 1
    && completeDetails.size > 0 && completeDetails.size <= 1024, "Interactive completion marker is not an owned bounded file.");
  const complete = fs.readFileSync(completePath, "utf8").trim();
  assert.equal(complete, digest(journeyPath), "Interactive completion marker differs from the final journey receipt.");
  const expectedFiles = ["journey.complete", "journey.json", ...evidenceFiles.map(([, file]) => file)].sort();
  assert.deepEqual(fs.readdirSync(root).sort(), expectedFiles, "Interactive evidence directory contains missing or unexpected files.");
  validateJourney(journey, root, context, options);
  return journey;
}

module.exports = {
  captureInteractiveDownload, evidenceFiles, finalizeInteractiveEvidence, prepareInteractiveEvidence,
  readInteractiveLabConfig: labConfig,
  validateInteractiveEvidence,
};
