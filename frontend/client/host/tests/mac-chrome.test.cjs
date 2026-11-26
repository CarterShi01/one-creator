"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const { HEADER_HEIGHTS, followHeader, macWindowOptions, screenOf, titleBarOverlayHeight, trafficLightPosition } = require("../lib/mac-chrome.cjs");

test("the macOS window buttons are centred on the header of the screen that is showing", () => {
  assert.equal(screenOf("/connect?auto=1"), "connection");
  assert.equal(screenOf("oc-app://workspace/connect"), "connection");
  assert.equal(screenOf("oc-app://workspace/cockpit?surface=work"), "workspace");
  assert.equal(screenOf("not a url at all"), "workspace");
  for (const [route, screen] of [["/connect", "connection"], ["/cockpit", "workspace"]]) {
    const position = trafficLightPosition(route);
    assert.equal(position.y * 2 + 16, HEADER_HEIGHTS[screen]);
    assert.equal(position.x, 14);
  }
});

test("the header heights are the ones the two stylesheets use", () => {
  const client = path.join(__dirname, "..", "..", "src");
  const connection = fs.readFileSync(path.join(client, "connection", "connection.css"), "utf8");
  const shell = fs.readFileSync(path.join(client, "app", "shell", "desktop-workspace-shell.css"), "utf8");
  assert.match(connection, new RegExp(`\\.oc-connection__header \\{[^}]*height: ${HEADER_HEIGHTS.connection}px`));
  assert.match(shell, new RegExp(`\\.oc-desktop-workspace__header \\{[^}]*min-height: ${HEADER_HEIGHTS.workspace}px`));
  assert.match(shell, new RegExp(`grid-template-rows: ${HEADER_HEIGHTS.workspace}px`));
});

test("only macOS takes the inset title bar; Windows options are untouched", () => {
  assert.deepEqual(macWindowOptions("/cockpit", "win32"), {});
  assert.deepEqual(macWindowOptions("/cockpit", "linux"), {});
  assert.deepEqual(macWindowOptions("/connect", "darwin"),
    { titleBarStyle: "hiddenInset", trafficLightPosition: trafficLightPosition("/connect") });
});

test("the buttons follow navigation between the two screens, and never touch a destroyed window", () => {
  const placed = [];
  const window = { webContents: new EventEmitter(), destroyed: false,
    isDestroyed() { return this.destroyed; }, setWindowButtonPosition: (value) => placed.push(value) };
  followHeader(window, "linux");
  assert.equal(window.webContents.listenerCount("did-navigate"), 0);
  followHeader(window, "darwin");
  window.webContents.emit("did-navigate", {}, "oc-app://workspace/connect");
  window.webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/cockpit");
  assert.deepEqual(placed, [trafficLightPosition("/connect"), trafficLightPosition("/cockpit")]);
  window.destroyed = true;
  window.webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/connect");
  assert.equal(placed.length, 2);
});

test("the Windows button band is as tall as the header showing, so the buttons line up with it", () => {
  // Inside the header; its 1px bottom line runs on under the buttons.
  assert.equal(titleBarOverlayHeight("oc-app://workspace/cockpit?v=work"), HEADER_HEIGHTS.workspace - 1);
  assert.equal(titleBarOverlayHeight("/connect"), HEADER_HEIGHTS.connection - 1);
  const heights = [];
  const window = { webContents: new EventEmitter(), destroyed: false, isDestroyed() { return this.destroyed; },
    setTitleBarOverlay: (value) => heights.push(value), setWindowButtonPosition: () => assert.fail("not on Windows") };
  followHeader(window, "win32");
  window.webContents.emit("did-navigate", {}, "oc-app://workspace/connect");
  window.webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/cockpit");
  assert.deepEqual(heights, [{ height: HEADER_HEIGHTS.connection - 1 }, { height: HEADER_HEIGHTS.workspace - 1 }]);
  // The window is created with the band of the screen it opens on, not a fixed height.
  const main = fs.readFileSync(path.join(__dirname, "..", "main.cjs"), "utf8");
  assert.match(main, /titleBarOverlay: \{[^}]*height: titleBarOverlayHeight\(route\)/);
});

test("the workspace leaves room for the macOS buttons and gives the window a strip to be moved by", () => {
  const client = path.join(__dirname, "..", "..", "src");
  const shell = fs.readFileSync(path.join(client, "app", "shell", "desktop-workspace-shell.css"), "utf8");
  const darwin = shell.split("\n").filter((line) => line.includes('data-platform="darwin"'));
  assert(darwin.some((line) => /__identity \{ -webkit-app-region: drag; \}/.test(line)));
  assert(darwin.some((line) => /__header \{ -webkit-app-region: drag; \}/.test(line)));
  assert(darwin.some((line) => /__header > \* \{ -webkit-app-region: no-drag; \}/.test(line)));
  // Room for the buttons is kept only while macOS shows them: never in full screen. The top strip of the
  // sidebar is the buttons' own and the host mark sits below it; collapsed, the mark steps aside.
  const corner = darwin.filter((line) => /padding-left|padding-top|display: none|visibility: hidden|grid-template-rows/.test(line));
  assert.equal(corner.length, 4);
  assert(corner.every((line) => line.startsWith("html:not([data-oc-fullscreen]) ")));
  assert(corner.some((line) => /:not\(\[data-sidebar-collapsed="true"\]\) \.oc-desktop-workspace__identity \{ align-items: start; padding-top: 40px; \}/.test(line)));
  assert(corner.some((line) => /data-sidebar-collapsed="true"\] \.oc-desktop-workspace__header \{ padding-left: 36px; \}/.test(line)));
  assert(corner.some((line) => /data-sidebar-collapsed="true"\] \.oc-desktop-workspace__identity \.oc-host-mark \{ visibility: hidden; \}/.test(line)));
  const connection = fs.readFileSync(path.join(client, "connection", "connection.css"), "utf8");
  assert(connection.includes('html:not([data-oc-fullscreen]) .oc-connection[data-platform="darwin"] .oc-connection__header { padding-left: 88px; }'));
  // The Windows rules are the ones that were there before.
  assert(shell.includes('.oc-desktop-workspace[data-platform="win32"] .oc-desktop-workspace__header { padding-right: 148px; }'));
  assert(connection.includes('.oc-connection[data-platform="win32"] .oc-connection__header { padding-right: 156px; }'));
  // Drag regions are a macOS matter here: scoped to the platform, or on the strip only macOS renders.
  assert.equal(shell.split("\n").filter((line) => line.includes("app-region")
    && !line.includes('data-platform="darwin"') && !line.includes(".oc-mac-drag-strip")).length, 0,
    "Windows keeps its current behaviour");
  const application = fs.readFileSync(path.join(client, "App.tsx"), "utf8");
  assert.match(application, /host\?\.platform === "darwin" \? <div className="oc-mac-drag-strip"/);
  // Only a Mac listens for full screen; the attribute is never set anywhere else.
  const entry = fs.readFileSync(path.join(client, "main.tsx"), "utf8");
  assert.match(entry, /if \(host\?\.platform === "darwin" && host\.windowState\) \{/);
});

test("the page is told when a macOS window enters or leaves full screen, and only then", () => {
  const { reportFullScreen } = require("../lib/mac-chrome.cjs");
  const sent = [];
  const window = Object.assign(new EventEmitter(), { full: false, destroyed: false,
    isDestroyed() { return this.destroyed; }, isFullScreen() { return this.full; },
    webContents: { send: (channel, value) => sent.push([channel, value]) } });
  reportFullScreen(window, "win32");
  assert.equal(window.listenerCount("enter-full-screen"), 0, "Windows keeps its current behaviour");
  reportFullScreen(window, "darwin");
  window.full = true; window.emit("enter-full-screen");
  window.full = false; window.emit("leave-full-screen");
  assert.deepEqual(sent, [["oc:window-state", { fullScreen: true }], ["oc:window-state", { fullScreen: false }]]);
  window.destroyed = true; window.emit("enter-full-screen");
  assert.equal(sent.length, 2);
});
