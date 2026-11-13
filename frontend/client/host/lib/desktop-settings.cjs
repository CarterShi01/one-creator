"use strict";

const fs = require("node:fs");
const { DEFAULT_SHORTCUT, accelerator } = require("./global-shortcut.cjs");
const SCHEMA = "oc.desktop-settings/1";

function resumeOrigin(value) {
  if (value === null) return null;
  if (typeof value !== "string") throw new TypeError("Invalid local update recovery origin");
  const url = new URL(value);
  if (!["http:", "https:"].includes(url.protocol) || !["localhost", "127.0.0.1", "[::1]"].includes(url.hostname)
    || url.username || url.password || url.search || url.hash || url.pathname !== "/" || url.origin !== value) {
    throw new TypeError("Invalid local update recovery origin");
  }
  return value;
}

async function createDesktopSettings({ file, log }) {
  const { LowSync } = await import("lowdb");
  const { JSONFileSync } = await import("lowdb/node");
  const defaults = () => ({ schema: SCHEMA, notifications: true, shortcut: DEFAULT_SHORTCUT, resumeOrigin: null });
  const database = new LowSync(new JSONFileSync(file), defaults());
  let storageError = null;
  const failed = () => {
    storageError = "桌面设置暂时无法保存或恢复，请检查本机数据目录权限。";
    log("error", { event: "native-settings", error: "Error" });
  };
  try {
    if (fs.existsSync(file) && fs.statSync(file).size > 64 * 1024) throw new TypeError("Invalid desktop settings");
    database.read();
    const value = database.data;
    if (value?.schema !== SCHEMA || Object.keys(value).length !== 4 || typeof value.notifications !== "boolean") {
      throw new TypeError("Invalid desktop settings");
    }
    accelerator(value.shortcut);
    resumeOrigin(value.resumeOrigin);
  } catch {
    failed();
    database.data = { ...defaults(), notifications: false };
  }
  const write = (next) => {
    const previous = database.data;
    database.data = next;
    try { database.write(); storageError = null; }
    catch { database.data = previous; failed(); throw new Error(storageError); }
  };
  return {
    get state() { return { ...database.data }; },
    get error() { return storageError; },
    save(patch) {
      if (!patch || typeof patch !== "object" || Array.isArray(patch) || Object.keys(patch).length === 0
        || Object.keys(patch).some((key) => !["notifications", "shortcut"].includes(key))
        || (Object.hasOwn(patch, "notifications") && typeof patch.notifications !== "boolean")) {
        throw new TypeError("桌面设置无效。");
      }
      const next = { ...database.data, ...patch };
      next.shortcut = accelerator(next.shortcut);
      write(next);
      return this.state;
    },
    setUpdateResume(origin) { write({ ...database.data, resumeOrigin: resumeOrigin(origin) }); },
  };
}
module.exports = { createDesktopSettings };
