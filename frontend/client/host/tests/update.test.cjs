"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createHash, generateKeyPairSync, sign } = require("node:crypto");
const { EventEmitter } = require("node:events");
const { createServer } = require("node:http");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const {
  SIGNATURE_SCHEMA, compareVersions, downloadArtifact, parseRelease,
  signatureMessage, verifyReleaseSignature,
} = require("../lib/update.cjs");
const {
  DesktopUpdater, lastUpdateResult, launchUpdateWorker, updateHandoff,
  windowsCommandPath, windowsPowerShellPath,
} = require("../lib/desktop-updater.cjs");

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

test("Windows updater launch pins the inbox system cmd and PowerShell instead of trusting PATH", () => {
  const expected = String.raw`C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe`;
  const command = String.raw`C:\Windows\System32\cmd.exe`;
  assert.equal(windowsPowerShellPath({ SystemRoot: String.raw`C:\Windows` },
    (file) => file === expected, "win32"), expected);
  assert.equal(windowsCommandPath({ SystemRoot: String.raw`C:\Windows` },
    (file) => file === command, "win32"), command);
  assert.throws(() => windowsPowerShellPath({ SystemRoot: "relative" }, () => true, "win32"), /系统目录无效/);
  assert.throws(() => windowsPowerShellPath({ SystemRoot: String.raw`C:\fake` }, () => false, "win32"), /不可用/);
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
  assert.equal(plan.file, "cmd.exe");
  assert.deepEqual(plan.args, ["/d", "/s", "/c", "launch-update.cmd"]);
  assert.equal(plan.launcherMayExit, true);
  const workerPlan = JSON.parse(fs.readFileSync(plan.planPath, "utf8"));
  assert.equal(workerPlan.schema, "oc.windows-client-update-plan/1");
  assert.equal(workerPlan.allow_unsigned_private_candidate, true);
  assert.equal(workerPlan.allow_unsigned_private_rollback, true);
  assert.equal(workerPlan.custom_state_root, false,
    "a normal update must resume in the existing %APPDATA% browser profile");
  assert.equal(workerPlan.expected_app_version, "0.4.7");
  assert.equal(workerPlan.expected_rollback_app_version, "0.4.6");
  assert.equal(workerPlan.expected_rollback_runtime_release, "0.4.6-44075f66935c");
  assert.equal(workerPlan.state_root, stateRoot);
  const rollback = workerPlan.rollback_installer;
  assert.equal(fs.readFileSync(rollback, "utf8"), "MZ-current-installer");
  const transaction = plan.cwd;
  assert.match(path.basename(transaction), /^0\.4\.6-to-0\.4\.7-[a-f0-9]{12}$/);
  assert.equal(path.dirname(rollback), transaction);
  assert.equal(fs.readFileSync(path.join(transaction, "apply-update.ps1"), "utf8"), "# fixture");
  assert.equal(workerPlan.handoff_path, plan.handoffPath);
  assert.equal(workerPlan.handoff_nonce, plan.handoffNonce);
  assert.equal(path.dirname(plan.handoffPath), transaction);
  assert.equal(path.dirname(plan.launchPath), transaction);
  assert.equal(path.dirname(plan.stdoutPath), transaction);
  assert.equal(path.dirname(plan.stderrPath), transaction);
  const launcher = fs.readFileSync(plan.launcherPath, "ascii");
  assert.match(launcher, /start "" \/b "powershell\.exe"/);
  assert.match(launcher, /-File "%~dp0apply-update\.ps1" -PlanPath "%~dp0update-plan\.json"/);

  updater.state.phase = "downloaded";
  const customPlan = await updater.installPlan({
    resourcesPath: resources, installDirectory: installed, stateRoot, executablePath: executable,
    parentPid: 123, receiptPath: path.join(userData, "updates", "last-update.json"), customStateRoot: true,
  });
  assert.equal(JSON.parse(fs.readFileSync(customPlan.planPath, "utf8")).custom_state_root, true,
    "an explicitly isolated installation must keep using its custom browser profile");

  fs.appendFileSync(currentInstaller, "changed");
  await assert.rejects(updater.installPlan({
    resourcesPath: resources, installDirectory: installed, stateRoot, executablePath: executable,
    parentPid: 123, receiptPath: path.join(userData, "updates", "last-update.json"),
  }), /发生变化/);
  assert.equal(updater.status().phase, "error");
});

test("the Client stays up until the independent Windows worker proves its launcher and worker identities", async (context) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-update-handoff-"));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const plan = {
    file: "cmd.exe", args: ["fixture"], cwd: root, launcherMayExit: true,
    handoffPath: path.join(root, "handoff.json"), handoffNonce: "a".repeat(64),
    launchPath: path.join(root, "launch.json"),
    stdoutPath: path.join(root, "stdout.log"), stderrPath: path.join(root, "stderr.log"),
  };
  let options;
  let unref = false;
  const child = new EventEmitter();
  Object.assign(child, {
    pid: 4321, exitCode: null, signalCode: null, killed: false,
    unref() { unref = true; },
    kill() { this.killed = true; },
  });
  const spawnProcess = (_file, _args, value) => {
    options = value;
    process.nextTick(() => child.emit("spawn"));
    setTimeout(() => { child.exitCode = 0; }, 5);
    setTimeout(() => fs.writeFileSync(plan.handoffPath, JSON.stringify({
      schema: "oc.windows-update-handoff/2", nonce: plan.handoffNonce,
      launcher_pid: 9999, pid: 7001, observed_at: "2026-11-24T04:00:00Z",
    })), 10);
    setTimeout(() => { child.exitCode = 0; }, 40);
    setTimeout(() => fs.writeFileSync(plan.handoffPath, JSON.stringify({
      schema: "oc.windows-update-handoff/2", nonce: plan.handoffNonce,
      launcher_pid: 4321, pid: 7002, observed_at: "2026-11-24T04:00:01Z",
    })), 150);
    return child;
  };
  assert.equal(await launchUpdateWorker(plan, { spawnProcess, timeoutMs: 500 }), child);
  const launch = JSON.parse(fs.readFileSync(plan.launchPath, "utf8"));
  assert.equal(launch.schema, "oc.windows-update-launch/1");
  assert.equal(launch.nonce, plan.handoffNonce);
  assert.equal(launch.pid, child.pid);
  assert.equal(launch.argument_count, 1);
  assert.deepEqual(options.stdio.slice(0, 1), ["ignore"]);
  assert.equal(options.cwd, root);
  assert.equal(options.detached, false);
  assert.equal(options.windowsHide, true);
  assert.equal(unref, true);
  assert.equal(child.killed, false);
  assert.equal(updateHandoff(plan.handoffPath, plan.handoffNonce, child.pid).pid, 7002);
  assert.equal(updateHandoff(plan.handoffPath, plan.handoffNonce, 9999), null,
    "a handoff from a worker not linked to the launched bootstrap must be rejected");
  assert.equal(updateHandoff(plan.handoffPath, "b".repeat(64)), null,
    "a stale or forged handoff must never make the Client exit");
});

test("Windows starts a real PowerShell update worker and inherits its evidence files",
  { skip: process.platform !== "win32" }, async (context) => {
    const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-update-native-handoff-"));
    context.after(() => fs.rmSync(root, { recursive: true, force: true }));
    const nonce = "d".repeat(64);
    const script = path.join(root, "handoff-probe.ps1");
    const launcherPath = path.join(root, "launch-update.cmd");
    const workerPlanPath = path.join(root, "update-plan.json");
    const handoffPath = path.join(root, "handoff.json");
    const stdoutPath = path.join(root, "stdout.log");
    const stderrPath = path.join(root, "stderr.log");
    const launchPath = path.join(root, "launch.json");
    fs.writeFileSync(script, String.raw`param([Parameter(Mandatory = $true)] [string] $PlanPath)
$plan = Get-Content -LiteralPath $PlanPath -Raw | ConvertFrom-Json
$deadline = (Get-Date).AddSeconds(10)
do {
  if (Test-Path -LiteralPath $plan.launch_path -PathType Leaf) { break }
  Start-Sleep -Milliseconds 50
} while ((Get-Date) -lt $deadline)
$launch = Get-Content -LiteralPath $plan.launch_path -Raw | ConvertFrom-Json
$value = [ordered]@{
  schema = 'oc.windows-update-handoff/2'
  nonce = $plan.handoff_nonce
  launcher_pid = [int]$launch.pid
  pid = $PID
  observed_at = (Get-Date).ToUniversalTime().ToString('o')
}
[IO.File]::WriteAllText($plan.handoff_path, (($value | ConvertTo-Json -Compress) + [Environment]::NewLine))
Start-Sleep -Milliseconds 500
[Console]::Out.WriteLine('native-worker-stdout')
[Console]::Error.WriteLine('native-worker-stderr')
exit 0
`, { encoding: "ascii" });
    fs.writeFileSync(workerPlanPath, `${JSON.stringify({
      launch_path: launchPath, handoff_path: handoffPath, handoff_nonce: nonce,
    })}\n`, { encoding: "ascii" });
    fs.writeFileSync(launcherPath,
      `@echo off\r\nstart "" /b "${windowsPowerShellPath()}" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0handoff-probe.ps1" -PlanPath "%~dp0update-plan.json"\r\nexit /b %errorlevel%\r\n`,
      { encoding: "ascii" });
    const plan = {
      file: windowsCommandPath(), args: ["/d", "/s", "/c", "launch-update.cmd"],
      cwd: root, launcherMayExit: true,
      handoffPath, handoffNonce: nonce, launchPath, stdoutPath, stderrPath,
    };
    const child = await launchUpdateWorker(plan, { timeoutMs: 10_000 });
    const deadline = Date.now() + 10_000;
    while (Date.now() < deadline && !fs.readFileSync(stdoutPath, "utf8").includes("native-worker-stdout")) {
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    const handoff = updateHandoff(handoffPath, nonce, child.pid);
    assert.equal(handoff?.launcher_pid, child.pid);
    assert(Number.isInteger(handoff?.pid) && handoff.pid > 0);
    assert.equal(JSON.parse(fs.readFileSync(launchPath, "utf8")).pid, child.pid);
    assert.match(fs.readFileSync(stdoutPath, "utf8"), /native-worker-stdout/);
    assert.match(fs.readFileSync(stderrPath, "utf8"), /native-worker-stderr/);
  });

test("the existing Mac transaction keeps its worker launch contract without a Windows handoff", async () => {
  let options;
  let unref = false;
  const child = new EventEmitter();
  Object.assign(child, { pid: 2468, exitCode: null, unref() { unref = true; } });
  const spawnProcess = (_file, _args, value) => {
    options = value;
    process.nextTick(() => child.emit("spawn"));
    return child;
  };
  const result = await launchUpdateWorker({ file: "/bin/sh", args: ["apply-update.sh"] }, { spawnProcess });
  assert.equal(result, child);
  assert.deepEqual(options, { detached: true, windowsHide: true, stdio: "ignore" });
  assert.equal(unref, true);
});

test("a worker that exits before handoff leaves the old Client in control", async (context) => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-update-no-handoff-"));
  context.after(() => fs.rmSync(root, { recursive: true, force: true }));
  const plan = {
    file: "powershell.exe", args: ["fixture"],
    handoffPath: path.join(root, "handoff.json"), handoffNonce: "c".repeat(64),
    stdoutPath: path.join(root, "stdout.log"), stderrPath: path.join(root, "stderr.log"),
  };
  const child = new EventEmitter();
  Object.assign(child, {
    pid: 7654, exitCode: null, signalCode: null, killed: false, unref() { throw new Error("must not unref"); },
    kill() { this.killed = true; },
  });
  const spawnProcess = () => {
    process.nextTick(() => child.emit("spawn"));
    setTimeout(() => { child.exitCode = 7; }, 10);
    return child;
  };
  await assert.rejects(launchUpdateWorker(plan, { spawnProcess, timeoutMs: 500 }), /代码 7/);
  assert.equal(child.killed, false, "an already exited worker needs no termination");
  assert.equal(fs.existsSync(plan.handoffPath), false);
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
