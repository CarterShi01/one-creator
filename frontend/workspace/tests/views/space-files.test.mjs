import assert from "node:assert/strict";
import test from "node:test";

import {
  bytesToBase64, commitSpaceImport, localSpacePath, normalizeImportPreview, normalizeImportReceipt, normalizeSpaceHistory, normalizeSpaceTree,
  previewSpaceImport, readSpaceFile, readSpaceHistory, readSpaceTree, readSpaceVersion,
  restoreSpaceVersion, sizeLabel, spaceArea, spaceExportPath, spaceFileEditable, spacePath, spaceProject,
} from "../../src/query/views/space-files.ts";

function recorder(answer = {}) {
  const calls = [];
  return {
    calls,
    reader: {
      get: async (path) => { calls.push({ method: "GET", path }); return answer; },
      post: async (path, body) => { calls.push({ method: "POST", path, body }); return answer; },
      account: async () => ({}),
    },
  };
}

test("space reads and commands call exactly the space API", async () => {
  const { calls, reader } = recorder({ import_id: "imp-1", entries: [], path: "" });
  await readSpaceTree(reader, "");
  await readSpaceTree(reader, "projects/demo/notes/");
  await readSpaceFile(reader, "work/42/context/notes.md");
  await readSpaceHistory(reader, { path: "projects/demo", limit: 20, cursor: "c1" });
  await readSpaceVersion(reader, "h-1");
  await restoreSpaceVersion(reader, "h-1");
  await previewSpaceImport(reader, "UEsDBA==");
  await commitSpaceImport(reader, "imp-1");
  assert.deepEqual(calls, [
    { method: "GET", path: "/v1/space/tree?path=" },
    { method: "GET", path: "/v1/space/tree?path=projects%2Fdemo%2Fnotes" },
    { method: "GET", path: "/v1/space/file?path=work%2F42%2Fcontext%2Fnotes.md" },
    { method: "GET", path: "/v1/space/history?path=projects%2Fdemo&limit=20&cursor=c1" },
    { method: "GET", path: "/v1/space/history/version?id=h-1" },
    { method: "POST", path: "/v1/space/restore", body: { id: "h-1" } },
    { method: "POST", path: "/v1/space/import/preview", body: { archive_base64: "UEsDBA==" } },
    { method: "POST", path: "/v1/space/import/commit", body: { import_id: "imp-1" } },
  ]);
  assert.equal(spaceExportPath(true), "/v1/space/export?history=1");
  assert.equal(spaceExportPath(false), "/v1/space/export?history=0");
});

test("paths that could escape the space are refused before any request", async () => {
  const { calls, reader } = recorder();
  for (const bad of ["../etc", "projects/../../x", "/abs", "projects\\demo", "a\0b", "C:/x", "a//b", "x".repeat(2049)]) {
    assert.equal(spacePath(bad), null, bad);
    await assert.rejects(readSpaceTree(reader, bad));
  }
  await assert.rejects(readSpaceFile(reader, ""));
  await assert.rejects(readSpaceVersion(reader, "a b"));
  await assert.rejects(previewSpaceImport(reader, "not base64!"));
  await assert.rejects(readSpaceHistory(reader, { path: "", limit: 0 }));
  assert.deepEqual(calls, []);
});

test("projects paths name their Project; editing follows the server's editable flag", () => {
  assert.equal(spaceProject("projects/demo/notes/a.md"), "demo");
  assert.equal(spaceProject("projects/demo"), null);
  assert.equal(spaceProject("team/a/ROLE.md"), null);
  assert.equal(spaceProject("projects/../x"), null);
  assert.equal(spaceFileEditable("projects/demo/notes/a.md", true), true);
  assert.equal(spaceFileEditable("projects/demo/notes/a.md", false), false);
  assert.equal(spaceFileEditable("team/a/ROLE.md", true), false);
  assert.equal(spaceFileEditable("work/1/task.md", true), false);
  assert.equal(spaceArea("team/x"), "team");
  assert.equal(spaceArea(".oc/manifest.json"), "meta");
});

test("responses are normalized defensively", () => {
  const tree = normalizeSpaceTree({
    path: "", local_path: "/srv/oc/content",
    entries: [
      { name: "z.md", path: "projects/z.md", kind: "file", size: 12, modified_at: "2026-11-10T00:00:00Z", editable: true, area: "projects" },
      { name: "team", path: "team", kind: "dir", size: null, modified_at: null, editable: false, area: "team" },
      { name: "evil", path: "../evil", kind: "file" },
      { name: "odd", path: "odd", kind: "symlink" },
    ],
  }, "");
  assert.equal(tree.local_path, "/srv/oc/content");
  assert.deepEqual(tree.entries.map((entry) => entry.path), ["team", "projects/z.md"]);
  assert.equal(normalizeSpaceTree({ entries: "x" }, "work").path, "work");
  assert.equal(normalizeSpaceTree({}, "").local_path, null);
  const history = normalizeSpaceHistory({ entries: [
    { id: "1", source: "team", at: "t", actor: "a", op: "commit", path: "team", revision: 7 },
    { id: "", source: "files" },
    { id: "2", source: "files", at: "t", actor: "b", op: "write", path: "projects/a/notes/x.md", size: 4, before: "aa", after: "bb" },
  ], next_cursor: "" });
  assert.deepEqual(history.entries.map((entry) => [entry.id, entry.source, entry.revision]), [["1", "team", 7], ["2", "files", undefined]]);
  assert.equal(history.next_cursor, null);
  const preview = normalizeImportPreview({ import_id: "i", projects: { create: ["a"], update: 2, refused: [{ path: "x", reason: "bad" }, {}] }, team: { changes: 1 } });
  assert.deepEqual(preview.projects, {
    create: ["a"], update: 2, unchanged: 0, directories: 0, metadata: 0,
    metadata_preview: [], metadata_preview_truncated: false,
    refused: [{ path: "x", reason: "bad" }, { path: "", reason: "未说明原因" }],
  });
  assert.deepEqual(preview.work, { skipped: 0 });
  assert.throws(() => normalizeImportPreview({}));
});

test("helpers keep local paths and sizes readable", () => {
  assert.equal(localSpacePath("/srv/oc/content", "projects/demo"), "/srv/oc/content/projects/demo");
  assert.equal(localSpacePath("/srv/oc/content/", ""), "/srv/oc/content");
  assert.equal(localSpacePath("C:\\oc\\content", "projects/demo"), "C:\\oc\\content\\projects\\demo");
  assert.equal(sizeLabel(null), "—");
  assert.equal(sizeLabel(512), "512 B");
  assert.equal(sizeLabel(2048), "2.0 KB");
  assert.equal(bytesToBase64(new Uint8Array([0x50, 0x4b, 0x03, 0x04])), "UEsDBA==");
});

test("a space file carries its bare etag and truncation flag", async () => {
  const { normalizeSpaceFile } = await import("../../src/query/views/space-files.ts");
  const file = normalizeSpaceFile({ path: "projects/demo/notes/a.md", area: "projects", editable: true, media_type: "text/markdown", etag: "a".repeat(64), size: 3, truncated: true, text: "abc" }, "projects/demo/notes/a.md");
  assert.equal(file.etag, "a".repeat(64));
  assert.equal(file.truncated, true);
  assert.equal(normalizeSpaceFile({ path: "x" }, "x").truncated, false);
  assert.equal(normalizeSpaceFile({ path: "x", etag: null, truncated: true }, "x").etag, null);
});

test("partial committed imports retain failures and never look fully successful", () => {
  const result = normalizeImportReceipt({
    projects: { created: 1, files_written: 2 }, team: { revision: "native-revision-3" }, complete: true,
    failed: [{ path: "projects/demo/", reason: "Metadata recovery required", code: "mutation_incomplete", committed: true }],
  });
  assert.equal(result.complete, false);
  assert.equal(result.projects.files_written, 2);
  assert.equal(result.team.revision, "native-revision-3");
  assert.deepEqual(result.failed, [{
    path: "projects/demo/", reason: "Metadata recovery required", code: "mutation_incomplete", committed: true,
  }]);
  assert.equal(normalizeImportReceipt({ projects: { created: 1, files_written: 2 } }).complete, null);
  assert.equal(normalizeImportReceipt({ failed: [], team: { revision: 3 } }).complete, true);
});

test("metadata previews preserve exact approved before and after without inherited trust", () => {
  const row = {
    path: "projects/demo/interviews/访谈.md",
    before: { doc_type: "notes", tags: ["local"], curated: true },
    after: { doc_type: "interview", tags: ["source"], curated: false },
  };
  const answer = { import_id: "one", projects: { metadata: 1, metadata_preview: [row] } };
  const preview = normalizeImportPreview(answer);
  assert.deepEqual(preview.projects.metadata_preview, [row]);
  assert.equal(preview.projects.metadata, 1);
  for (const invalid of [
    { ...row, path: "../outside" },
    { ...row, before: { ...row.before, tags: [false] } },
    { ...row, after: { ...row.after, curated: "true" } },
  ]) {
    assert.throws(() => normalizeImportPreview({
      ...answer, projects: { metadata: 1, metadata_preview: [invalid] },
    }));
  }
});
