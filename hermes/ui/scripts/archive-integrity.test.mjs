import test from "node:test";
import assert from "node:assert/strict";
import { cpSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { pathToFileURL } from "node:url";
import { verifyArchives } from "./archive-integrity.mjs";

for (const mutation of ["missing", "extra", "tampered", "executable", "symlink"]) {
  test(`archive integrity rejects ${mutation} without executing provenance`, () => {
    const dir = mkdtempSync(join(tmpdir(), "hermes-archive-negative-"));
    const root = pathToFileURL(`${dir}/`);
    try {
      cpSync(new URL("../legacy/", import.meta.url), dir, { recursive: true });
      const path = verifyArchives(root)[0];
      if (mutation === "missing") rmSync(new URL(path, root));
      if (mutation === "extra") writeFileSync(join(dir, "undeclared.txt"), "not declared");
      if (mutation === "tampered") writeFileSync(new URL(path, root), "changed bytes");
      if (mutation === "executable") writeFileSync(join(dir, "active.ts"), "throw new Error('must never execute');");
      if (mutation === "symlink") symlinkSync(new URL(path, root), join(dir, "linked.txt"));
      assert.throws(() => verifyArchives(root));
    } finally {
      rmSync(dir, { recursive: true, force: true });
    }
  });
}

test("manifest declares provenance-only execution policy", () => {
  const manifest = JSON.parse(readFileSync(new URL("../legacy/archive-manifest.json", import.meta.url)));
  assert.equal(manifest.execution, "provenance-only-never-execute");
  assert.deepEqual(verifyArchives(), Object.keys(manifest.sha256).sort());
});