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
      || !/^(?:(?:Mod|Alt|Shift)\+){0,3}(?:[A-Za-z0-9,]|ArrowLeft|ArrowRight|F[1-9][0-2]?)$/.test(command.shortcut))) {
      throw new TypeError("命令快捷键无效。");
    }
    ids.add(command.id);
    return { id: command.id, label: command.label, group: command.group, enabled: command.enabled,
      ...(command.shortcut ? { shortcut: command.shortcut } : {}) };
  });
}

// macOS expects the menus every application has: About, Services and Hide under
// the application's name, system editing actions that also work inside native
// dialogs, and a Window menu. The commands the interface publishes keep their
// place among them.
const MAC_EDIT_ROLES = { "edit.undo": "undo", "edit.redo": "redo", "edit.cut": "cut",
  "edit.copy": "copy", "edit.paste": "paste", "edit.select-all": "selectAll" };
const SEPARATOR = Object.freeze({ type: "separator" });

function macApplicationMenu(items, quit) {
  return { label: LABELS.application, submenu: [
    { role: "about", label: "关于 OC" }, SEPARATOR,
    ...items, ...(items.length ? [SEPARATOR] : []),
    { role: "services", label: "服务" }, SEPARATOR,
    { role: "hide", label: "隐藏 OC" }, { role: "hideOthers", label: "隐藏其他" }, { role: "unhide", label: "全部显示" },
    SEPARATOR, quit,
  ] };
}

function macWindowMenu(items) {
  return { label: LABELS.window, role: "window", submenu: [
    ...items, ...(items.length ? [SEPARATOR] : []),
    { role: "close", label: "关闭窗口" }, { role: "minimize", label: "最小化" }, { role: "zoom", label: "缩放" },
    SEPARATOR, { role: "front", label: "前置全部窗口" },
  ] };
}

function macEditMenu(labels = {}) {
  const names = { undo: "撤销", redo: "重做", cut: "剪切", copy: "复制", paste: "粘贴", selectAll: "全选" };
  const item = (role) => ({ role, label: labels[role] ?? names[role] });
  return { label: LABELS.edit, submenu: [item("undo"), item("redo"), SEPARATOR,
    item("cut"), item("copy"), item("paste"), item("selectAll")] };
}

function commandMenuTemplate(commands, invoke, platform = process.platform) {
  const item = (command) => ({
    id: command.id, label: command.label, enabled: command.enabled,
    ...(command.shortcut ? { accelerator: command.shortcut.replace("Mod+", "CmdOrCtrl+").replace("ArrowLeft", "Left").replace("ArrowRight", "Right") } : {}),
    click: () => invoke(command.id),
  });
  const mac = platform === "darwin";
  return GROUPS.flatMap((group) => {
    const members = commands.filter((command) => command.group === group);
    const submenu = members.map(item);
    if (group === "view") {
      const navigation = commands.filter((command) => command.group === "navigation").map(item);
      if (navigation.length) submenu.push({ label: "前往", submenu: navigation });
    }
    if (mac && group === "application") {
      const quit = members.find((command) => command.id === "app.quit");
      return [macApplicationMenu(members.filter((command) => command !== quit).map(item),
        quit ? item(quit) : { role: "quit", label: "退出 OC" })];
    }
    if (mac && group === "edit") {
      const labels = Object.fromEntries(members.filter((command) => MAC_EDIT_ROLES[command.id])
        .map((command) => [MAC_EDIT_ROLES[command.id], command.label]));
      const edit = macEditMenu(labels);
      const others = members.filter((command) => !MAC_EDIT_ROLES[command.id]).map(item);
      if (others.length) edit.submenu.push(SEPARATOR, ...others);
      return [edit];
    }
    if (mac && group === "view") {
      return [{ label: LABELS.view, submenu: [...submenu, ...(submenu.length ? [SEPARATOR] : []),
        { role: "togglefullscreen", label: "进入或退出全屏幕" }] }];
    }
    if (mac && group === "window") return [macWindowMenu(submenu)];
    if (mac && group === "help") return submenu.length ? [{ label: LABELS.help, role: "help", submenu }] : [];
    return submenu.length ? [{ label: LABELS[group], submenu }] : [];
  });
}

/**
 * The macOS menu while no window is showing: the application stays in the Dock,
 * so its menu bar still has to offer the way back and the way out.
 */
function macIdleMenuTemplate({ open, quit }) {
  return [
    macApplicationMenu([{ label: "打开 OC", accelerator: "Cmd+N", click: open }],
      { label: "退出…", accelerator: "Cmd+Q", click: quit }),
    macEditMenu(),
    macWindowMenu([]),
  ];
}

module.exports = { commandMetadata, commandMenuTemplate, macIdleMenuTemplate, HOST_COMMANDS };
