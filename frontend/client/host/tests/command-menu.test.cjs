"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { commandMetadata, commandMenuTemplate, HOST_COMMANDS } = require("../lib/command-menu.cjs");

test("the native menu consumes the same ID label shortcut and availability without executable metadata", () => {
  const commands = commandMetadata([
    { id: "app.settings", label: "应用设置…", group: "application", shortcut: "Mod+,", enabled: true },
    { id: "app.palette", label: "前往", group: "view", shortcut: "Mod+K", enabled: true },
    { id: "navigate.work", label: "工作", group: "navigation", enabled: true },
    { id: "work.new-task", label: "新建任务", group: "surface", enabled: false },
  ]);
  const invoked = [], menu = commandMenuTemplate(commands, (id) => invoked.push(id));
  assert.equal(menu[0].submenu[0].accelerator, "CmdOrCtrl+,");
  assert.equal(menu[1].submenu[0].accelerator, "CmdOrCtrl+K");
  assert.equal(menu[2].submenu[0].enabled, false);
  menu[1].submenu[0].click();
  assert.deepEqual(invoked, ["app.palette"]);
  assert.equal(menu[1].submenu[1].submenu[0].id, "navigate.work");
  assert.equal(HOST_COMMANDS.has("shell.exec"), false);
  for (const invalid of [
    [{ ...commands[0], run: "arbitrary host code" }],
    [{ ...commands[0], label: "line\ninjected" }],
    [{ ...commands[0], shortcut: "malformed+binding" }],
    [commands[0], commands[0]],
  ]) assert.throws(() => commandMetadata(invalid));
});

const published = () => commandMetadata([
  { id: "app.connection", label: "连接与运行状态", group: "application", enabled: true },
  { id: "app.quit", label: "退出…", group: "application", shortcut: "Mod+Q", enabled: true },
  { id: "edit.undo", label: "撤销", group: "edit", shortcut: "Mod+Z", enabled: true },
  { id: "edit.copy", label: "复制", group: "edit", shortcut: "Mod+C", enabled: true },
  { id: "app.palette", label: "前往", group: "view", shortcut: "Mod+K", enabled: true },
  { id: "app.new-window", label: "在新窗口打开", group: "window", shortcut: "Mod+Shift+N", enabled: true },
  { id: "app.check-updates", label: "检查更新…", group: "help", enabled: true },
]);
const plain = (template) => JSON.parse(JSON.stringify(template));

test("Windows keeps exactly the menu it had before macOS gained its own", () => {
  const commands = published();
  const expected = [
    { label: "OC", submenu: [{ id: "app.connection", label: "连接与运行状态", enabled: true },
      { id: "app.quit", label: "退出…", enabled: true, accelerator: "CmdOrCtrl+Q" }] },
    { label: "编辑", submenu: [{ id: "edit.undo", label: "撤销", enabled: true, accelerator: "CmdOrCtrl+Z" },
      { id: "edit.copy", label: "复制", enabled: true, accelerator: "CmdOrCtrl+C" }] },
    { label: "工作面", submenu: [{ id: "app.palette", label: "前往", enabled: true, accelerator: "CmdOrCtrl+K" }] },
    { label: "窗口", submenu: [{ id: "app.new-window", label: "在新窗口打开", enabled: true, accelerator: "CmdOrCtrl+Shift+N" }] },
    { label: "帮助", submenu: [{ id: "app.check-updates", label: "检查更新…", enabled: true }] },
  ];
  assert.deepEqual(plain(commandMenuTemplate(commands, () => {}, "win32")), expected);
  assert.deepEqual(plain(commandMenuTemplate(commands, () => {}, "linux")), expected);
});

test("macOS gets its standard menus around the same published commands", () => {
  const invoked = [];
  const menu = commandMenuTemplate(published(), (id) => invoked.push(id), "darwin");
  assert.deepEqual(menu.map((entry) => entry.label), ["OC", "编辑", "工作面", "窗口", "帮助"]);
  const [application, edit, view, window, help] = menu;
  const roles = (entry) => entry.submenu.map((item) => item.role ?? item.id ?? item.type);
  assert.deepEqual(roles(application), ["about", "separator", "app.connection", "separator", "services", "separator",
    "hide", "hideOthers", "unhide", "separator", "app.quit"]);
  // Quit still goes through the product's own confirmation, never the bare system role.
  application.submenu.at(-1).click();
  assert.deepEqual(invoked, ["app.quit"]);
  assert.equal(application.submenu.at(-1).accelerator, "CmdOrCtrl+Q");
  // Editing uses system roles so that it also works in native dialogs; labels stay the published ones.
  assert.deepEqual(roles(edit), ["undo", "redo", "separator", "cut", "copy", "paste", "selectAll"]);
  assert(edit.submenu.every((item) => item.type === "separator" || (item.role && !item.click && !item.accelerator)));
  assert.equal(roles(view).at(-1), "togglefullscreen");
  assert.equal(window.role, "window");
  assert.deepEqual(roles(window), ["app.new-window", "separator", "close", "minimize", "zoom", "separator", "front"]);
  assert.equal(help.role, "help");
});

test("macOS always has an application and a Window menu, even before anything is published", () => {
  const menu = commandMenuTemplate([], () => {}, "darwin");
  assert.deepEqual(menu.map((entry) => entry.label), ["OC", "编辑", "工作面", "窗口"]);
  assert.equal(menu[0].submenu.at(-1).role, "quit");
  assert.equal(menu[3].submenu[0].role, "close");
  assert.deepEqual(commandMenuTemplate([], () => {}, "win32"), []);
});

test("with no window showing, the macOS menu bar offers the way back and the confirmed way out", () => {
  const { macIdleMenuTemplate } = require("../lib/command-menu.cjs");
  const calls = [];
  const menu = macIdleMenuTemplate({ open: () => calls.push("open"), quit: () => calls.push("quit") });
  assert.deepEqual(menu.map((entry) => entry.label), ["OC", "编辑", "窗口"]);
  const open = menu[0].submenu.find((item) => item.label === "打开 OC");
  assert.equal(open.accelerator, "Cmd+N");
  open.click();
  menu[0].submenu.at(-1).click();
  assert.deepEqual(calls, ["open", "quit"]);
  assert.equal(menu[0].submenu.some((item) => item.role === "quit"), false,
    "quitting must pass through the product's confirmation");
});
