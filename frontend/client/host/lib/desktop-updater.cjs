"use strict";

const { execFile, spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { setTimeout: delay } = require("node:timers/promises");
const { promisify } = require("node:util");
const {
  UpdateError, downloadArtifact, fetchRelease, fileSha256,
} = require("./update.cjs");

const execFileAsync = promisify(execFile);

function windowsInboxExecutable(filename, environment = process.env,
  regularFile = ownedRegularFile, platform = process.platform) {
  if (platform !== "win32") return filename;
  const root = environment.SystemRoot || environment.WINDIR;
  if (typeof root !== "string" || !/^[A-Za-z]:[\\/]/.test(root)) {
    throw new UpdateError("windows_launcher_unavailable", "Windows 系统目录无效，无法安全启动更新。");
  }
  const executable = filename === "powershell.exe"
    ? path.win32.join(root, "System32", "WindowsPowerShell", "v1.0", filename)
    : path.win32.join(root, "System32", filename);
  if (/[\r\n"%&|<>()^!]/.test(executable) || !regularFile(executable)) {
    throw new UpdateError("windows_launcher_unavailable", `Windows 系统 ${filename} 不可用，无法安全启动更新。`);
  }
  return executable;
}

function windowsPowerShellPath(environment = process.env, regularFile = ownedRegularFile, platform = process.platform) {
  return windowsInboxExecutable("powershell.exe", environment, regularFile, platform);
}

function windowsCommandPath(environment = process.env, regularFile = ownedRegularFile, platform = process.platform) {
  return windowsInboxExecutable("cmd.exe", environment, regularFile, platform);
}

function publicState(state) {
  const { artifact: _artifact, downloadedPath: _downloadedPath, ...visible } = state;
  return Object.freeze({ ...visible });
}

async function windowsSignature(filename) {
  const escaped = filename.replaceAll("'", "''");
  const command = "$module=Join-Path $PSHOME 'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'; "
    + `Import-Module -Name $module -ErrorAction Stop; (Get-AuthenticodeSignature -LiteralPath '${escaped}').Status.ToString()`;
  const { stdout } = await execFileAsync(windowsPowerShellPath(), ["-NoProfile", "-NonInteractive", "-Command", command], {
    windowsHide: true, timeout: 30_000, maxBuffer: 16_384,
  });
  return stdout.trim();
}

async function windowsProductVersion(filename) {
  const escaped = filename.replaceAll("'", "''");
  const command = `(Get-Item -LiteralPath '${escaped}').VersionInfo.ProductVersion`;
  const { stdout } = await execFileAsync(windowsPowerShellPath(), ["-NoProfile", "-NonInteractive", "-Command", command], {
    windowsHide: true, timeout: 30_000, maxBuffer: 16_384,
  });
  return stdout.trim();
}

function exactKeys(value, expected) {
  return value && typeof value === "object" && !Array.isArray(value)
    && JSON.stringify(Object.keys(value).sort()) === JSON.stringify([...expected].sort());
}

function sameVersion(productVersion, expected) {
  return productVersion === expected || productVersion.startsWith(`${expected}.`);
}

function ownedRegularFile(filename) {
  try {
    const details = fs.lstatSync(filename);
    return details.isFile() && !details.isSymbolicLink();
  } catch { return false; }
}

function updateHandoff(filename, nonce, launcherPid = null) {
  try {
    if (!ownedRegularFile(filename)) return null;
    const value = JSON.parse(fs.readFileSync(filename, "utf8"));
    if (!exactKeys(value, ["schema", "nonce", "launcher_pid", "pid", "observed_at"])
        || value.schema !== "oc.windows-update-handoff/2" || value.nonce !== nonce
        || !Number.isInteger(value.launcher_pid) || value.launcher_pid < 1
        || (Number.isInteger(launcherPid) && value.launcher_pid !== launcherPid)
        || !Number.isInteger(value.pid) || value.pid < 1
        || typeof value.observed_at !== "string" || !Number.isFinite(Date.parse(value.observed_at))) return null;
    return value;
  } catch { return null; }
}

function writeLaunchEvidence(plan, child) {
  if (!plan.launchPath) return;
  const value = {
    schema: "oc.windows-update-launch/1", nonce: plan.handoffNonce, pid: child.pid,
    observed_at: new Date().toISOString(), executable: plan.file,
    argument_count: Array.isArray(plan.args) ? plan.args.length : 0,
  };
  const temporary = `${plan.launchPath}.partial-${process.pid}`;
  try {
    fs.writeFileSync(temporary, `${JSON.stringify(value)}\n`, { encoding: "utf8", mode: 0o600 });
    fs.rmSync(plan.launchPath, { force: true });
    fs.renameSync(temporary, plan.launchPath);
  } finally { fs.rmSync(temporary, { force: true }); }
}

async function waitForUpdateHandoff(plan, child, { timeoutMs = 60_000, intervalMs = 100 } = {}) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() <= deadline) {
    const handoff = updateHandoff(plan.handoffPath, plan.handoffNonce, child.pid);
    if (handoff) return handoff;
    if (child.signalCode != null || (child.exitCode != null
        && !(plan.launcherMayExit === true && child.exitCode === 0))) {
      throw new UpdateError("updater_handoff_failed",
        `更新程序在接管前退出（代码 ${child.exitCode ?? child.signalCode}）。旧版 OC 仍在运行；诊断记录已保存在更新事务中。`);
    }
    await delay(intervalMs);
  }
  throw new UpdateError("updater_handoff_timeout",
    "更新程序未能确认接管。旧版 OC 仍在运行；诊断记录已保存在更新事务中。");
}

async function launchUpdateWorker(plan, { spawnProcess = spawn, timeoutMs = 60_000 } = {}) {
  // macOS already copies its worker outside OC.app and owns a separate
  // transactional swap contract. Keep that established launch path until the
  // Mac lane adopts the same explicit handoff protocol as Windows.
  if (!plan.handoffPath) {
    const child = spawnProcess(plan.file, plan.args, {
      detached: true, windowsHide: true, stdio: "ignore",
    });
    await new Promise((resolve, reject) => {
      child.once("spawn", resolve);
      child.once("error", reject);
    });
    child.unref();
    return child;
  }
  let stdout;
  let stderr;
  let child;
  try {
    stdout = fs.openSync(plan.stdoutPath, "a", 0o600);
    stderr = fs.openSync(plan.stderrPath, "a", 0o600);
    // Node 24 detached PowerShell can exit 0 without executing -File on
    // current Windows 11, while an attached PowerShell dies with OC.exe. The
    // attached cmd launcher uses `start /b` to create the independent worker.
    child = spawnProcess(plan.file, plan.args, {
      cwd: plan.cwd, detached: false, windowsHide: true, stdio: ["ignore", stdout, stderr],
    });
    await new Promise((resolve, reject) => {
      child.once("spawn", resolve);
      child.once("error", reject);
    });
    writeLaunchEvidence(plan, child);
  } catch (error) {
    if (child?.exitCode === null && !child.killed) child.kill();
    throw error;
  } finally {
    if (stdout !== undefined) fs.closeSync(stdout);
    if (stderr !== undefined) fs.closeSync(stderr);
  }
  try {
    await waitForUpdateHandoff(plan, child, { timeoutMs });
  } catch (error) {
    if (child.exitCode === null && !child.killed) child.kill();
    throw error;
  }
  child.unref();
  return child;
}

function lastUpdateResult(userData, schema = "oc.windows-client-update/2") {
  const filename = path.join(userData, "updates", "last-update.json");
  try {
    if (!ownedRegularFile(filename)) return null;
    const value = JSON.parse(fs.readFileSync(filename, "utf8"));
    if (!exactKeys(value, ["schema", "observed_at", "status", "candidate", "rollback",
      "preserved", "health", "failure"])
        || value.schema !== schema
        || !["started", "accepted", "rolled-back", "interrupted", "rollback-failed", "failed"].includes(value.status)
        // Only the macOS script can be interrupted mid-swap and say so; Windows never writes this status.
        || (value.status === "interrupted" && schema === "oc.windows-client-update/2")
        || typeof value.observed_at !== "string" || !Number.isFinite(Date.parse(value.observed_at))
        || !value.candidate || !value.rollback
        || !/^\d+\.\d+\.\d+$/.test(value.candidate.app_version)
        || !/^\d+\.\d+\.\d+$/.test(value.rollback.app_version)
        || !(value.failure === null || typeof value.failure === "string" && value.failure.length <= 2000)) return null;
    const healthy = value.health?.ok === true || value.health?.phase === "ready";
    if (["accepted", "rolled-back"].includes(value.status)
        && (value.preserved?.ok !== true || !healthy)) return null;
    return Object.freeze({
      status: value.status, observedAt: value.observed_at,
      candidateVersion: value.candidate.app_version, rollbackVersion: value.rollback.app_version,
      failure: value.failure,
    });
  } catch { return null; }
}

class DesktopUpdater {
  constructor({ fetcher, currentVersion, userData, platform = process.platform, arch = process.arch,
    packaged = false, resourcesPath = null, executablePath = null,
    verifySignature = windowsSignature, inspectVersion = windowsProductVersion, onChange = () => {} }) {
    this.fetcher = fetcher;
    this.currentVersion = currentVersion;
    this.userData = userData;
    this.platform = platform;
    this.arch = arch;
    this.packaged = packaged;
    this.resourcesPath = resourcesPath;
    this.executablePath = executablePath;
    this.verifySignature = verifySignature;
    this.inspectVersion = inspectVersion;
    this.powershellPath = windowsPowerShellPath(process.env, ownedRegularFile,
      platform === "win32" && process.platform === "win32" ? "win32" : process.platform);
    this.commandPath = windowsCommandPath(process.env, ownedRegularFile,
      platform === "win32" && process.platform === "win32" ? "win32" : process.platform);
    this.onChange = onChange;
    this.busy = false;
    this.state = {
      phase: platform === "win32" && arch === "x64" ? "idle" : "unsupported",
      currentVersion, availableVersion: null, channel: null, releaseNotes: [], progress: 0,
      rollbackReady: false, rollbackIssue: null, error: null,
      lastUpdate: lastUpdateResult(userData),
    };
  }

  status() { return publicState(this.state); }

  set(changes) {
    this.state = { ...this.state, ...changes };
    this.onChange(this.status());
    return this.status();
  }

  async exclusive(action) {
    if (this.busy) throw new UpdateError("update_busy", "另一项更新操作仍在进行。");
    this.busy = true;
    try { return await action(); } finally { this.busy = false; }
  }

  async check() {
    return this.exclusive(() => this.checkInternal());
  }

  async checkInternal() {
    if (this.platform !== "win32" || this.arch !== "x64") return this.status();
    this.set({ phase: "checking", progress: 0, error: null });
    try {
      const found = await fetchRelease(this.fetcher, {
        currentVersion: this.currentVersion, platform: this.platform, arch: this.arch,
      });
      let rollback = this.readBaseline();
      if (!found.updateAvailable) rollback = await this.pinCurrentInstaller(found);
      return this.set({
        phase: found.updateAvailable ? "available" : "up-to-date",
        availableVersion: found.release.version, channel: found.release.channel,
        releaseNotes: found.release.releaseNotes, artifact: found.artifact,
        downloadedPath: null,
        rollbackReady: rollback.ready, rollbackIssue: rollback.issue,
      });
    } catch (error) {
      this.set({ phase: "error", error: error instanceof Error ? error.message : "检查更新失败。" });
      throw error;
    }
  }

  baselinePaths() {
    const directory = path.join(this.userData, "updates", "installed");
    const filename = `OC-${this.currentVersion}-win-x64.exe`;
    return { directory, filename, installer: path.join(directory, filename),
      descriptor: path.join(directory, `${filename}.json`) };
  }

  installedRuntime() {
    if (!this.resourcesPath) throw new UpdateError("rollback_unavailable", "当前安装缺少运行时位置，不能建立回滚基线。");
    let manifest;
    try { manifest = JSON.parse(fs.readFileSync(path.join(this.resourcesPath, "runtime", "runtime.json"), "utf8")); }
    catch { throw new UpdateError("rollback_unavailable", "当前安装的运行时清单不可读，不能安全升级。"); }
    if (!manifest || manifest.schema !== "contextoctopus.native-bundle/1"
        || typeof manifest.release_id !== "string" || !/^[0-9A-Za-z][0-9A-Za-z.-]{2,119}$/.test(manifest.release_id)) {
      throw new UpdateError("rollback_unavailable", "当前安装的运行时身份无效，不能安全升级。");
    }
    return manifest.release_id;
  }

  readBaseline() {
    const files = this.baselinePaths();
    try {
      if (!ownedRegularFile(files.installer) || !ownedRegularFile(files.descriptor)) {
        return { ready: false, issue: "当前版本尚未建立回滚基线；请先验证当前官网版本。" };
      }
      const value = JSON.parse(fs.readFileSync(files.descriptor, "utf8"));
      if (!exactKeys(value, ["schema", "app_version", "runtime_release", "installer", "sha256",
        "authenticode", "release_manifest_sha256"])
          || value.schema !== "oc.windows-update-baseline/1" || value.app_version !== this.currentVersion
          || value.installer !== files.filename || !/^[a-f0-9]{64}$/.test(value.sha256)
          || !["Valid", "NotSigned"].includes(value.authenticode)
          || !/^[a-f0-9]{64}$/.test(value.release_manifest_sha256)) {
        return { ready: false, issue: "当前版本的回滚基线无效；请重新安装或验证当前版本。" };
      }
      return { ready: true, issue: null, value, files };
    } catch {
      return { ready: false, issue: "当前版本的回滚基线不可读；请重新安装或验证当前版本。" };
    }
  }

  async pinCurrentInstaller(found) {
    if (!this.packaged || !this.resourcesPath || !this.executablePath) return this.readBaseline();
    const files = this.baselinePaths();
    try {
      if (!ownedRegularFile(files.installer)) throw new Error("安装器缓存缺失");
      if (fileSha256(files.installer) !== found.artifact.sha256) throw new Error("安装器与官网清单不一致");
      const expectedSignature = found.release.channel === "dev-preview" ? "NotSigned" : "Valid";
      const [signature, executableSignature, productVersion] = await Promise.all([
        this.verifySignature(files.installer), this.verifySignature(this.executablePath),
        this.inspectVersion(files.installer),
      ]);
      if (signature !== expectedSignature || executableSignature !== signature
          || !sameVersion(productVersion, this.currentVersion)) throw new Error("安装器身份不匹配");
      const value = {
        schema: "oc.windows-update-baseline/1", app_version: this.currentVersion,
        runtime_release: this.installedRuntime(), installer: files.filename,
        sha256: found.artifact.sha256, authenticode: signature,
        release_manifest_sha256: found.manifestSha256,
      };
      fs.mkdirSync(files.directory, { recursive: true, mode: 0o700 });
      const temporary = `${files.descriptor}.partial-${process.pid}`;
      fs.writeFileSync(temporary, `${JSON.stringify(value, null, 2)}\n`, { mode: 0o600 });
      fs.rmSync(files.descriptor, { force: true });
      fs.renameSync(temporary, files.descriptor);
      return { ready: true, issue: null, value, files };
    } catch (error) {
      return { ready: false, issue: `当前版本不能作为安全回滚基线：${error.message}` };
    }
  }

  async download() {
    return this.exclusive(async () => {
      if (this.state.phase !== "available" || !this.state.artifact || !this.state.availableVersion) {
        throw new UpdateError("update_not_available", "没有可下载的新版本。");
      }
      const directory = path.join(this.userData, "updates", this.state.availableVersion);
      this.set({ phase: "downloading", progress: 0, error: null });
      try {
        const downloadedPath = await downloadArtifact(this.fetcher, this.state.artifact, directory,
          (progress) => this.set({ progress }));
        const signature = await this.verifySignature(downloadedPath);
        const expected = this.state.channel === "dev-preview" ? "NotSigned" : "Valid";
        if (signature !== expected) {
          fs.rmSync(downloadedPath, { force: true });
          throw new UpdateError("invalid_authenticode", `安装包 Windows 签名状态无效（${signature || "Unknown"}）。`);
        }
        return this.set({ phase: "downloaded", progress: 1, downloadedPath, signature });
      } catch (error) {
        this.set({ phase: "error", error: error instanceof Error ? error.message : "下载更新失败。" });
        throw error;
      }
    });
  }

  async installPlan({ resourcesPath, installDirectory, stateRoot, executablePath, parentPid, receiptPath,
    customStateRoot = false }) {
    if (!this.packaged || this.platform !== "win32") {
      throw new UpdateError("install_not_supported", "只有已安装的 Windows 客户端可以执行升级。");
    }
    if (this.state.phase !== "downloaded" || !this.state.downloadedPath || !this.state.artifact) {
      throw new UpdateError("update_not_downloaded", "请先完成更新包下载和校验。");
    }
    if (fileSha256(this.state.downloadedPath) !== this.state.artifact.sha256) {
      throw new UpdateError("download_changed", "下载后的安装包已发生变化，请重新下载。");
    }
    try {
      const baseline = this.readBaseline();
      if (!baseline.ready) throw new UpdateError("rollback_unavailable", baseline.issue);
      if (baseline.value.runtime_release !== this.installedRuntime()
          || fileSha256(baseline.files.installer) !== baseline.value.sha256) {
        throw new UpdateError("rollback_changed", "当前版本的回滚安装包已发生变化，请重新安装当前版本。");
      }
      const [rollbackSignature, executableSignature, rollbackVersion] = await Promise.all([
        this.verifySignature(baseline.files.installer), this.verifySignature(executablePath),
        this.inspectVersion(baseline.files.installer),
      ]);
      if (rollbackSignature !== baseline.value.authenticode || executableSignature !== rollbackSignature
          || !sameVersion(rollbackVersion, this.currentVersion)
          || (rollbackSignature === "NotSigned" && this.state.channel !== "dev-preview")) {
        throw new UpdateError("rollback_identity", "当前版本的回滚安装包身份无效，请重新安装当前版本。");
      }
      // One attempt owns one directory. Reusing a version-pair directory could
      // let a delayed worker from a timed-out attempt observe a later attempt's
      // JSON plan and write a handoff for work it did not launch.
      const handoffNonce = randomBytes(32).toString("hex");
      const transaction = path.join(this.userData, "updates", "transactions",
        `${this.currentVersion}-to-${this.state.availableVersion}-${handoffNonce.slice(0, 12)}`);
      fs.mkdirSync(transaction, { recursive: true, mode: 0o700 });
      const transactionDetails = fs.lstatSync(transaction);
      if (!transactionDetails.isDirectory() || transactionDetails.isSymbolicLink()) {
        throw new UpdateError("update_transaction_invalid", "客户端更新事务目录无效，升级尚未开始。");
      }
      const rollback = path.join(transaction, `rollback-${this.currentVersion}.exe`);
      const temporary = `${rollback}.partial-${process.pid}`;
      fs.copyFileSync(baseline.files.installer, temporary);
      fs.chmodSync(temporary, 0o600);
      if (fileSha256(temporary) !== baseline.value.sha256) {
        fs.rmSync(temporary, { force: true });
        throw new UpdateError("rollback_copy", "复制回滚安装包时校验失败，升级尚未开始。");
      }
      fs.rmSync(rollback, { force: true });
      fs.renameSync(temporary, rollback);
      const sourceScript = path.join(resourcesPath, "updates", "windows-apply-update.ps1");
      if (!ownedRegularFile(sourceScript)) throw new UpdateError("updater_missing", "客户端更新组件缺失，请重新安装 OC。");
      // The worker must survive replacement of the application directory. Keep
      // the exact verified bytes beside the rollback installer, as macOS does.
      const script = path.join(transaction, "apply-update.ps1");
      const temporaryScript = `${script}.partial-${process.pid}`;
      fs.copyFileSync(sourceScript, temporaryScript);
      fs.chmodSync(temporaryScript, 0o600);
      if (fileSha256(temporaryScript) !== fileSha256(sourceScript)) {
        fs.rmSync(temporaryScript, { force: true });
        throw new UpdateError("updater_missing", "复制更新组件时校验失败，升级尚未开始。");
      }
      fs.rmSync(script, { force: true });
      fs.renameSync(temporaryScript, script);
      const handoffPath = path.join(transaction, `handoff-${handoffNonce}.json`);
      const launchPath = path.join(transaction, `launch-${handoffNonce}.json`);
      const stdoutPath = path.join(transaction, `worker-${handoffNonce}.stdout.log`);
      const stderrPath = path.join(transaction, `worker-${handoffNonce}.stderr.log`);
      // The normal installed application owns its browser profile in
      // %APPDATA%\OC. Passing --oc-state-root after an update would move only
      // that first launch to <state>\browser-profile and make a retained
      // device login look lost. An explicitly isolated/custom installation is
      // the only one that must resume with that argument.
      const workerPlan = {
        schema: "oc.windows-client-update-plan/1",
        installer: this.state.downloadedPath, sha256: this.state.artifact.sha256,
        expected_app_version: this.state.availableVersion,
        rollback_installer: rollback, rollback_sha256: baseline.value.sha256,
        expected_rollback_app_version: this.currentVersion,
        expected_rollback_runtime_release: baseline.value.runtime_release,
        install_directory: installDirectory, state_root: stateRoot, parent_pid: parentPid,
        receipt_path: receiptPath, handoff_path: handoffPath, handoff_nonce: handoffNonce,
        launch_path: launchPath, custom_state_root: Boolean(customStateRoot),
        allow_unsigned_private_candidate: this.state.channel === "dev-preview",
        allow_unsigned_private_rollback: rollbackSignature === "NotSigned",
        inject_post_install_health_failure: false,
      };
      const planPath = path.join(transaction, "update-plan.json");
      const temporaryPlan = `${planPath}.partial-${process.pid}`;
      fs.writeFileSync(temporaryPlan, `${JSON.stringify(workerPlan, null, 2)}\n`, { mode: 0o600 });
      fs.rmSync(planPath, { force: true });
      fs.renameSync(temporaryPlan, planPath);
      const launcherPath = path.join(transaction, "launch-update.cmd");
      const temporaryLauncher = `${launcherPath}.partial-${process.pid}`;
      const launcher = `@echo off\r\nstart "" /b "${this.powershellPath}" -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "%~dp0apply-update.ps1" -PlanPath "%~dp0update-plan.json"\r\nexit /b %errorlevel%\r\n`;
      fs.writeFileSync(temporaryLauncher, launcher, { encoding: "ascii", mode: 0o600 });
      fs.rmSync(launcherPath, { force: true });
      fs.renameSync(temporaryLauncher, launcherPath);
      return {
        file: this.commandPath, args: ["/d", "/s", "/c", "launch-update.cmd"], cwd: transaction,
        version: this.state.availableVersion, launcherMayExit: true,
        handoffPath, handoffNonce, launchPath, planPath, launcherPath, stdoutPath, stderrPath,
      };
    } catch (error) {
      this.set({ phase: "error", error: error instanceof Error ? error.message : "无法建立安全回滚事务。" });
      throw error;
    }
  }
}

module.exports = {
  DesktopUpdater, lastUpdateResult, launchUpdateWorker, ownedRegularFile, publicState,
  updateHandoff, waitForUpdateHandoff, windowsCommandPath, windowsPowerShellPath,
  windowsProductVersion, windowsSignature,
};
