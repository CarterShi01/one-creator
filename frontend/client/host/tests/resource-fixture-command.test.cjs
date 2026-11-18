"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { resourceFixtureCommand } = require("../ui-tests/resource-fixture.cjs");

test("Windows resource acceptance reuses the configured OC Python without requiring the py launcher", () => {
  assert.deepEqual(resourceFixtureCommand({ OC_DESKTOP_PYTHON: "C:\\OC build\\python.exe" }, "win32"),
    ["C:\\OC build\\python.exe"]);
  assert.deepEqual(resourceFixtureCommand({}, "win32"), ["py", "-3.12"]);
});

test("an explicit stream fixture command remains authoritative and validated", () => {
  assert.deepEqual(resourceFixtureCommand({
    OC_DESKTOP_PYTHON: "ignored-python",
    OC_STREAM_FIXTURE_EXEC: JSON.stringify(["fixture-python", "-I"]),
  }, "win32"), ["fixture-python", "-I"]);
  assert.throws(() => resourceFixtureCommand({ OC_STREAM_FIXTURE_EXEC: "{}" }, "linux"),
    /OC_STREAM_FIXTURE_EXEC/);
});
