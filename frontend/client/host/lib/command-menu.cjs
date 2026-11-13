"use strict";

const GROUPS = ["application", "edit", "view", "window", "surface", "help"];
const LABELS = { application: "OC", edit: "编辑", view: "工作面", window: "窗口", surface: "当前页面", help: "帮助" };
const HOST_COMMANDS = new Set(["app.quit", "app.export-logs", "edit.undo", "edit.redo", "edit.cut", "edit.copy", "edit.paste", "edit.select-all"]);

function commandMetadata(value) {
  if (!Array.isArray(value) || value.length > 256) throw new TypeError("命令表无效。");
  const ids = new Set();
  return value.map((command) => {
    if (!command || typeof command !== "object" || Array.isArray(command)
      || typeof command.id !== "string" || !/^[a-z][a-z0-9._/-]{0,127}$/.test(command.id)
      || ids.has(command.id) || typeof command.label !== "string" || !command.label || command.label.length > 120
      || /[\u0000-\u001f\u007f]/u.test(command.label) || typeof command.enabled !== "boolean"
      || ![...GROUPS, "navigation"].includes(command.group)
      || Object.keys(command).some((key) => !["id", "label", "group", "shortcut", "enabled"].includes(key))) {
      throw new TypeError("命令定义无效。");
    }
    if (command.shortcut !== undefined && (typeof command.shortcut !== "string"
      || !/^(?:(?:Mod|Alt|Shift)\+){0,3}(?:[A-Za-z0-9]|ArrowLeft|ArrowRight|F[1-9][0-2]?)$/.test(command.shortcut))) {
      throw new TypeError("命令快捷键无效。");
    }
    ids.add(command.id);
    return { id: command.id, label: command.label, group: command.group, enabled: command.enabled,
      ...(command.shortcut ? { shortcut: command.shortcut } : {}) };
  });
}

function commandMenuTemplate(commands, invoke) {
  const item = (command) => ({
    id: command.id, label: command.label, enabled: command.enabled,
    ...(command.shortcut ? { accelerator: command.shortcut.replace("Mod+", "CmdOrCtrl+").replace("ArrowLeft", "Left").replace("ArrowRight", "Right") } : {}),
    click: () => invoke(command.id),
  });
  return GROUPS.flatMap((group) => {
    const submenu = commands.filter((command) => command.group === group).map(item);
    if (group === "view") {
      const navigation = commands.filter((command) => command.group === "navigation").map(item);
      if (navigation.length) submenu.push({ label: "前往", submenu: navigation });
    }
    return submenu.length ? [{ label: LABELS[group], submenu }] : [];
  });
}

module.exports = { commandMetadata, commandMenuTemplate, HOST_COMMANDS };
