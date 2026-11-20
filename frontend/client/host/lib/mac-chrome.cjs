"use strict";

// macOS keeps its native window buttons (close, minimise, zoom) inside the
// client area: the window has no title bar of its own. The two screens of the
// client have headers of different heights, so the buttons are centred on the
// header of the screen that is showing.

const { APP_ORIGIN } = require("./app-protocol.cjs");

/** Header heights of the two screens, as their stylesheets define them. */
const HEADER_HEIGHTS = Object.freeze({ connection: 48, workspace: 40 });
/** Height of the native button row, and the left inset that matches the system's own. */
const BUTTON_ROW = 16;
const BUTTON_INSET = 14;

function screenOf(route) {
  let pathname = "";
  try { pathname = new URL(route, APP_ORIGIN).pathname; } catch { /* an unknown address shows the workspace header */ }
  return pathname === "/connect" ? "connection" : "workspace";
}

/** Where the native window buttons go for the screen at this address. */
function trafficLightPosition(route) {
  const header = HEADER_HEIGHTS[screenOf(route)];
  return { x: BUTTON_INSET, y: Math.round((header - BUTTON_ROW) / 2) };
}

/** Window options that only macOS takes; empty elsewhere. */
function macWindowOptions(route, platform = process.platform) {
  if (platform !== "darwin") return {};
  return { titleBarStyle: "hiddenInset", trafficLightPosition: trafficLightPosition(route) };
}

/** Keep the buttons centred as the window moves between the two screens. */
function followHeader(window, platform = process.platform) {
  if (platform !== "darwin") return;
  const place = (_event, url) => {
    if (!window.isDestroyed()) window.setWindowButtonPosition(trafficLightPosition(url));
  };
  window.webContents.on("did-navigate", place);
  window.webContents.on("did-navigate-in-page", place);
}

module.exports = { HEADER_HEIGHTS, followHeader, macWindowOptions, screenOf, trafficLightPosition };
