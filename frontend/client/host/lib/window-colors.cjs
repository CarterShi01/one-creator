"use strict";

// The window behind the interface and, on Windows, the strip that holds the
// native window buttons take the colours of the palette the person chose
// (系统 › 设置 › 外观). The page sends them whenever its palette changes.

/** Before any page has said otherwise: the default palette, 暖白. */
const DEFAULT_WINDOW_COLORS = Object.freeze({ background: "#f5f3ee", header: "#fffefc", symbol: "#23211d" });
const HEX = /^#[0-9a-f]{6}$/i;

/** Three #rrggbb colours, or null for anything else. */
function windowColors(value) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  const keys = Object.keys(value);
  if (keys.length !== 3 || !["background", "header", "symbol"].every((key) => keys.includes(key))) return null;
  if (![value.background, value.header, value.symbol].every((color) => typeof color === "string" && HEX.test(color))) return null;
  return Object.freeze({ background: value.background.toLowerCase(), header: value.header.toLowerCase(), symbol: value.symbol.toLowerCase() });
}

/** Window options for the colours; the title bar overlay exists only on Windows. */
function windowColorOptions(colors, platform = process.platform) {
  return {
    backgroundColor: colors.background,
    ...(platform === "win32" ? { titleBarOverlay: { color: colors.header, symbolColor: colors.symbol } } : {}),
  };
}

function applyWindowColors(window, colors, platform = process.platform) {
  if (window.isDestroyed()) return;
  window.setBackgroundColor(colors.background);
  if (platform === "win32" && typeof window.setTitleBarOverlay === "function") {
    window.setTitleBarOverlay({ color: colors.header, symbolColor: colors.symbol });
  }
}

module.exports = { DEFAULT_WINDOW_COLORS, applyWindowColors, windowColorOptions, windowColors };
