"use strict";

const APPROVED_ORIGIN = "https://oc.enjoyapier.cloud";

function updateFeed(origin, platform, arch) {
  if (origin !== APPROVED_ORIGIN || !["win32", "darwin"].includes(platform) || !["x64", "arm64"].includes(arch)) {
    throw new TypeError("更新来源或当前平台不受支持。");
  }
  return `${origin}/downloads/updates/${platform}-${arch}/`;
}

function validateUpdate(info, origin, platform, arch) {
  if (!info || typeof info.version !== "string" || !/^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?$/.test(info.version)
    || !Array.isArray(info.files) || info.files.length !== 1) throw new TypeError("更新元数据无效。");
  const file = info.files[0];
  if (!file || typeof file.url !== "string" || typeof file.sha512 !== "string"
    || !Number.isSafeInteger(file.size) || file.size <= 0) throw new TypeError("更新文件元数据无效。");
  const digest = Buffer.from(file.sha512, "base64");
  if (digest.length !== 64 || digest.toString("base64") !== file.sha512) throw new TypeError("更新文件摘要无效。");
  const target = new URL(file.url, updateFeed(origin, platform, arch));
  const name = `OC-${info.version}-${platform === "win32" ? "win" : "mac"}-${arch}.${platform === "win32" ? "exe" : "zip"}`;
  if (target.origin !== origin || target.username || target.password || target.search || target.hash
    || target.pathname !== `/downloads/oc/${info.version}/${name}`) throw new TypeError("更新文件不在受信任的发行目录。");
  return info.version;
}

async function prepareUpdateRuntime({ invoke, getState, getOrigin, settings }) {
  await invoke("status");
  if (getState().mode !== "create" || getState().phase === "stopped") return;
  if (getState().phase !== "ready") throw new Error("Local runtime status is uncertain");
  settings.setUpdateResume(getOrigin());
  await invoke("stop");
  if (getState().phase !== "stopped") throw new Error("Local runtime did not confirm shutdown");
}

async function restoreUpdateRuntime({ invoke, getState, getOrigin, settings }) {
  if (!settings.state.resumeOrigin) return false;
  await invoke("status");
  if (getState().mode !== "create" || getOrigin() !== settings.state.resumeOrigin) {
    throw new Error("Local connection changed during update");
  }
  await invoke("start");
  if (getState().phase !== "ready") throw new Error("Local runtime did not confirm recovery");
  settings.setUpdateResume(null);
  return true;
}

function createUpdater({ updater, packaged, origin = APPROVED_ORIGIN, platform = process.platform, arch = process.arch,
  beforeInstall, changed, log, later = setTimeout, cancel = clearTimeout }) {
  let state = { supported: !!packaged && ["win32", "darwin"].includes(platform) && ["x64", "arm64"].includes(arch),
    phase: "idle", version: null, percent: null, error: null };
  let busy = false, disposed = false, timer = null, firstSchedule = true;
  const listeners = [];
  const publish = (patch) => {
    if (disposed) return;
    state = { ...state, ...patch };
    changed();
    log("host", { event: "native-update", state: state.phase });
  };
  const failure = () => {
    publish({ phase: "error", error: "更新没有完成，请检查网络、系统签名或稍后重试。", percent: null });
    log("error", { event: "native-update", error: "Error" });
  };
  if (!state.supported) state.phase = "unsupported";
  else {
    const url = updateFeed(origin, platform, arch);
    updater.autoDownload = false;
    updater.autoInstallOnAppQuit = false;
    updater.allowDowngrade = false;
    updater.allowPrerelease = false;
    updater.disableWebInstaller = true;
    updater.disableDifferentialDownload = true;
    updater.requestHeaders = {};
    updater.logger = {
      info() {}, debug() {},
      warn: () => log("host", { event: "native-update", state: "error" }),
      error: () => log("error", { event: "native-update", error: "Error" }),
    };
    updater.setFeedURL({ provider: "generic", url, useMultipleRangeRequest: false });
    const on = (event, listener) => { updater.on(event, listener); listeners.push([event, listener]); };
    on("checking-for-update", () => publish({ phase: "checking", error: null, percent: null }));
    on("update-available", (info) => {
      try { publish({ phase: "available", version: validateUpdate(info, origin, platform, arch), error: null }); }
      catch { failure(); }
    });
    on("update-not-available", (info) => {
      try { publish({ phase: "current", version: validateUpdate(info, origin, platform, arch), error: null }); }
      catch { failure(); }
    });
    on("download-progress", (progress) => {
      if (state.phase !== "downloading" || !Number.isFinite(progress?.percent)) return;
      publish({ percent: Math.min(100, Math.max(0, Math.round(progress.percent))) });
    });
    on("update-downloaded", (info) => {
      try {
        const version = validateUpdate(info, origin, platform, arch);
        if (version !== state.version || state.phase !== "downloading") throw new Error("Unrequested update receipt");
        publish({ phase: "downloaded", version, percent: 100, error: null });
      } catch { failure(); }
    });
    on("error", failure);
  }
  async function run(action) {
    if (!state.supported) throw new Error("请在受支持的已安装客户端中更新。");
    if (disposed || busy) throw new Error("更新操作仍在进行或客户端正在退出。");
    busy = true;
    try { await action(); }
    catch { failure(); throw new Error(state.error); }
    finally { busy = false; }
    if (state.phase === "error") throw new Error(state.error);
  }
  const service = {
    get state() { return { ...state }; },
    check: () => run(async () => {
      publish({ phase: "checking", error: null, percent: null });
      await updater.checkForUpdates();
      if (!["available", "current"].includes(state.phase)) throw new Error("Missing update check receipt");
    }),
    download: () => run(async () => {
      if (state.phase !== "available") throw new Error("No approved update");
      publish({ phase: "downloading", percent: 0, error: null });
      await updater.downloadUpdate();
      if (state.phase !== "downloaded") throw new Error("Missing verified download receipt");
    }),
    install: () => run(async () => {
      if (state.phase !== "downloaded") throw new Error("No verified installer");
      await beforeInstall();
      updater.quitAndInstall(false, true);
    }),
    schedule() {
      if (!state.supported || disposed || timer !== null) return;
      const delay = firstSchedule ? 30_000 : 6 * 60 * 60 * 1000;
      firstSchedule = false;
      timer = later(() => {
        timer = null;
        if (disposed) return;
        if (!busy && !["available", "downloaded"].includes(state.phase)) {
          void service.check().catch(() => log("host", { event: "native-update", state: "error" })).finally(() => service.schedule());
        } else service.schedule();
      }, delay);
    },
    close() {
      disposed = true;
      if (timer !== null) cancel(timer);
      timer = null;
      for (const [event, listener] of listeners) updater.removeListener(event, listener);
    },
  };
  return service;
}
module.exports = { createUpdater, updateFeed, validateUpdate, prepareUpdateRuntime, restoreUpdateRuntime, APPROVED_ORIGIN };
