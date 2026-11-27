import assert from "node:assert/strict";
import { createServer } from "node:http";
import test from "node:test";
import { resourcePreview } from "../dist/src/sharing/resource-preview.js";
import { SharingHttp } from "../dist/src/sharing/http.js";
import { shareImportAppHref, shareImportPath, shareViewPath } from "../dist/contract/share-links.js";
import { cockpitStartUrl } from "../dist/src/launch.js";
import { fixture, signedHeaders } from "./sharing-fixtures.mjs";
import { resourcePackage, resourcePayload, zip } from "./support/resource-package.mjs";

test("resource preview checks every file and renders Unicode/HTML only as bounded text", async () => {
  const resource = resourcePackage([
    ["notes/分享.md", '<script>window.pwned=1</script>\n中文😀'],
    ["resources/binary.bin", Buffer.from([0, 255, 4])],
    ["resources/large.txt", Buffer.alloc(64 * 1024 + 1, 120)],
    ["resources/boundary.txt", Buffer.alloc(64 * 1024, 97)],
  ]);
  const preview = await resourcePreview(resource.bytes, "notes/分享.md");
  assert.equal(preview.kind, "project");
  assert.equal(preview.file.state, "text");
  assert.match(preview.file.text, /<script>.*中文😀/s);
  assert.equal(preview.files.length, 4);
  assert.deepEqual((await resourcePreview(resource.bytes, "resources/binary.bin")).file,
    { path: "resources/binary.bin", state: "binary", text: null });
  assert.deepEqual((await resourcePreview(resource.bytes, "resources/large.txt")).file,
    { path: "resources/large.txt", state: "too_large", text: null });
  assert.equal((await resourcePreview(resource.bytes, "resources/boundary.txt")).file.text.length, 64 * 1024);
  await assert.rejects(resourcePreview(resource.bytes, "missing.md"), { status: 404, code: "share_file_not_found" });
  const team = resourcePackage([["directory.json", '{"instructions":"not executed"}']], {
    kind: "team", source: { ref: "team/example", title: "Expert", revision: "native-v1" },
  });
  assert.equal((await resourcePreview(team.bytes, null)).kind, "team");
});

test("preview rejects unsafe archives, mismatched manifests, duplicate JSON and decompression budgets", async (t) => {
  const good = resourcePackage();
  const encoded = JSON.stringify(good.manifest);
  const cases = [
    ["not a ZIP", Buffer.from("opaque bytes")],
    ["missing manifest", zip(good.entries)],
    ["traversal", resourcePackage([["../private.txt", "secret"]]).bytes],
    ["reserved metadata path", resourcePackage([[".oc/another.json", "{}"]]).bytes],
    ["Windows path", resourcePackage([["resources/CON.txt", "bad"]]).bytes],
    ["not NFC", resourcePackage([["notes/e\u0301.md", "bad"]]).bytes],
    ["duplicate ZIP path", zip([[".oc/resource-package.json", encoded], ...good.entries, ...good.entries])],
    ["case collision", resourcePackage([["notes/A.md", "a"], ["notes/a.md", "b"]]).bytes],
    ["unlisted file", zip([[".oc/resource-package.json", encoded], ...good.entries, ["unlisted.txt", "bad"]])],
    ["wrong digest", resourcePackage(undefined, { files: [{ ...good.manifest.files[0], sha256: "0".repeat(64) }] }).bytes],
    ["duplicate JSON key", zip([[".oc/resource-package.json", encoded.replace('"kind":"project"', '"kind":"team","kind":"project"')], ...good.entries])],
    ["nonfinite JSON", zip([[".oc/resource-package.json", encoded.replace('"metadata":{}', '"metadata":{"n":1e999}')], ...good.entries])],
    ["lone surrogate", resourcePackage(undefined, { metadata: { bad: "\uD800" } }).bytes],
    ["deep JSON", resourcePackage(undefined, { metadata: JSON.parse('{"a":'.repeat(65) + "{}" + "}".repeat(65)) }).bytes],
    ["symlink", zip([[".oc/resource-package.json", encoded], [good.entries[0][0], good.entries[0][1], 0o120777]])],
    ["invalid UTF8 name", zip([[".oc/resource-package.json", encoded], [Buffer.from([255]), "bad"]])],
    ["too many files", resourcePackage(Array.from({ length: 2001 }, (_, index) => [`file-${index}`, ""])).bytes],
  ];
  const oversized = Buffer.from(good.bytes);
  oversized.writeUInt32LE(8 * 1024 * 1024 + 1, oversized.indexOf(Buffer.from([0x50, 0x4b, 0x01, 0x02])) + 24);
  cases.push(["declared expanded size", oversized]);
  for (const [name, bytes] of cases) await t.test(name, async () => {
    await assert.rejects(resourcePreview(bytes, null), { status: 422, code: "share_preview_invalid_package" });
  });
  const changed = zip([[".oc/resource-package.json", encoded], [good.entries[0][0], "changed"]]);
  await assert.rejects(resourcePreview(changed, null), { code: "share_preview_invalid_package" });
});

test("official preview uses recipient ACL and stops revoked/expired reads without changing the mailbox", async () => {
  const context = fixture();
  try {
    const resource = resourcePackage();
    const item = context.service.send(context.senderPrincipal, resourcePayload(context, resource)).item;
    const before = context.repository.inspect((state) => JSON.stringify(state.shares));
    assert.equal((await context.service.preview(context.recipientPrincipal, item.id, null)).preview.source.title, "Shared example");
    assert.equal(context.repository.inspect((state) => JSON.stringify(state.shares)), before);
    await assert.rejects(context.service.preview(context.strangerPrincipal, item.id, null), { status: 404 });
    context.service.revoke(context.senderPrincipal, { share_id: item.id });
    await assert.rejects(context.service.preview(context.recipientPrincipal, item.id, null), { status: 410 });
    assert.equal(context.service.item(context.recipientPrincipal, item.id).item.id, item.id);
    const expiring = context.service.send(context.senderPrincipal, resourcePayload(context, resource, {
      intent_id: "intent-expiring-preview", expires_in_days: 1,
    })).item;
    context.advance(86400_001);
    await assert.rejects(context.service.preview(context.recipientPrincipal, expiring.id, null), { code: "share_expired" });
  } finally { context.close(); }
});

test("share URLs and import destinations carry identifiers, not credentials or automatic grants", () => {
  const id = "share_" + "a".repeat(24);
  assert.equal(shareViewPath(id), `/share/${id}`);
  const path = new URL(shareImportPath(id), "https://private.test");
  assert.equal(path.searchParams.get("share"), id);
  assert.equal(path.searchParams.get("share_intent"), "import");
  const app = new URL(shareImportAppHref("https://private.test/cockpit", id, "instance-one"));
  assert.equal(app.hostname, "import-share");
  assert.equal(app.searchParams.get("origin"), "https://private.test");
  assert.equal(app.searchParams.get("instance"), "instance-one");
  assert.equal(new URL(shareImportAppHref("/cockpit", id, "local-one")).searchParams.has("origin"), false);
  assert.equal(shareImportAppHref("http://remote.test/cockpit", id, "instance-one"), null);
  assert.equal(shareImportAppHref("javascript:alert(1)", id, "instance-one"), null);
  assert.throws(() => shareViewPath("../private"));
  assert.throws(() => shareImportAppHref("https://private.test", id, "bad\nid"));
  const launch = new URL(cockpitStartUrl("https://private.test/cockpit", "https://official.test", id));
  assert.equal(launch.origin, "https://private.test");
  assert.equal(launch.pathname, "/v1/auth/start");
  assert.equal(launch.searchParams.get("return_to"), shareImportPath(id));
});

test("real Sharing HTTP returns canonical links, account-fenced previews and no anonymous/stranger content", async () => {
  const context = fixture();
  let origin;
  const http = createServer((req, res) => {
    new SharingHttp(context.home, context.service, context.authenticator, origin)
      .handle(req, res, new URL(req.url, origin)).then((handled) => {
        if (!handled) { res.writeHead(404); res.end(); }
      }).catch((error) => { res.destroy(error); });
  });
  try {
    await new Promise((resolve) => http.listen(0, "127.0.0.1", resolve));
    origin = `http://127.0.0.1:${http.address().port}`;
    const body = Buffer.from(JSON.stringify(resourcePayload(context, resourcePackage())));
    const send = await fetch(`${origin}/api/sharing/send`, {
      method: "POST", headers: { "content-type": "application/json", ...signedHeaders(context, {
        method: "POST", path: "/api/sharing/send", body,
      }) }, body,
    });
    assert.equal(send.status, 201);
    const { item } = await send.json();
    assert.equal(item.share_url, `${origin}/share/${item.id}`);
    const path = `/api/sharing/preview?share_id=${item.id}`;
    const anonymous = await fetch(origin + path);
    assert.equal(anonymous.status, 401);
    const stranger = await fetch(origin + path, { headers: { cookie: `oc_home_session=${context.stranger.token}` } });
    assert.equal(stranger.status, 404);
    assert.doesNotMatch(JSON.stringify(await stranger.json()), /A fixed snapshot/);
    const recipient = await fetch(origin + path, { headers: { cookie: `oc_home_session=${context.recipient.token}` } });
    const preview = await recipient.json();
    assert.equal(recipient.status, 200);
    assert.equal(preview.account_id, context.recipient.account.id);
    assert.equal(preview.item.share_url, item.share_url);
    assert.match(preview.preview.file.text, /A fixed snapshot/);
    for (const query of [`${path}&share_id=${item.id}`, `${path}&token=not-a-grant`]) {
      const response = await fetch(origin + query, { headers: { cookie: `oc_home_session=${context.recipient.token}` } });
      assert.equal(response.status, 400);
    }
    context.service.revoke(context.senderPrincipal, { share_id: item.id });
    const revoked = await fetch(origin + path, { headers: { cookie: `oc_home_session=${context.recipient.token}` } });
    assert.equal(revoked.status, 410);
    assert.equal((await revoked.json()).error, "share_revoked");
  } finally {
    await new Promise((resolve) => http.close(resolve));
    context.close();
  }
});
