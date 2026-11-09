"use strict";

const path = require("node:path");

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
  const command = runtimeCommand({
    packaged: true, resourcesPath: "resources", python: "untrusted-system-python",
    environment: { PATH: "/bin", PYTHONHOME: "/elsewhere", PYTHONPATH: "/evil", VIRTUAL_ENV: "/venv" },
  });
  const runtime = path.join("resources", "runtime");
  assert.equal(command.file, process.platform === "win32"
    ? path.join(runtime, "python", "python.exe") : path.join(runtime, "python", "bin", "python3"));
  assert.deepEqual(command.args, ["-s", "-m", "desktop.runtime"]);
  assert.equal(command.file.includes("untrusted"), false);
  assert.equal(command.env.PYTHONHOME, undefined);
  assert.equal(command.env.VIRTUAL_ENV, undefined);
  assert.equal(command.env.PATH, "/bin");
  assert.equal(command.env.OC_NATIVE_RUNTIME, runtime);
  assert.deepEqual(command.env.PYTHONPATH.split(path.delimiter), [
    path.join(runtime, "facade"), path.join(runtime, "product"), path.join(runtime, "envs", "core"),
  ]);
});

test("development explicitly reuses the repository module", () => {
  assert.deepEqual(runtimeCommand({ packaged: false }).args, ["-m", "desktop.runtime"]);
});
