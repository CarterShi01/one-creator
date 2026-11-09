"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { fixture } = require("./common.cjs");

test("native fixture canonicalizes Windows short aliases before constructing installed app paths", (t) => {
  const shortTemp = path.resolve("fixture-profile", "RUNNER~1", "Temp");
  const canonicalTemp = path.resolve("fixture-profile", "runneradmin", "Temp");
  const createdAlias = path.join(shortTemp, "oc-native-lifecycle-fixture");
  const canonicalRoot = path.join(canonicalTemp, "oc-native-lifecycle-fixture");
  const canonicalCalls = [];
  t.mock.method(os, "tmpdir", () => shortTemp);
  t.mock.method(fs.realpathSync, "native", (value) => {
    canonicalCalls.push(value);
    if (value === shortTemp) return canonicalTemp;
    assert.equal(value, createdAlias);
    return canonicalRoot;
  });
  t.mock.method(fs, "mkdtempSync", (prefix) => {
    assert.equal(prefix, path.join(canonicalTemp, "oc-native-lifecycle-"));
    return createdAlias;
  });
  const directories = [];
  t.mock.method(fs, "mkdirSync", (directory, options) => {
    directories.push({ directory, options });
  });
  const writes = [];
  t.mock.method(fs, "writeFileSync", (file, body, options) => {
    writes.push({ file, body, options });
  });

  const work = fixture();
  assert.deepEqual(canonicalCalls, [shortTemp, createdAlias]);
  assert.equal(work.root, canonicalRoot);
  assert.equal(work.stateRoot, path.join(canonicalRoot, "isolated-product"));
  assert(!work.root.includes("RUNNER~1"),
    "An 8.3 alias reaches the installed app URL and can fail exact trusted-frame URL matching.");
  assert.deepEqual(directories, [{ directory: work.stateRoot, options: { mode: 0o700 } }]);
  assert.deepEqual(writes, [{
    file: path.join(work.stateRoot, "user-data-marker"),
    body: "OC native lifecycle preservation marker\n", options: { mode: 0o600 },
  }]);
});
