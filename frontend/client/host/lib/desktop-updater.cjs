"use strict";

const { execFile } = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");
const { promisify } = require("node:util");
const {
  UpdateError, authorizePreview, downloadArtifact, fetchRelease, fileSha256,
} = require("./update.cjs");

const execFileAsync = promisify(execFile);

function publicState(state) {
  const { artifact: _artifact, downloadedPath: _downloadedPath, ...visible } = state;
  return Object.freeze({ ...visible });
}

async function windowsSignature(filename) {
  const escaped = filename.replaceAll("'", "''");
  const command = "$module=Join-Path $PSHOME 'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'; "
    + `Import-Module -Name $module -ErrorAction Stop; (Get-AuthenticodeSignature -LiteralPath '${escaped}').Status.ToString()`;
  const { stdout } = await execFileAsync("powershell.exe", ["-NoProfile", "-NonInteractive", "-Command", command], {
    windowsHide: true, timeout: 30_000, maxBuffer: 16_384,
  });
  return stdout.trim();
}

class DesktopUpdater {
  constructor({ fetcher, currentVersion, userData, platform = process.platform, arch = process.arch,
    packaged = false, verifySignature = windowsSignature, onChange = () => {} }) {
    this.fetcher = fetcher;
    this.currentVersion = currentVersion;
    this.userData = userData;
    this.platform = platform;
    this.arch = arch;
    this.packaged = packaged;
    this.verifySignature = verifySignature;
    this.onChange = onChange;
    this.busy = false;
    this.state = {
      phase: platform === "win32" && arch === "x64" ? "idle" : "unsupported",
      currentVersion, availableVersion: null, channel: null, releaseNotes: [], progress: 0,
      needsPreviewCode: false, error: null,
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

  async authorize(code) {
    return this.exclusive(async () => {
      try {
        await authorizePreview(this.fetcher, code);
        this.set({ needsPreviewCode: false, error: null });
        return this.checkInternal();
      } catch (error) {
        this.set({ phase: "access-required", needsPreviewCode: true,
          error: error instanceof Error ? error.message : "内测码没有通过验证。" });
        throw error;
      }
    });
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
      return this.set({
        phase: found.updateAvailable ? "available" : "up-to-date",
        availableVersion: found.release.version, channel: found.release.channel,
        releaseNotes: found.release.releaseNotes, artifact: found.artifact,
        downloadedPath: null, needsPreviewCode: false,
      });
    } catch (error) {
      if (error instanceof UpdateError && error.code === "preview_access_required") {
        return this.set({ phase: "access-required", needsPreviewCode: true, error: null });
      }
      this.set({ phase: "error", error: error instanceof Error ? error.message : "检查更新失败。" });
      throw error;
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

  installPlan({ resourcesPath, installDirectory, parentPid, receiptPath }) {
    if (!this.packaged || this.platform !== "win32") {
      throw new UpdateError("install_not_supported", "只有已安装的 Windows 客户端可以执行升级。");
    }
    if (this.state.phase !== "downloaded" || !this.state.downloadedPath || !this.state.artifact) {
      throw new UpdateError("update_not_downloaded", "请先完成更新包下载和校验。");
    }
    if (fileSha256(this.state.downloadedPath) !== this.state.artifact.sha256) {
      throw new UpdateError("download_changed", "下载后的安装包已发生变化，请重新下载。");
    }
    const script = path.join(resourcesPath, "updates", "windows-apply-update.ps1");
    if (!fs.statSync(script).isFile()) throw new UpdateError("updater_missing", "客户端更新组件缺失，请重新安装 OC。");
    const args = ["-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", script,
      "-Installer", this.state.downloadedPath, "-Sha256", this.state.artifact.sha256,
      "-InstallDirectory", installDirectory, "-ParentPid", String(parentPid), "-ReceiptPath", receiptPath];
    if (this.state.channel === "dev-preview") args.push("-AllowUnsignedPrivateCandidate");
    return { file: "powershell.exe", args, version: this.state.availableVersion };
  }
}

module.exports = { DesktopUpdater, publicState, windowsSignature };
