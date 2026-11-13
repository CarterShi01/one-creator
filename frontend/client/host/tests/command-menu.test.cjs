"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { commandMetadata, commandMenuTemplate, HOST_COMMANDS } = require("../lib/command-menu.cjs");

test("the native menu consumes the same ID label shortcut and availability without executable metadata", () => {
  const commands = commandMetadata([
    { id: "app.palette", label: "前往", group: "view", shortcut: "Mod+K", enabled: true },
    { id: "navigate.work", label: "工作", group: "navigation", enabled: true },
    { id: "work.new-task", label: "新建任务", group: "surface", enabled: false },
  ]);
  const invoked = [], menu = commandMenuTemplate(commands, (id) => invoked.push(id));
  assert.equal(menu[0].submenu[0].accelerator, "CmdOrCtrl+K");
  assert.equal(menu[1].submenu[0].enabled, false);
  menu[0].submenu[0].click();
  assert.deepEqual(invoked, ["app.palette"]);
  assert.equal(menu[0].submenu[1].submenu[0].id, "navigate.work");
  assert.equal(HOST_COMMANDS.has("shell.exec"), false);
  for (const invalid of [
    [{ ...commands[0], run: "arbitrary host code" }],
    [{ ...commands[0], label: "line\ninjected" }],
    [{ ...commands[0], shortcut: "malformed+binding" }],
    [commands[0], commands[0]],
  ]) assert.throws(() => commandMetadata(invalid));
});
