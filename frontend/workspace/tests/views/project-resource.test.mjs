import test from "node:test";
import assert from "node:assert/strict";
import { projectResourceReadRequest } from "../../src/query/views/authority.ts";

test("Project Resource reads preserve nested and encoded refs without accepting hidden or traversal", () => {
  for (const tail of ["promotions/candidate.md", "notes/%E4%B8%AD%E6%96%87.md", "nested/result.json",
    "interviews/2026/summary.csv", "design/raw.bin", "%E8%AE%BF%E8%B0%88/%E7%BB%93%E8%AE%BA.md"]) {
    const ref = `project://demo/context/${tail}`;
    const checked = projectResourceReadRequest(new URL(`https://oc.test/?ref=${encodeURIComponent(ref)}`), "demo");
    assert.equal(checked.ref, ref);
  }
  for (const tail of ["../secret.md", "%2e%2e/secret.md", "a%2fb.md", ".oc-meta/receipt.md",
    "a/.hidden.md", "a/%252e.md", "a//b.md", "a.md?secret=1"]) {
    const ref = `project://demo/context/${tail}`;
    assert.deepEqual(projectResourceReadRequest(new URL(`https://oc.test/?ref=${encodeURIComponent(ref)}`), "demo"), { error: "not_found" });
  }
});
