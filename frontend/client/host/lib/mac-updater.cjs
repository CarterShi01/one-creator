"use strict";

// In-app update on macOS. The release manifest, its signature and the download
// are the ones Windows uses (update.cjs). What differs is the installer: a zip
// holding OC.app, applied by scripts/mac-apply-update.sh, and the rollback
// baseline: the application that is installed is itself moved aside and put
// back on failure, so no copy of an installer has to be kept.

const { execFile } = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { promisify } = require("node:util");
const { DesktopUpdater, lastUpdateResult, ownedRegularFile } = require("./desktop-updater.cjs");
const { UpdateError, downloadArtifact, fetchRelease, fileSha256 } = require("./update.cjs");

const execFileAsync = promisify(execFile);
const MAC_RECEIPT_SCHEMA = "oc.mac-client-update/1";
const ARCHIVE_TYPE = "application/zip";
const TOOL_OPTIONS = { timeout: 120_000, maxBuffer: 256 * 1024 };

/** `/…/OC.app` for `/…/OC.app/Contents/MacOS/OC`; null when the executable is not inside a bundle. */
function bundleOf(executablePath) {
  if (typeof executablePath !== "string" || !path.posix.isAbsolute(executablePath)) return null;
  const macos = path.posix.dirname(executablePath);
  const contents = path.posix.dirname(macos);
  const bundle = path.posix.dirname(contents);
  if (path.posix.basename(macos) !== "MacOS" || path.posix.basename(contents) !== "Contents" || !bundle.endsWith(".app")) return null;
  return bundle;
}

/**
 * Why this installation cannot replace itself, or null when it can.
 * Nothing here is worked around: the person is told what to do instead.
 */
function installIssue(bundle, { access = fs.accessSync, stat = fs.lstatSync, uid = process.getuid?.() } = {}) {
  if (!bundle) return "当前不是已安装的 OC 应用，不能在应用内升级。";
  if (/[\\"\n\r]/.test(bundle)) return "OC 的安装路径包含引号或反斜杠，不能在应用内升级。请从官网下载新版本替换。";
  if (bundle.includes("/AppTranslocation/")) {
    return "OC 正从下载位置临时运行。请先把 OC 拖进「应用程序」文件夹，从那里重新打开后再升级。";
  }
  if (bundle.startsWith("/Volumes/")) {
    return "OC 正从磁盘映像或外接磁盘运行。请先把 OC 拖进「应用程序」文件夹，从那里重新打开后再升级。";
  }
  try {
    const details = stat(bundle);
    if (!details.isDirectory() || details.isSymbolicLink()) return "OC 的安装位置不是一个普通的应用，不能在应用内升级。";
    if (uid !== undefined && details.uid !== uid) throw new Error("another owner");
    access(bundle, fs.constants.W_OK);
    access(path.posix.dirname(bundle), fs.constants.W_OK);
  } catch {
    return "当前安装位置需要管理员权限，应用内不能升级。请从官网下载新版本，替换「应用程序」里的 OC。";
  }
  return null;
}

/** The swap is a rename, which is only instant and whole within one volume. */
function sameVolume(left, right, { stat = fs.statSync } = {}) {
  try { return stat(left).dev === stat(right).dev; } catch { return false; }
}

/**
 * NotSigned, AdHoc, DeveloperID:<team>, Rejected or Invalid — the same reading
 * the update script makes (signature_state in mac-apply-update.sh).
 */
async function macSignature(bundle, { run = execFileAsync } = {}) {
  let details;
  try { details = (await run("/usr/bin/codesign", ["-dv", "--verbose=4", bundle], TOOL_OPTIONS)).stderr; }
  catch (error) { return String(error?.stderr ?? "").includes("not signed at all") ? "NotSigned" : "Invalid"; }
  const lines = String(details).split("\n");
  if (lines.includes("Signature=adhoc")) return "AdHoc";
  const team = lines.map((line) => /^TeamIdentifier=([A-Z0-9]{10})$/.exec(line)?.[1]).find(Boolean);
  if (!team || !lines.some((line) => line.startsWith("Authority=Developer ID Application:"))) return "Invalid";
  try { await run("/usr/bin/codesign", ["--verify", "--deep", "--strict", bundle], TOOL_OPTIONS); }
  catch { return "Invalid"; }
  try { await run("/usr/sbin/spctl", ["--assess", "--type", "execute", bundle], TOOL_OPTIONS); }
  catch { return "Rejected"; }
  return `DeveloperID:${team}`;
}

async function macBundleVersion(bundle, { run = execFileAsync } = {}) {
  const { stdout } = await run("/usr/bin/plutil",
    ["-extract", "CFBundleShortVersionString", "raw", "-o", "-", path.posix.join(bundle, "Contents", "Info.plist")], TOOL_OPTIONS);
  return stdout.trim();
}

/** Unpack a downloaded archive only to read what it holds; the copy is removed again. */
async function inspectArchive(archive, { run = execFileAsync, signature = macSignature, version = macBundleVersion } = {}) {
  const directory = fs.mkdtempSync(path.join(path.dirname(archive), "inspect-"));
  try {
    await run("/usr/bin/ditto", ["-x", "-k", archive, directory], { timeout: 10 * 60_000, maxBuffer: 256 * 1024 });
    const entries = fs.readdirSync(directory);
    const bundle = path.join(directory, "OC.app");
    if (entries.length !== 1 || entries[0] !== "OC.app" || !fs.lstatSync(bundle).isDirectory()) {
      throw new UpdateError("invalid_archive", "更新包里不是唯一的一个 OC 应用。");
    }
    return { version: await version(bundle), signature: await signature(bundle) };
  } finally { fs.rmSync(directory, { recursive: true, force: true }); }
}

/** Does this signature fit the release channel, and the application that is installed? */
function signatureIssue(candidate, channel, installed) {
  if (channel === "dev-preview") {
    return ["NotSigned", "AdHoc"].includes(candidate) ? null : `早期预览版的更新包不应带有正式签名（${candidate}）。`;
  }
  if (!/^DeveloperID:[A-Z0-9]{10}$/.test(candidate)) return `更新包的 Apple 签名或公证状态无效（${candidate}）。`;
  if (/^DeveloperID:/.test(installed) && installed !== candidate) return "更新包的签名方与当前安装的 OC 不一致。";
  return null;
}

class MacDesktopUpdater extends DesktopUpdater {
  constructor({ inspect = inspectArchive, verifySignature = macSignature,
    installCheck = installIssue, readRelease = fetchRelease, volumeCheck = sameVolume, ...options }) {
    super({ ...options, verifySignature });
    this.inspect = inspect;
    this.readRelease = readRelease;
    this.volumeCheck = volumeCheck;
    this.installCheck = installCheck;
    this.bundle = bundleOf(this.executablePath);
    this.supported = this.platform === "darwin" && ["x64", "arm64"].includes(this.arch);
    this.state = { ...this.state, phase: this.supported ? "idle" : "unsupported", notice: null,
      lastUpdate: lastUpdateResult(this.userData, MAC_RECEIPT_SCHEMA) };
  }

  /** The installed application is the rollback baseline; this says whether it can be swapped at all. */
  readBaseline() {
    if (!this.packaged) return { ready: false, issue: "只有已安装的 OC 才能在应用内升级。" };
    const issue = this.installCheck(this.bundle);
    if (issue) return { ready: false, issue };
    if (!this.volumeCheck(path.posix.dirname(this.bundle), this.userData)) {
      return { ready: false, issue: "OC 的安装位置和它的数据不在同一个磁盘上，应用内不能升级。请从官网下载新版本替换。" };
    }
    try {
      return { ready: true, issue: null, value: { app_version: this.currentVersion, runtime_release: this.installedRuntime(), bundle: this.bundle } };
    } catch (error) { return { ready: false, issue: error.message }; }
  }

  async checkInternal() {
    if (!this.supported) return this.status();
    this.set({ phase: "checking", progress: 0, error: null, notice: null });
    let found;
    try {
      found = await this.readRelease(this.fetcher, { currentVersion: this.currentVersion, platform: this.platform, arch: this.arch });
    } catch (error) {
      if (error instanceof UpdateError && error.code === "platform_not_released") {
        return this.set({ phase: "idle", availableVersion: null, artifact: null, downloadedPath: null,
          rollbackReady: false, rollbackIssue: null,
          notice: "官网当前发布的版本还没有 Mac 安装包。Mac 版本发布后，可以在这里升级。" });
      }
      this.set({ phase: "error", error: error instanceof Error ? error.message : "检查更新失败。" });
      throw error;
    }
    const common = { availableVersion: found.release.version, channel: found.release.channel,
      releaseNotes: found.release.releaseNotes, downloadedPath: null };
    // Said at every check, not only when there is something to install: a person
    // running OC from a place it cannot be replaced in should learn that early.
    const baseline = this.readBaseline();
    const rollback = { rollbackReady: baseline.ready, rollbackIssue: baseline.issue };
    if (!found.updateAvailable) return this.set({ ...common, ...rollback, phase: "up-to-date", artifact: null });
    if (found.artifact.contentType !== ARCHIVE_TYPE) {
      return this.set({ ...common, phase: "idle", artifact: null, rollbackReady: false, rollbackIssue: null,
        notice: `OC ${found.release.version} 需要从官网下载后手动安装。` });
    }
    return this.set({ ...common, ...rollback, phase: "available", artifact: found.artifact });
  }

  async download() {
    return this.exclusive(async () => {
      if (this.state.phase !== "available" || !this.state.artifact || !this.state.availableVersion) {
        throw new UpdateError("update_not_available", "没有可下载的新版本。");
      }
      const directory = path.join(this.userData, "updates", this.state.availableVersion);
      this.set({ phase: "downloading", progress: 0, error: null });
      let downloadedPath = null;
      try {
        downloadedPath = await downloadArtifact(this.fetcher, this.state.artifact, directory,
          (progress) => this.set({ progress }));
        const [found, installed] = await Promise.all([
          this.inspect(downloadedPath), this.bundle ? this.verifySignature(this.bundle) : "NotSigned",
        ]);
        if (found.version !== this.state.availableVersion) {
          throw new UpdateError("invalid_archive", `更新包里的 OC 是 ${found.version || "未知版本"}，不是 ${this.state.availableVersion}。`);
        }
        const issue = signatureIssue(found.signature, this.state.channel, installed);
        if (issue) throw new UpdateError("invalid_signature", issue);
        return this.set({ phase: "downloaded", progress: 1, downloadedPath, signature: found.signature });
      } catch (error) {
        if (downloadedPath) fs.rmSync(downloadedPath, { force: true });
        // A tool that could not run says so in its own words and with local paths; the person gets ours.
        this.set({ phase: "error", error: error instanceof UpdateError ? error.message
          : downloadedPath ? "更新包无法解开或检查，请重新下载。" : "下载更新失败，请检查网络后重试。" });
        throw error;
      }
    });
  }

  async installPlan({ resourcesPath, stateRoot, parentPid, receiptPath, customStateRoot = false }) {
    if (!this.packaged || !this.supported) {
      throw new UpdateError("install_not_supported", "只有已安装的 Mac 客户端可以执行升级。");
    }
    if (this.state.phase !== "downloaded" || !this.state.downloadedPath || !this.state.artifact) {
      throw new UpdateError("update_not_downloaded", "请先完成更新包下载和校验。");
    }
    try {
      if (fileSha256(this.state.downloadedPath) !== this.state.artifact.sha256) {
        throw new UpdateError("download_changed", "下载后的更新包已发生变化，请重新下载。");
      }
      const baseline = this.readBaseline();
      if (!baseline.ready) throw new UpdateError("rollback_unavailable", baseline.issue);
      if (!/^\d+\.\d+\.\d+$/.test(this.currentVersion) || !/^\d+\.\d+\.\d+$/.test(this.state.availableVersion)) {
        throw new UpdateError("install_not_supported", "带预发布后缀的版本需要从官网下载后手动安装。");
      }
      for (const value of [stateRoot, this.userData, receiptPath, this.state.downloadedPath]) {
        if (typeof value !== "string" || !path.isAbsolute(value) || /[\\"\n\r]/.test(value) || value === os.homedir()) {
          throw new UpdateError("install_not_supported", "OC 的数据路径包含引号或反斜杠，不能在应用内升级。");
        }
      }
      const installed = await this.verifySignature(this.bundle);
      const issue = signatureIssue(this.state.signature, this.state.channel, installed);
      if (issue || ["Invalid", "Rejected"].includes(installed)) {
        throw new UpdateError("rollback_identity", issue ?? "当前安装的 OC 签名已损坏，请从官网重新安装。");
      }
      // An OC that was never set up has no state directory yet; the script records what must be kept there.
      fs.mkdirSync(stateRoot, { recursive: true, mode: 0o700 });
      const source = path.join(resourcesPath, "updates", "mac-apply-update.sh");
      if (!ownedRegularFile(source)) throw new UpdateError("updater_missing", "客户端更新组件缺失，请重新安装 OC。");
      const transaction = path.join(this.userData, "updates", "transactions",
        `${this.currentVersion}-to-${this.state.availableVersion}`);
      fs.mkdirSync(transaction, { recursive: true, mode: 0o700 });
      // The script refuses a transaction folder or a receipt that is a link. It
      // runs after OC has quit, so say it here, while someone is still looking.
      const linked = (file) => { try { return fs.lstatSync(file).isSymbolicLink(); } catch { return false; } };
      if (linked(transaction) || !fs.lstatSync(transaction).isDirectory() || linked(receiptPath)) {
        throw new UpdateError("install_not_supported", "OC 的更新目录不是普通文件夹，不能在应用内升级。请从官网下载新版本替换。");
      }
      // The script runs from outside the application it is about to replace.
      const script = path.join(transaction, "apply-update.sh");
      fs.rmSync(script, { force: true });
      fs.copyFileSync(source, script);
      fs.chmodSync(script, 0o700);
      if (fileSha256(script) !== fileSha256(source)) throw new UpdateError("updater_missing", "复制更新组件时校验失败，升级尚未开始。");
      const args = [script,
        "--archive", this.state.downloadedPath, "--sha256", this.state.artifact.sha256,
        "--expected-version", this.state.availableVersion,
        "--rollback-version", this.currentVersion, "--rollback-release", baseline.value.runtime_release,
        "--app", this.bundle, "--state-root", stateRoot, "--profile", this.userData,
        "--parent-pid", String(parentPid), "--receipt", receiptPath, "--transaction", transaction];
      if (this.state.channel === "dev-preview") args.push("--allow-unsigned");
      else args.push("--team-id", this.state.signature.slice("DeveloperID:".length));
      if (customStateRoot) args.push("--custom-state-root");
      return { file: "/bin/sh", args, version: this.state.availableVersion };
    } catch (error) {
      this.set({ phase: "error", error: error instanceof Error ? error.message : "无法建立安全回滚事务。" });
      throw error;
    }
  }
}

/** The updater for this computer: the Windows one everywhere it was used before, the macOS one on a Mac. */
function createDesktopUpdater(options, platform = options.platform ?? process.platform) {
  return platform === "darwin" ? new MacDesktopUpdater({ ...options, platform }) : new DesktopUpdater(options);
}

module.exports = {
  MAC_RECEIPT_SCHEMA, MacDesktopUpdater, bundleOf, createDesktopUpdater, inspectArchive, installIssue,
  macBundleVersion, macSignature, sameVolume, signatureIssue,
};
