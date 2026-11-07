"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const { contentBounds } = require("../lib/layout.cjs");
test("remote views never cover the native connection and account chrome", () => {
  assert.deepEqual(contentBounds(1360, 940), { x: 240, y: 76, width: 1120, height: 864 });
  assert.deepEqual(contentBounds(900, 640), { x: 240, y: 76, width: 660, height: 564 });
  assert.deepEqual(contentBounds(200, 60), { x: 200, y: 60, width: 0, height: 0 });
  for (const value of [0, -1, NaN, Infinity, 1.5, "900"]) assert.throws(() => contentBounds(value, 640));
});
