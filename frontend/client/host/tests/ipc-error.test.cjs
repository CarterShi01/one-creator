"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const { userFacingIpcError } = require("../lib/ipc-error.cjs");

test("native errors never expose Electron IPC channel names", () => {
  const error = userFacingIpcError(new Error("Error invoking remote method 'oc:invoke': Error: 请稍后再试。"));
  assert.equal(error.message, "请稍后再试。");
  assert.doesNotMatch(error.message, /oc:invoke|remote method/);
  assert.equal(userFacingIpcError(null).message, "操作没有完成，请重试。");
});

test("the sandboxed preload has no application-local require", () => {
  const source = fs.readFileSync(path.join(__dirname, "..", "preload.cjs"), "utf8");
  assert.doesNotMatch(source, /require\(["']\.{1,2}\//);
});
