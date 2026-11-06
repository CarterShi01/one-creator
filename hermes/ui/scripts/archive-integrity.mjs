import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync, readdirSync } from "node:fs";

export function verifyArchives(root = new URL("../legacy/", import.meta.url)) {
  const manifest = JSON.parse(readFileSync(new URL("archive-manifest.json", root), "utf8"));
  assert.equal(manifest.schema_version, 1);
  assert.equal(manifest.execution, "provenance-only-never-execute");
  const expected = Object.keys(manifest.sha256).sort();
  assert.ok(expected.length > 0);
  const actual = [];
  function walk(dir, prefix = "") {
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
      const path = prefix + entry.name;
      assert.ok(!entry.isSymbolicLink(), `archive symlink denied: ${path}`);
      if (entry.isDirectory()) walk(new URL(`${entry.name}/`, dir), `${path}/`);
      else {
        assert.ok(entry.isFile(), `non-file archive denied: ${path}`);
        assert.ok(!/\.(?:[cm]?[jt]sx?)$/i.test(path), `executable archive denied: ${path}`);
        if (path.endsWith(".txt")) actual.push(path);
        else assert.ok(["README.md", "archive-manifest.json"].includes(path), `undeclared archive: ${path}`);
      }
    }
  }
  walk(root);
  assert.deepEqual(actual.sort(), expected, "archive manifest membership mismatch");
  for (const path of expected) {
    assert.ok(!path.includes("\\") && !path.split("/").some((part) => ["", ".", ".."].includes(part)));
    assert.ok(path.endsWith(".txt"));
    assert.match(manifest.sha256[path], /^[a-f0-9]{64}$/);
    const bytes = readFileSync(new URL(path, root));
    assert.equal(createHash("sha256").update(bytes).digest("hex"), manifest.sha256[path], `archive hash mismatch: ${path}`);
  }
  return expected;
}