import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import test from "node:test";
import { CockpitApiError } from "@frontend/frontend-core";
import { ApiClient } from "../../src/query/api-client.ts";
import { createSharingApi } from "../../src/query/sharing.api.ts";
import { downloadDraftPackage } from "../../src/query/sharing-download.ts";
import { changeRequestContext, setRequestConnectionEpoch } from "../../src/platform/request-context.ts";

function snapshot(bytes) {
  return { id: "draft/a&x", revision: 3, attachments: [{ name: "../untrusted-name.zip",
    digest: createHash("sha256").update(bytes).digest("hex"), size: bytes.length }] };
}

test("full binary package review uses authenticated GET and the existing save port with a fixed safe ZIP filename", async () => {
  const bytes = new Uint8Array(1024 * 1024 + 64).fill(0x5a);
  bytes.set([0x50, 0x4b, 0x03, 0x04]);
  const draft = snapshot(bytes), requests = [], saved = [];
  const client = new ApiClient({ fetch: async (path, init) => {
    requests.push({ path, method: init.method || "GET", credentials: init.credentials, accept: new Headers(init.headers).get("accept") });
    return String(path).includes("/draft-package?")
      ? new Response(bytes, { headers: { "content-type": "application/zip", "cache-control": "no-store",
        "content-disposition": 'attachment; filename="server-safe.zip"' } })
      : new Response(JSON.stringify({ draft }), { headers: { "content-type": "application/json" } });
  } });
  const result = await downloadDraftPackage(draft, async (input) => { saved.push(input); return true; }, createSharingApi(client));
  assert.deepEqual(result, { saved: true, digestVerified: true });
  assert.deepEqual(requests.map(({ path, method }) => [method, path]), [
    ["GET", "/v1/account/sharing/draft-package?id=draft%2Fa%26x"],
    ["GET", "/v1/account/sharing/draft?id=draft%2Fa%26x"],
  ]);
  assert.ok(requests.every((request) => request.credentials === "same-origin"));
  assert.match(requests[0].accept, /application\/zip/);
  assert.equal(saved[0].suggestedName, "oc-share-draft.zip");
  assert.equal(saved[0].type, "application/zip");
  assert.deepEqual(saved[0].bytes, bytes);
  assert.equal(saved[0].bytes.length, 1024 * 1024 + 64);
});

test("a package digest mismatch never saves or silently substitutes a different attachment snapshot", async () => {
  const draft = snapshot(new Uint8Array([1, 2, 3]));
  let saved = 0, latestReads = 0;
  await assert.rejects(downloadDraftPackage(draft, async () => { saved++; return true; }, {
    draftPackage: async () => new Uint8Array([9, 8, 7]),
    draft: async () => { latestReads++; return { draft }; },
  }), /摘要不同/);
  assert.equal(saved, 0);
  assert.equal(latestReads, 0);
});

test("a concurrent draft revision or digest change is explicit and cannot be saved as the reviewed package", async () => {
  const bytes = new Uint8Array([1, 2, 3]), draft = snapshot(bytes);
  let saved = 0;
  await assert.rejects(downloadDraftPackage(draft, async () => { saved++; return true; }, {
    draftPackage: async () => bytes, draft: async () => ({ draft: { ...draft, revision: 4 } }),
  }), /版本或附件已更新/);
  assert.equal(saved, 0);
});

test("an account fence during a package read cannot save the old principal's bytes", async () => {
  const bytes = new Uint8Array([1, 2, 3]), draft = snapshot(bytes);
  let saved = 0, latestReads = 0;
  try {
    await assert.rejects(downloadDraftPackage(draft, async () => { saved++; return true; }, {
      draftPackage: async () => { changeRequestContext("replacement-account"); return bytes; },
      draft: async () => { latestReads++; return { draft }; },
    }), (error) => error instanceof CockpitApiError && error.status === 409);
    assert.equal(saved, 0);
    assert.equal(latestReads, 0);
  } finally { changeRequestContext(null); }
});

test("permission loss is preserved and cancellation is not a successful save", async () => {
  const bytes = new Uint8Array([1, 2, 3]), draft = snapshot(bytes);
  const denied = new CockpitApiError(403, "authorization", "source_permission_changed", false);
  let saved = 0;
  await assert.rejects(downloadDraftPackage(draft, async () => { saved++; return true; }, {
    draftPackage: async () => bytes, draft: async () => { throw denied; },
  }), (error) => error === denied);
  assert.equal(saved, 0);
  assert.deepEqual(await downloadDraftPackage(draft, async () => false, {
    draftPackage: async () => bytes, draft: async () => ({ draft }),
  }), { saved: false, digestVerified: true });
});

test("switching the connected private instance cannot save a previous instance's downloaded bytes", async () => {
  const bytes = new Uint8Array([1, 2, 3]), draft = snapshot(bytes);
  let saved = 0, latestReads = 0;
  setRequestConnectionEpoch(71);
  try {
    await assert.rejects(downloadDraftPackage(draft, async () => { saved++; return true; }, {
      draftPackage: async () => { setRequestConnectionEpoch(72); return bytes; },
      draft: async () => { latestReads++; return { draft }; },
    }), (error) => error instanceof CockpitApiError && error.status === 409);
    assert.equal(saved, 0);
    assert.equal(latestReads, 0);
  } finally { setRequestConnectionEpoch(null); }
});
