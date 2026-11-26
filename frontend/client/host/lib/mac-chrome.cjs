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

/**
 * Windows draws its window buttons (minimise, maximise, close) as an overlay
 * band over the top-right corner. The band is as tall as the header of the
 * screen that is showing, less the header's 1px bottom line, so the buttons
 * sit inside the header and the line runs on under them.
 */
function titleBarOverlayHeight(route) {
  return HEADER_HEIGHTS[screenOf(route)] - 1;
}

/** Window options that only macOS takes; empty elsewhere. */
function macWindowOptions(route, platform = process.platform) {
  if (platform !== "darwin") return {};
  return { titleBarStyle: "hiddenInset", trafficLightPosition: trafficLightPosition(route) };
}

/** Keep the buttons on the header as the window moves between the two screens. */
function followHeader(window, platform = process.platform) {
  if (platform !== "darwin" && platform !== "win32") return;
  const place = (_event, url) => {
    if (window.isDestroyed()) return;
    if (platform === "darwin") window.setWindowButtonPosition(trafficLightPosition(url));
    else if (typeof window.setTitleBarOverlay === "function") window.setTitleBarOverlay({ height: titleBarOverlayHeight(url) });
  };
  window.webContents.on("did-navigate", place);
  window.webContents.on("did-navigate-in-page", place);
}

/**
 * In full screen macOS takes its window buttons away, so the interface can have
 * its corner back. Tell the page whenever that changes; it asks once by itself
 * when it starts (the "oc:window-state" request in the main process).
 */
function reportFullScreen(window, platform = process.platform) {
  if (platform !== "darwin") return;
  const report = () => {
    if (!window.isDestroyed()) window.webContents.send("oc:window-state", { fullScreen: window.isFullScreen() });
  };
  window.on("enter-full-screen", report);
  window.on("leave-full-screen", report);
}

module.exports = { HEADER_HEIGHTS, followHeader, macWindowOptions, reportFullScreen, screenOf, titleBarOverlayHeight, trafficLightPosition };
