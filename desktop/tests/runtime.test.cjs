"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { EventEmitter } = require("node:events");
const { PassThrough } = require("node:stream");
const { invokeRuntime, runtimeCommand } = require("../lib/runtime.cjs");

function fixture(output, code = 0) {
  let captured;
  const spawnProcess = (file, args, options) => {
    captured = { file, args, options, request: "" };
    const child = new EventEmitter();
    child.stdin = new PassThrough();
    child.stdout = new PassThrough();
    child.stderr = new PassThrough();
    child.kill = () => { child.emit("close", null); };
    child.stdin.on("data", (chunk) => { captured.request += chunk; });
    child.stdin.on("finish", () => {
      child.stderr.end("provider-token-must-not-leak");
      child.stdout.end(output);
      setImmediate(() => child.emit("close", code));
    });
    return child;
  };
  return { spawnProcess, captured: () => captured };
}

test("runtime receives bounded stdin JSON with no shell or secret arguments", async () => {
  const fake = fixture(JSON.stringify({ ok: true, result: { phase: "unconfigured" } }));
  const result = await invokeRuntime({ file: "runtime", args: [] }, { action: "status" }, fake);
  assert.equal(result.phase, "unconfigured");
  assert.deepEqual(fake.captured().args, []);
  assert.equal(fake.captured().options.shell, false);
  assert.deepEqual(JSON.parse(fake.captured().request), { action: "status" });
});

test("failed, malformed and success-shaped nonzero responses cannot become success", async () => {
  for (const [output, code] of [
    ["raw credentials", 0], ["{}", 0],
    [JSON.stringify({ ok: true, result: {} }), 1],
    [JSON.stringify({ ok: false, error: { message: "Authorization is pending" } }), 75],
    [JSON.stringify({ ok: true, result: [] }), 0],
  ]) {
    await assert.rejects(invokeRuntime({ file: "runtime", args: [] }, {}, fixture(output, code)), (error) => {
      assert.equal(error.message.includes("provider-token"), false);
      assert.equal(error.message.includes("raw credentials"), false);
      return true;
    });
  }
});

test("packaged applications use their bundled runtime, not system Python", () => {
  const command = runtimeCommand({ packaged: true, resourcesPath: "resources", python: "untrusted-system-python" });
  assert.ok(command.file.includes("oc-runtime"));
  assert.deepEqual(command.args, []);
  assert.equal(command.file.includes("untrusted"), false);
});

test("development explicitly reuses the repository module", () => {
  assert.deepEqual(runtimeCommand({ packaged: false }).args, ["-m", "desktop.runtime"]);
});
