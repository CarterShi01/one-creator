"use strict";

const DEFAULT_SHORTCUT = "CommandOrControl+Shift+Space";

function accelerator(value, platform = process.platform) {
  if (typeof value !== "string" || value.length > 80) throw new TypeError("快捷键格式无效。");
  const parts = value.split("+").map((part) => ({
    Ctrl: "Control", Cmd: "Command", Meta: "Command", Option: "Alt",
    CommandOrControl: platform === "darwin" ? "Command" : "Control",
  })[part] ?? part);
  let key = parts.pop();
  if (key && /^[a-z]$/.test(key)) key = key.toUpperCase();
  const allowed = new Set(["CommandOrControl", "Control", "Command", "Alt", "Option", "Shift", "Super"]);
  if (parts.length < 2 || parts.length > 4 || new Set(parts).size !== parts.length
    || parts.some((part) => !allowed.has(part)) || !/^(?:Space|[A-Z0-9]|F(?:[1-9]|1\d|2[0-4]))$/.test(key ?? "")) {
    throw new TypeError(`请使用至少两个修饰键，例如 ${platform === "darwin" ? "Cmd" : "Ctrl"}+Shift+Space。`);
  }
  return [...parts.sort((a, b) => ["Control", "Command", "Alt", "Shift", "Super"].indexOf(a)
    - ["Control", "Command", "Alt", "Shift", "Super"].indexOf(b)), key].join("+");
}

function createGlobalShortcut({ globalShortcut, resume, log }) {
  let current = null, desired = DEFAULT_SHORTCUT, error = null;
  const state = () => ({ accelerator: current ?? desired, registered: current !== null, error });
  return {
    state,
    register(value = DEFAULT_SHORTCUT, persist = () => {}) {
      const next = accelerator(value);
      desired = next;
      if (next === current) {
        try { persist(next); error = null; }
        catch {
          error = "快捷键没有保存，请检查本机数据目录权限。";
          log("error", { event: "native-shortcut", state: "error", error: "Error" });
        }
        return state();
      }
      let accepted;
      try { accepted = globalShortcut.register(next, resume); }
      catch {
        error = "快捷键注册失败，请检查系统权限或选择其他组合。";
        log("error", { event: "native-shortcut", state: "error", error: "Error" });
        return state();
      }
      if (!accepted) {
        error = "这个快捷键已被占用，请选择其他组合。";
        log("host", { event: "native-shortcut", state: "error" });
        return state();
      }
      try { persist(next); }
      catch {
        globalShortcut.unregister(next);
        error = "快捷键没有保存，请检查本机数据目录权限。";
        log("error", { event: "native-shortcut", state: "error", error: "Error" });
        return state();
      }
      if (current) globalShortcut.unregister(current);
      current = next; error = null;
      log("host", { event: "native-shortcut", state: "connected" });
      return state();
    },
    close() { if (current) globalShortcut.unregister(current); current = null; },
  };
}
module.exports = { DEFAULT_SHORTCUT, accelerator, createGlobalShortcut };
