"use strict";

// On macOS a window that is closed does not take the application with it: OC
// stays in the Dock, the OC on this computer keeps running and notifications
// keep arriving. Only quitting (Cmd+Q, the menu, the Dock) asks what to stop.

/**
 * What closing a window means.
 *   "close" - let the window close; nothing else changes.
 *   "hide"  - keep the last window, out of sight; the application stays in the Dock.
 *   "ask"   - the person is leaving OC: go through the quit confirmation.
 */
function closeIntent({ platform = process.platform, quitting = false, all = false, windowCount = 1 } = {}) {
  if (quitting) return "close";
  if (!all && windowCount > 1) return "close";
  if (!all && platform === "darwin") return "hide";
  return "ask";
}

/** Put a window out of sight. A full-screen window leaves its own space first. */
function hideWindow(window) {
  if (!window || window.isDestroyed()) return;
  if (window.isFullScreen()) {
    window.once("leave-full-screen", () => { if (!window.isDestroyed()) window.hide(); });
    window.setFullScreen(false);
  } else window.hide();
}

/** Coming back from the Dock brings back every window that was put out of sight, not only one. */
function showHidden(windows, platform = process.platform) {
  if (platform !== "darwin") return;
  for (const window of windows) if (!window.isDestroyed() && !window.isVisible()) window.show();
}

/** A dialog attached to a hidden window cannot be seen on macOS: show the window first. */
function presentForDialog(window, platform = process.platform) {
  if (platform === "darwin" && window && !window.isDestroyed() && !window.isVisible()) window.show();
}

/** The Dock menu carries what the Windows tray menu carries; the system adds Quit itself. */
function dockMenuTemplate({ resume, connection, updates }) {
  return [
    { label: "打开 OC", click: resume },
    { label: "连接", click: connection },
    { label: "检查 OC 应用更新…", click: updates },
  ];
}

module.exports = { closeIntent, dockMenuTemplate, hideWindow, presentForDialog, showHidden };
