"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const { closeIntent, dockMenuTemplate, hideWindow, presentForDialog, showHidden } = require("../lib/mac-lifecycle.cjs");

test("closing the last window hides it on macOS and still asks on Windows", () => {
  assert.equal(closeIntent({ platform: "darwin" }), "hide");
  assert.equal(closeIntent({ platform: "win32" }), "ask");
  // One of several windows simply closes, everywhere.
  assert.equal(closeIntent({ platform: "darwin", windowCount: 2 }), "close");
  assert.equal(closeIntent({ platform: "win32", windowCount: 2 }), "close");
  // Quitting asks on both, however many windows there are.
  assert.equal(closeIntent({ platform: "darwin", all: true, windowCount: 3 }), "ask");
  assert.equal(closeIntent({ platform: "win32", all: true }), "ask");
  // Once the decision to quit is made, nothing is intercepted again.
  assert.equal(closeIntent({ platform: "darwin", quitting: true }), "close");
  assert.equal(closeIntent({ platform: "win32", quitting: true, all: true }), "close");
});

function fakeWindow(state = {}) {
  const window = new EventEmitter();
  Object.assign(window, { fullScreen: false, visible: true, destroyed: false, calls: [], ...state });
  window.isDestroyed = () => window.destroyed;
  window.isFullScreen = () => window.fullScreen;
  window.isVisible = () => window.visible;
  window.hide = () => { window.visible = false; window.calls.push("hide"); };
  window.show = () => { window.visible = true; window.calls.push("show"); };
  window.setFullScreen = (value) => { window.calls.push(`fullscreen:${value}`); };
  return window;
}

test("a full-screen window leaves its space before it is hidden", () => {
  const plain = fakeWindow();
  hideWindow(plain);
  assert.deepEqual(plain.calls, ["hide"]);
  const full = fakeWindow({ fullScreen: true });
  hideWindow(full);
  assert.deepEqual(full.calls, ["fullscreen:false"]);
  full.emit("leave-full-screen");
  assert.deepEqual(full.calls, ["fullscreen:false", "hide"]);
  const gone = fakeWindow({ destroyed: true });
  hideWindow(gone);
  hideWindow(null);
  assert.deepEqual(gone.calls, []);
});

test("a quit question is never attached to a window nobody can see", () => {
  const hidden = fakeWindow({ visible: false });
  presentForDialog(hidden, "darwin");
  assert.deepEqual(hidden.calls, ["show"]);
  const windows = fakeWindow({ visible: false });
  presentForDialog(windows, "win32");
  assert.deepEqual(windows.calls, [], "Windows keeps its current behaviour");
  presentForDialog(null, "darwin");
});

test("coming back from the Dock brings back every hidden window, on macOS only", () => {
  const windows = [fakeWindow({ visible: false }), fakeWindow({ visible: true }), fakeWindow({ visible: false, destroyed: true })];
  showHidden(windows, "win32");
  assert.deepEqual(windows.map((window) => window.calls), [[], [], []]);
  showHidden(windows, "darwin");
  assert.deepEqual(windows.map((window) => window.calls), [["show"], [], []]);
});

test("the Dock menu carries the tray's entries and leaves Quit to the system", () => {
  const calls = [];
  const menu = dockMenuTemplate({ resume: () => calls.push("resume"), connection: () => calls.push("connection"),
    updates: () => calls.push("updates") });
  assert.deepEqual(menu.map((item) => item.label), ["打开 OC", "连接", "检查 OC 应用更新…"]);
  for (const item of menu) item.click();
  assert.deepEqual(calls, ["resume", "connection", "updates"]);
});

test("the main process keeps the tray for Windows and waits for the interface before answering the Dock", () => {
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.match(main, /app\.on\("activate", \(\) => \{ if \(interfaceReady\) resumeWindow\(\); \}\)/);
  assert.match(main, /if \(process\.platform === "darwin"\) \{\n    \/\/ The Dock icon is the way back/);
  assert.match(main, /tray = new Tray\(/);
  assert.match(main, /app\.dock\?\.setMenu\(/);
  assert.match(main, /if \(intent === "hide"\) \{ hideToDock\(window\); return; \}/);
});
