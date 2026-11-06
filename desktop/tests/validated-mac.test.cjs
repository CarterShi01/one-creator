"use strict";
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { treeManifest, assertArchitecture, baseline } = require("../scripts/package-validated-mac.cjs");

test("validated Mac baselines pin actual native acceptance and separate architecture archives", () => {
  assert.equal(baseline.run, "42246580152");
  assert.match(baseline.revision, /^[a-f0-9]{40}$/);
  assert.notEqual(baseline.archives.x64.sha256, baseline.archives.arm64.sha256);
  for (const entry of Object.values(baseline.archives)) assert.match(entry.sha256, /^[a-f0-9]{64}$/);
});

test("native inventories detect changed binary bytes and reject the other CPU architecture", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-native-inventory-"));
  try {
    const file = path.join(root, "native");
    const bytes = Buffer.alloc(32);
    bytes.writeUInt32LE(0xfeedfacf, 0);
    bytes.writeUInt32LE(0x01000007, 4);
    fs.writeFileSync(file, bytes);
    const before = treeManifest(root, true);
    assert.equal(Object.keys(before).length, 1);
    assertArchitecture(file, "x64");
    assert.throws(() => assertArchitecture(file, "arm64"), /Wrong native CPU/);
    bytes[20] = 1;
    fs.writeFileSync(file, bytes);
    assert.notDeepEqual(treeManifest(root, true), before);
  } finally { fs.rmSync(root, { recursive: true, force: true }); }
});
