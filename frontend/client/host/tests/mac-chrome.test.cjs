"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const fs = require("node:fs");
const path = require("node:path");
const { HEADER_HEIGHTS, followHeader, macWindowOptions, screenOf, trafficLightPosition } = require("../lib/mac-chrome.cjs");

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
  followHeader(window, "win32");
  assert.equal(window.webContents.listenerCount("did-navigate"), 0);
  followHeader(window, "darwin");
  window.webContents.emit("did-navigate", {}, "oc-app://workspace/connect");
  window.webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/cockpit");
  assert.deepEqual(placed, [trafficLightPosition("/connect"), trafficLightPosition("/cockpit")]);
  window.destroyed = true;
  window.webContents.emit("did-navigate-in-page", {}, "oc-app://workspace/connect");
  assert.equal(placed.length, 2);
});

test("the workspace leaves room for the macOS buttons and gives the window a strip to be moved by", () => {
  const shell = fs.readFileSync(path.join(__dirname, "..", "..", "src", "app", "shell", "desktop-workspace-shell.css"), "utf8");
  const darwin = shell.split("\n").filter((line) => line.includes('data-platform="darwin"'));
  assert(darwin.some((line) => /__identity \{[^}]*padding-left: 84px[^}]*-webkit-app-region: drag/.test(line)));
  assert(darwin.some((line) => /__header \{ -webkit-app-region: drag; \}/.test(line)));
  assert(darwin.some((line) => /__header > \* \{ -webkit-app-region: no-drag; \}/.test(line)));
  assert(darwin.some((line) => /data-sidebar-collapsed="true"\] \.oc-desktop-workspace__header \{ padding-left: 36px; \}/.test(line)));
  // The Windows rule is the one that was there before.
  assert(shell.includes('.oc-desktop-workspace[data-platform="win32"] .oc-desktop-workspace__header { padding-right: 148px; }'));
  // Drag regions are a macOS matter here: scoped to the platform, or on the strip only macOS renders.
  assert.equal(shell.split("\n").filter((line) => line.includes("app-region")
    && !line.includes('data-platform="darwin"') && !line.includes(".oc-mac-drag-strip")).length, 0,
    "Windows keeps its current behaviour");
  const application = fs.readFileSync(path.join(__dirname, "..", "..", "src", "App.tsx"), "utf8");
  assert.match(application, /host\?\.platform === "darwin" \? <div className="oc-mac-drag-strip"/);
});
