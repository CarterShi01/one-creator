"use strict";

/**
 * One OC application updater for the page, whichever release channel this build is on.
 *
 * A stable build updates through electron-updater (`updater.cjs`); private previews
 * update through the release-signed transactional updater (`desktop-updater.cjs`,
 * with its macOS variant). The page sees one state shape and one set of actions:
 * it never chooses an updater, and there is no second update control anywhere.
 *
 * Both updaters only ever update this computer's OC application (and, for an OC
 * run on this computer, the runtime bundled with it). Neither reaches a host on
 * someone's server; that host updates itself.
 */

const STABLE_PHASES = Object.freeze({
  unsupported: "unsupported", idle: "idle", checking: "checking", available: "available", current: "up-to-date",
  downloading: "downloading", downloaded: "downloaded", error: "error",
});

/** The stable updater's state in the page's shape. */
function fromStable(state, currentVersion) {
  const phase = STABLE_PHASES[state?.phase] ?? "idle";
  return {
    phase,
    currentVersion,
    availableVersion: phase === "up-to-date" ? null : state?.version ?? null,
    channel: "stable",
    releaseNotes: [],
    progress: Number.isFinite(state?.percent) ? Math.min(1, Math.max(0, state.percent / 100)) : phase === "downloaded" ? 1 : 0,
    // electron-updater keeps no rollback baseline of its own; installing needs only a verified download.
    rollbackReady: phase === "downloaded",
    rollbackIssue: null,
    lastUpdate: null,
    error: state?.error ?? null,
    notice: null,
  };
}

/**
 * @param {object} options
 * @param {() => ({ state: object, check(): Promise<void>, download(): Promise<void> } | null | undefined)} options.stable
 *   The electron-updater service, once created; used only while it reports itself supported.
 * @param {{ status(): object, check(): Promise<object>, download(): Promise<object> }} options.transactional
 * @param {string} options.currentVersion
 * @param {() => (string | null)} [options.resumeError] A failed recovery of this computer's OC after the last update.
 */
function createAppUpdates({ stable, transactional, currentVersion, resumeError = () => null }) {
  const stableService = () => {
    const service = stable();
    return service && service.state && service.state.supported === true ? service : null;
  };
  const decorate = (value) => {
    const problem = resumeError();
    return problem && !value.error ? { ...value, error: problem } : value;
  };
  const api = {
    /** Which updater serves this build: "stable" or "transactional". */
    channel: () => stableService() ? "stable" : "transactional",
    status() {
      const service = stableService();
      return decorate(service ? fromStable(service.state, currentVersion) : transactional.status());
    },
    async check() {
      const service = stableService();
      if (!service) return decorate(await transactional.check());
      // The stable updater reports its failure through its state; the page reads it there.
      await service.check().catch(() => {});
      return api.status();
    },
    async download() {
      const service = stableService();
      if (!service) return decorate(await transactional.download());
      await service.download().catch(() => {});
      return api.status();
    },
  };
  return api;
}

/**
 * The confirmation shown by the main process before an application update restarts OC.
 * It names what is updated and what is not; `local` is true when the OC this computer
 * uses also runs on this computer.
 */
function installConfirmation({ local, host }) {
  return {
    message: "重启并更新这台电脑上的 OC 应用？",
    detail: local
      ? "OC 应用会关闭并重新启动，这台电脑上的 OC 会一起更新。重启期间 Agent 和其他设备暂时用不了；项目、账户和连接都会保留。新版本没通过健康检查会自动回到原版本。"
      : `OC 应用会关闭并重新启动。${host ? `${host} 上的 OC` : "你连接的主机"}不会被更新，也不会中断；项目、账户和连接都会保留。新版本没通过健康检查会自动回到原版本。`,
    confirm: "重启并更新",
  };
}

module.exports = { createAppUpdates, fromStable, installConfirmation };
