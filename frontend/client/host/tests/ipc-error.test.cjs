"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { userFacingIpcError } = require("../lib/ipc-error.cjs");

test("native errors never expose Electron IPC channel names", () => {
  const error = userFacingIpcError(new Error("Error invoking remote method 'oc:invoke': Error: 请稍后再试。"));
  assert.equal(error.message, "请稍后再试。");
  assert.doesNotMatch(error.message, /oc:invoke|remote method/);
  assert.equal(userFacingIpcError(null).message, "操作没有完成，请重试。");
});
