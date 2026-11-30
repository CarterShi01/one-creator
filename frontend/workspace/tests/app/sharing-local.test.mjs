import assert from "node:assert/strict";
import test from "node:test";
import { CockpitApiError } from "@frontend/frontend-core";
import { createSharingApi } from "../../src/query/sharing.api.ts";
import { sharingKeys, sharingQueries } from "../../src/query/sharing.queries.ts";
import {
  explicitCopyTarget, importCanCommit, importNeedsLocalReview, shareLocalHasChanges, shareLocalLabel,
  shareLocalNeedsReview, shareLocalProjectSlug, shareLocalReviewMessage, storedImportResult,
} from "../../src/query/sharing-model.ts";

const now = Date.parse("2026-11-26T00:00:00Z");
const preview = { id: "local-preview", kind: "project", source_ref: "project://source", target_slug: "existing",
  files: [], dependencies: [], conflicts: [], can_commit: true, digest: "digest", expires_at: "2099-01-01T00:00:00Z" };
const local = (state, result = null) => ({ state, instance_id: "instance-a", preview_id: preview.id,
  result, preview_expired: false, package_digest: "package" });

test("local states remain instance-specific and missing extensions are not treated as an undownloaded or unapplied share", () => {
  assert.equal(shareLocalLabel(undefined), "状态未读到");
  assert.equal(shareLocalLabel(local("imported")), "已导入");
  assert.equal(shareLocalLabel(local("not_downloaded")), "尚未下载");
  for (const state of ["unconfirmed", "partial", "failed"]) {
    assert.equal(shareLocalNeedsReview(local(state)), true);
    assert.match(shareLocalReviewMessage(local(state)), /确认|去看结果/);
  }
  assert.equal(shareLocalNeedsReview(local("downloaded")), false);
  assert.equal(shareLocalHasChanges(local("unconfirmed")), true);
  assert.equal(shareLocalHasChanges(local("partial")), true);
  assert.equal(shareLocalHasChanges(local("imported")), true);
  assert.equal(shareLocalHasChanges(local("not_downloaded")), false);
});

test("applied previews are read-only even when an old plan claims can_commit, and uncertain/partial attempts cannot be resubmitted", () => {
  const result = { kind: "project", status: "imported", project_ref: "project://existing" };
  assert.equal(importCanCommit({ ...preview, result }, now), false);
  assert.equal(storedImportResult({ ...preview, result }), result);
  assert.equal(storedImportResult(preview, local("imported", result)), result);
  assert.equal(importCanCommit(preview, now, local("imported", result)), false);
  for (const state of ["unconfirmed", "partial", "imported"]) {
    assert.equal(importNeedsLocalReview(preview, local(state)), true);
    assert.equal(importCanCommit(preview, now, local(state)), false);
  }
  assert.equal(importCanCommit(preview, now, local("downloaded")), true);
  assert.equal(importCanCommit({ ...preview, id: "explicit-new-copy", target_slug: "different" }, now, local("imported", result)), true);
  assert.equal(storedImportResult({ ...preview, id: "different-preview" }, local("imported", result)), null);
});

test("existing Project links come from local results and an explicit new copy cannot silently reuse the existing target", () => {
  assert.equal(shareLocalProjectSlug(local("imported", { kind: "project", status: "imported", project_ref: "project://instance-a-copy" })), "instance-a-copy");
  assert.equal(shareLocalProjectSlug(local("partial", { kind: "project", status: "partial", project_ref: "project://partial-copy" })), "partial-copy");
  assert.equal(shareLocalProjectSlug(local("imported", { kind: "team", status: "imported", revision: "12" })), "");
  assert.equal(shareLocalProjectSlug(local("imported", { kind: "project", status: "imported", project_ref: "https://foreign.example" })), "");
  assert.throws(() => explicitCopyTarget(" ", "existing"), /填一个标识/);
  assert.throws(() => explicitCopyTarget(" existing ", "existing"), /换一个/);
  assert.equal(explicitCopyTarget(" new-copy ", "existing"), "new-copy");
});

test("local preview restoration is an encoded private GET with no redownload/commit mutation", async () => {
  const calls = [];
  const api = createSharingApi({
    get: async (path) => { calls.push(["GET", path]); return { preview: { ...preview, can_commit: false, result: { kind: "project", status: "imported" } } }; },
    request: async () => { throw new Error("read restoration must not issue a mutation"); },
    bytes: async () => { throw new Error("read restoration must not redownload a package"); },
  });
  const restored = await api.importPreview("p/a&owner=other");
  assert.deepEqual(calls, [["GET", "/v1/account/sharing/import/preview?id=p%2Fa%26owner%3Dother"]]);
  assert.equal(importCanCommit(restored.preview, now), false);
  assert.deepEqual(sharingQueries.importPreview("p").queryKey, sharingKeys.importPreview("p"));
  assert.equal(sharingQueries.importPreview("p").retry, false);
  assert.equal(sharingQueries.item("s").staleTime, 0);
  assert.equal(sharingQueries.mailbox("inbox").staleTime, 0);
});

test("authoritative local-preview refusal remains an error rather than falling back to another POST preview", async () => {
  const denied = new CockpitApiError(403, "authorization", "human_session_required", false);
  let writes = 0;
  const api = createSharingApi({ get: async () => { throw denied; }, request: async () => { writes++; }, bytes: async () => new Uint8Array() });
  await assert.rejects(api.importPreview("private-preview"), (error) => error === denied);
  assert.equal(writes, 0);
});
