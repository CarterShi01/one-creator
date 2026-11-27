"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { MAX_CLIPBOARD_TEXT, writeClipboard } = require("../lib/clipboard.cjs");

test("native clipboard writes bounded text without renderer focus", () => {
  const writes = [];
  assert.deepEqual(writeClipboard({ writeText: (value) => writes.push(value) }, "oc://agent/ready"),
    { written: true });
  assert.deepEqual(writes, ["oc://agent/ready"]);
  for (const value of [null, { text: "private" }, "x".repeat(MAX_CLIPBOARD_TEXT + 1)]) {
    assert.throws(() => writeClipboard({ writeText() {} }, value), TypeError);
  }
});
