"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { contentBounds } = require("../lib/layout.cjs");
test("shared desktop UI gets one full-width work surface under the native titlebar", () => {
  assert.deepEqual(contentBounds(1360, 940), { x: 0, y: 48, width: 1360, height: 892 });
  assert.deepEqual(contentBounds(900, 640), { x: 0, y: 48, width: 900, height: 592 });
  assert.deepEqual(contentBounds(200, 40), { x: 0, y: 40, width: 200, height: 0 });
  for (const value of [0, -1, NaN, Infinity, 1.5, "900"]) assert.throws(() => contentBounds(value, 640));
});
