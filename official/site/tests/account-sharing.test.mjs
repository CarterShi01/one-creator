import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile } from "node:fs/promises";
import test from "node:test";
import ts from "typescript";

const linksSource = await readFile(new URL("../../identity/contract/share-links.ts", import.meta.url), "utf8");
const linksCompiled = ts.transpileModule(linksSource, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 },
});
const linksUrl = `data:text/javascript;base64,${Buffer.from(linksCompiled.outputText).toString("base64")}`;
const originalSource = await readFile(new URL("../account/api/sharing.api.ts", import.meta.url), "utf8");
const source = originalSource.replace('"../../../identity/contract/share-links"', JSON.stringify(linksUrl));
assert.notEqual(source, originalSource, "sharing API fixture must bind the official share-link contract");
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 } });
const { sharingApi, SharingApiError } = await import(`data:text/javascript;base64,${Buffer.from(compiled.outputText).toString("base64")}`);
const record = {
  id: `share_${"a".repeat(24)}`, sender_account_id: "acct_sender", source_instance_id: "instance_sender",
  recipients: ["acct_reader"], subject: "<script>unsafe()</script>", body: "<img src=x onerror=unsafe()>",
  package_digest: createHash("sha256").update("opaque").digest("hex"), package_size: 6,
  created_at: "2026-11-26T00:00:00Z", expires_at: "2026-12-03T00:00:00Z", revoked_at: null,
  draft_id: "draft", draft_revision: 1, intent_id: "intent",
};

async function withFetch(handler, run) {
  const saved = globalThis.fetch;
  globalThis.fetch = handler;
  try { await run(); } finally { globalThis.fetch = saved; }
}

test("official sharing Cookie client preserves frozen mailbox/detail/revoke/package contracts and has no Send", async () => {
  const seen = [];
  await withFetch(async (path, init) => {
    seen.push({ path, init });
    assert.equal(init.credentials, "same-origin");
    assert.equal(init.cache, "no-store");
    assert.equal(init.headers.authorization, undefined);
    const body = path === "/api/sharing/status" ? {
      enabled: true, account: { id: "acct_reader", email: "reader@example.test", display_name: "Reader" }, instance_id: null, limits: {},
    } : path.startsWith("/api/sharing/mailbox?") ? {
      schema: "oc.share-mailbox/1", folder: "inbox", items: [record], next_cursor: "cursor-test",
    } : path.startsWith("/api/sharing/package?") ? {
      package_base64: Buffer.from("opaque").toString("base64"), digest: record.package_digest, size: record.package_size,
    } : { item: record };
    return Response.json(body);
  }, async () => {
    assert.equal((await sharingApi.status("acct_reader")).instance_id, null);
    assert.equal((await sharingApi.mailbox("inbox", "cursor with space")).items[0].body, record.body);
    assert.deepEqual((await sharingApi.item(record.id)).item, record);
    assert.equal((await sharingApi.package(record)).size, record.package_size);
    assert.deepEqual((await sharingApi.revoke(record.id)).item, record);
    assert.equal("send" in sharingApi, false);
  });
  assert.equal(seen[1].path, "/api/sharing/mailbox?folder=inbox&limit=20&cursor=cursor+with+space");
  assert.equal(seen.at(-1).path, "/api/sharing/revoke");
  assert.equal(seen.at(-1).init.method, "POST");
  assert.deepEqual(JSON.parse(seen.at(-1).init.body), { share_id: record.id });
  assert.equal(seen.filter((entry) => entry.path.startsWith("/api/sharing/package?")).length, 1);
});

test("disabled/auth/server failures and malformed JSON/schema never become an empty mailbox", async () => {
  for (const [status, error] of [[503, "sharing_disabled"], [401, "sharing_authentication_required"], [500, "internal"]]) {
    await withFetch(async () => Response.json({ error }, { status }), async () => {
      await assert.rejects(() => sharingApi.status("acct_reader"), (failure) =>
        failure instanceof SharingApiError && failure.status === status && failure.code === error);
    });
  }
  for (const body of [{}, { schema: "oc.share-mailbox/1", folder: "inbox", items: [{}], next_cursor: null },
    { schema: "oc.share-mailbox/1", folder: "inbox", items: [{ ...record, recipients: [] }], next_cursor: null }]) {
    await withFetch(async () => Response.json(body), async () => {
      await assert.rejects(() => sharingApi.mailbox("inbox", null), /invalid_sharing_response/);
    });
  }
  await withFetch(async () => new Response("<html>502</html>", { status: 502 }), async () => {
    await assert.rejects(() => sharingApi.mailbox("inbox", null), /invalid_sharing_response/);
  });
  await withFetch(async () => Response.json({
    enabled: true, account: { id: "another-account", email: "other@example.test", display_name: "Other" },
    limits: {}, instance_id: null,
  }), async () => {
    await assert.rejects(() => sharingApi.status("acct_reader"), /sharing_account_changed/);
  });
});

test("package integrity is checked before a browser download is made available", async () => {
  await withFetch(async () => Response.json({
    package_base64: Buffer.from("poison").toString("base64"), digest: record.package_digest, size: record.package_size,
  }), async () => {
    await assert.rejects(() => sharingApi.package(record), /invalid_sharing_response/);
  });
});
