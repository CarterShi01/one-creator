"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { DEFAULT_WINDOW_COLORS, applyWindowColors, windowColorOptions, windowColors } = require("../lib/window-colors.cjs");

test("only three #rrggbb colours are accepted from the page", () => {
  assert.deepEqual(windowColors({ background: "#191816", header: "#1F1E1B", symbol: "#ece8e0" }),
    { background: "#191816", header: "#1f1e1b", symbol: "#ece8e0" });
  for (const value of [null, "#fff", [], {}, { background: "#191816", header: "#1f1e1b" },
    { background: "red", header: "#1f1e1b", symbol: "#ece8e0" },
    { background: "#191816", header: "#1f1e1b", symbol: "#ece8e0", extra: "#000000" },
    { background: "#191816; x", header: "#1f1e1b", symbol: "#ece8e0" }]) {
    assert.equal(windowColors(value), null);
  }
  assert.deepEqual(windowColors(DEFAULT_WINDOW_COLORS), DEFAULT_WINDOW_COLORS);
});

test("the title bar overlay is coloured only on Windows", () => {
  assert.deepEqual(windowColorOptions(DEFAULT_WINDOW_COLORS, "darwin"), { backgroundColor: "#f5f3ee" });
  assert.deepEqual(windowColorOptions(DEFAULT_WINDOW_COLORS, "win32"),
    { backgroundColor: "#f5f3ee", titleBarOverlay: { color: "#fffefc", symbolColor: "#23211d" } });
  const calls = [];
  const window = { isDestroyed: () => false, setBackgroundColor: (value) => calls.push(["background", value]),
    setTitleBarOverlay: (value) => calls.push(["overlay", value]) };
  applyWindowColors(window, DEFAULT_WINDOW_COLORS, "linux");
  applyWindowColors(window, DEFAULT_WINDOW_COLORS, "win32");
  assert.deepEqual(calls, [["background", "#f5f3ee"], ["background", "#f5f3ee"], ["overlay", { color: "#fffefc", symbolColor: "#23211d" }]]);
  applyWindowColors({ isDestroyed: () => true }, DEFAULT_WINDOW_COLORS, "win32");
});
