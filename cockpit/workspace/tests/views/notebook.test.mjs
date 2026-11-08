import assert from "node:assert/strict";
import test from "node:test";

import {
  notebookCaptureResult,
  notebookIndexEntries,
  notebookReadResult,
} from "../../src/query/views/notebook.ts";

test("Notebook Authority metadata is translated from native path fields", () => {
  assert.deepEqual(notebookIndexEntries([
    { ref: "notebook://daily/one.md", path: "daily/one.md", bytes: 42, mtime_ns: 7 },
    { path: "" },
  ]), [{
    name: "daily/one.md", ref: "notebook://daily/one.md", bytes: 42, mtime_ns: 7,
  }]);
});

test("Notebook Authority bodies keep empty content and truncation evidence", () => {
  assert.deepEqual(notebookReadResult({
    ref: "notebook://daily/empty.md", path: "daily/empty.md", body: "",
    bytes: 24_000, returned_bytes: 20_000, truncated: true,
  }), {
    ref: "notebook://daily/empty.md", file: "daily/empty.md", content: "",
    bytes: 24_000, returned_bytes: 20_000, truncated: true,
  });
});

test("Notebook capture accepts the native result without reporting a completed write as rejected", () => {
  assert.deepEqual(notebookCaptureResult({
    ref: "notebook://inbox/one.md", path: "inbox/one.md", bytes: 12,
  }), { ref: "notebook://inbox/one.md", relpath: "inbox/one.md", bytes: 12 });
  assert.equal(notebookCaptureResult({ ok: false, relpath: "inbox/bad.md" }), null);
});
