import assert from "node:assert/strict";
import test from "node:test";
import { QueryClient } from "@tanstack/react-query";
import { createSharingApi } from "../../src/query/sharing.api.ts";
import { sharingKeys, sharingQueries } from "../../src/query/sharing.queries.ts";
import {
  attachmentDigest, DRAFT_FILE_BYTES, draftAgentTask, draftFileEditRequest, draftResourceRef, draftValidation, importCanCommit, parseShareRecipients,
  projectSharePath, reviewedSendRequest, shareClientHref, shareDraftHref,
} from "../../src/query/sharing-model.ts";
import { projectTypeChange, projectTypeKeys } from "../../src/query/project-types.api.ts";
import { revocableAccountCredentials } from "../../src/query/account-center.api.ts";
import { initializeResourceChanges, resourceAffectsQuery } from "../../src/query/resource-changes.ts";
import { setRequestConnectionEpoch } from "../../src/platform/request-context.ts";
import { updateConnectionState } from "../../src/query/connection-state.ts";
import { canonicalizeRoute } from "../../../frontend-core/src/route.ts";
import { privateWebHref } from "../../../frontend-core/src/private-web.ts";
import { readShareHandoff, shareHandoffConnectHref, shareHandoffHref } from "../../../client/src/connection/share-handoff.ts";

test("official import handoff preserves the exact share and target across desktop and light browser routing", () => {
  const share = `share_${"x".repeat(24)}`;
  const intent = { shareId: share, instanceId: "my-oc", origin: "https://private.test" };
  const connected = shareHandoffConnectHref(intent);
  assert.deepEqual(readShareHandoff(new URL(connected, "https://client.test").search), intent);
  assert.equal(readShareHandoff("?endpoint=https://private.test"), null);
  const href = shareHandoffHref(intent);
  const route = canonicalizeRoute(href);
  assert.equal(route.snapshot.params.share, share);
  assert.equal(route.snapshot.params.share_instance, "my-oc");
  assert.equal(route.snapshot.params.share_intent, "import");
  const mobile = new URL(privateWebHref(route.href), "https://private.test");
  assert.equal(mobile.pathname, "/m/user");
  assert.equal(mobile.searchParams.get("share"), share);
  assert.equal(mobile.searchParams.get("share_instance"), "my-oc");
  assert.equal(mobile.searchParams.get("share_intent"), "import");
  const back = new URL(shareClientHref("my-oc", share, "https://private.test"));
  assert.equal(back.hostname, "import-share");
  assert.equal(back.searchParams.get("instance"), "my-oc");
  assert.equal(back.searchParams.get("share"), share);
  assert.equal(shareClientHref("my-oc", share, "http://remote.test"), null);
  for (const search of [
    `?share=${share}`, `?share=${share}&share_instance=one&token=grant`,
    `?share=${share}&share_instance=one&share=${share}`,
    `?share=${share}&share_instance=one&endpoint=https://private.test/path`,
    `?share=${share}&share_instance=one&endpoint=%20https://private.test`,
  ]) assert.throws(() => readShareHandoff(search), search);
});

function draft(changes = {}) {
  return {
    id: "local draft/1", revision: 3, owner_ref: "principal://owner", source_ref: "project://research", source_kind: "project",
    source_title: "Research", subject: "Review this method", body: "private body", recipients: ["user-recipient"],
    attachments: [{ name: "research.ocpkg", digest: "sha256:package", size: 100, file_count: 1,
      files: [{ path: "notes/method.md", size: 12, sha256: "file-digest", media_type: "text/markdown" }],
      source_ref: "project://research", source_revision: "8" }],
    status: "draft", created_at: "2026-11-26T00:00:00Z", updated_at: "2026-11-26T00:00:00Z",
    send_intent_id: null, share_id: null, error: null, ...changes,
  };
}

test("frozen sharing routes encode identifiers and cursors and never contact an official business origin", async () => {
  const calls = [];
  const api = createSharingApi({
    get: async (path) => { calls.push(["GET", path]); return {}; },
    request: async (path, init) => { calls.push([init.method, path, init.body ? JSON.parse(init.body) : null]); return { draft: draft() }; },
  });
  await api.status();
  await api.drafts();
  await api.draft("a/b&owner=other");
  await api.mailbox("inbox", "cursor&folder=sent");
  await api.item("a/b&share_id=other");
  await api.catalog("review & plan", "codex");
  assert.deepEqual(calls, [
    ["GET", "/v1/account/sharing/status"],
    ["GET", "/v1/account/sharing/drafts"],
    ["GET", "/v1/account/sharing/draft?id=a%2Fb%26owner%3Dother"],
    ["GET", "/v1/account/sharing/mailbox?folder=inbox&cursor=cursor%26folder%3Dsent"],
    ["GET", "/v1/account/sharing/item?share_id=a%2Fb%26share_id%3Dother"],
    ["GET", "/v1/account/sharing/catalog?query=review+%26+plan&harness=codex"],
  ]);
});

test("preparing, editing, refreshing and previewing never invoke Send; each mutation keeps the exact CAS body", async () => {
  const calls = [];
  const api = createSharingApi({
    get: async () => ({}),
    request: async (path, init) => { calls.push([path, JSON.parse(init.body)]); return { draft: draft() }; },
  });

  await api.createDraft({ source_ref: "project://research", paths: ["notes/method.md"] });
  await api.updateDraft({ draft_id: "d", expected_revision: 3, subject: "new" });
  await api.updateDraft({ draft_id: "d", expected_revision: 4, refresh_attachment: true });
  await api.previewImport("s", "research-copy");
  await api.previewCatalog("curated-goal");
  await api.commitImport({ id: "preview", digest: "sha256:preview" });
  await api.deleteDraft("d", 5);
  assert.ok(calls.every(([path]) => !path.endsWith("/send")));
  assert.deepEqual(calls[0], ["/v1/account/sharing/drafts/create", { source_ref: "project://research", paths: ["notes/method.md"] }]);
  assert.deepEqual(calls[2], ["/v1/account/sharing/drafts/update", { draft_id: "d", expected_revision: 4, refresh_attachment: true }]);
  assert.deepEqual(calls[3], ["/v1/account/sharing/import/preview", { share_id: "s", target_slug: "research-copy" }]);
  assert.deepEqual(calls[5], ["/v1/account/sharing/import/commit", { preview_id: "preview", expected_digest: "sha256:preview" }]);
  assert.deepEqual(calls[6], ["/v1/account/sharing/drafts/delete", { draft_id: "d", expected_revision: 5 }]);
});

test("attachment file preview and editing use only the draft snapshot API, with bounded text and exact revision", async () => {
  const calls = [];
  const api = createSharingApi({
    get: async (path) => { calls.push(["GET", path]); return {}; },
    request: async (path, init) => { calls.push([init.method, path, JSON.parse(init.body)]); return { draft: draft() }; },
  });
  const record = draft();
  const file = { path: "notes/方法.md", size: 12, sha256: "file", content: "old method",
    encoding: "utf-8", truncated: false, editable: true, draft_revision: record.revision };
  await api.draftFile(record.id, file.path);
  const request = draftFileEditRequest(record, file, "new method");
  await api.editDraftFile(request);
  assert.equal(new URL(calls[0][1], "https://private.example").searchParams.get("path"), file.path);
  assert.deepEqual(calls[1], ["POST", "/v1/account/sharing/drafts/file", {
    draft_id: record.id, expected_revision: 3, path: file.path, body: "new method",
  }]);
  assert.ok(calls.every((call) => !JSON.stringify(call).includes("/project-resources/write")));
  for (const change of [{ encoding: "base64" }, { truncated: true }, { editable: false }, { size: DRAFT_FILE_BYTES + 1 }]) {
    assert.throws(() => draftFileEditRequest(record, { ...file, ...change }, "new"), /完整的可编辑文本/);
  }
  assert.throws(() => draftFileEditRequest(record, { ...file, draft_revision: 2 }, "new"), /版本已改变/);
  assert.throws(() => draftFileEditRequest(record, file, "你".repeat(Math.ceil(DRAFT_FILE_BYTES / 3))), /1 MiB/);
  assert.throws(() => draftFileEditRequest(record, file, "a\0b"), /空字符/);
  assert.equal(draftFileEditRequest(record, file, "x".repeat(DRAFT_FILE_BYTES)).body.length, DRAFT_FILE_BYTES);
});

test("disabled official sharing does not block the local draft API, and failures are never converted into empty collections", async () => {
  const unavailable = new Error("sharing_not_configured");
  const api = createSharingApi({
    get: async (path) => {
      if (path.endsWith("/status")) return { enabled: false, can_send: false, reason: "sharing_not_configured" };
      throw unavailable;
    },
    request: async () => ({ draft: draft() }),
  });
  assert.equal((await api.status()).can_send, false);
  assert.equal((await api.createDraft({ source_ref: "project://research" })).draft.id, draft().id);
  await assert.rejects(api.mailbox("inbox"), (error) => error === unavailable);
  await assert.rejects(api.drafts(), (error) => error === unavailable);
  await assert.rejects(api.catalog(), (error) => error === unavailable);
});

test("Send is a single explicit call, tied to the reviewed saved revision and package digest", async () => {
  const record = draft();
  const review = { revision: record.revision, digest: attachmentDigest(record) };
  assert.deepEqual(reviewedSendRequest(record, review), {
    draft_id: record.id, expected_revision: 3, confirmed_digest: "sha256:package", expires_in_days: 7,
  });
  assert.throws(() => reviewedSendRequest(record, { ...review, revision: 2 }), /版本/);
  assert.throws(() => reviewedSendRequest(record, { ...review, digest: "changed" }), /版本/);
  for (const status of ["sent", "sending"]) assert.throws(() => reviewedSendRequest(draft({ status }), review), /重新读取/);
  for (const expiry of [0, 31, 1.5]) assert.throws(() => reviewedSendRequest(record, review, expiry), /有效期/);
  assert.throws(() => reviewedSendRequest(draft({ recipients: [] }), review), /收件/);
  assert.throws(() => attachmentDigest(draft({ attachments: [] })), /摘要/);
  assert.throws(() => attachmentDigest(draft({ attachments: [...record.attachments, ...record.attachments] })), /摘要/);
  // An explicit retry uses the same draft/revision; there is no generated replacement intent.
  assert.equal(reviewedSendRequest(draft({ status: "unknown", send_intent_id: "intent-original" }), review).expected_revision, 3);
  let attempts = 0;
  const api = createSharingApi({ get: async () => ({}), request: async () => { attempts++; throw new Error("timeout: outcome unknown"); } });
  await assert.rejects(api.sendDraft(reviewedSendRequest(record, review)), /unknown/);
  assert.equal(attempts, 1);
});

test("recipient and body validation uses stable OC IDs and UTF-8 byte budgets", () => {
  assert.deepEqual(parseShareRecipients("user-a，user-b\nuser-a ; user-c"), ["user-a", "user-b", "user-c"]);
  const limits = { body_bytes: 5, package_bytes: 100, recipients: 2 };
  assert.equal(draftValidation("Subject", "你好", ["user-a"], limits).includes("字节"), true);
  assert.equal(draftValidation("Subject", "hello", ["user-a"], limits), "");
  assert.match(draftValidation("Subject", "", ["a", "b", "c"], limits), /最多/);
  assert.match(draftValidation("Subject", "", ["a@example.com"], limits), /不是邮箱/);
  assert.match(draftValidation(" ", "", [], limits), /主题/);
});

test("selected material paths stay canonical and document classifications do not rewrite them", () => {
  assert.equal(projectSharePath("design/method.md"), "design/method.md");
  assert.equal(projectSharePath("adr"), "adr");
  assert.equal(projectSharePath("documents/research/source.md"), "documents/research/source.md");
  assert.equal(projectSharePath("notes/method.md"), "notes/method.md");
  assert.equal(projectSharePath("resources/report.txt"), "resources/report.txt");
  assert.equal(projectSharePath("interviews/访谈.md"), "interviews/访谈.md");
  assert.equal(projectSharePath(""), "");
});

test("Agent modification copies only an actual readable resource ref, revision and task, never private content or Send", () => {
  const record = draft();
  const copy = draftAgentTask(record, "Clarify the purpose");
  assert.ok(copy.includes(draftResourceRef(record.id)));
  assert.match(copy, /revision：3/);
  assert.match(copy, /Clarify the purpose/);
  assert.match(copy, /不要发送/);
  assert.doesNotMatch(copy, /private body|notes\/method|sha256:package|drafts\/send/);
  assert.throws(() => draftAgentTask(record, " "), /任务/);
  assert.equal(new URL(shareDraftHref(record.id), "https://private.example").searchParams.get("draft"), record.id);
});

test("import confirmation fails closed on expiry, unresolved dependencies, conflict or owner rejection", () => {
  const preview = { id: "p", digest: "sha256:p", can_commit: true, expires_at: "2026-12-01T00:00:00Z",
    conflicts: [], dependencies: [{ ref: "team/goal", resolved: true }] };
  const now = Date.parse("2026-11-26T00:00:00Z");
  assert.equal(importCanCommit(preview, now), true);
  for (const change of [{ can_commit: false }, { conflicts: ["same key"] }, { dependencies: [{ ref: "team/goal", resolved: false }] },
    { expires_at: "not-a-date" }, { expires_at: "2026-11-25T00:00:00Z" }]) assert.equal(importCanCommit({ ...preview, ...change }, now), false);
});

test("sharing queries are isolated from Automation and preserve real mailbox pagination", () => {
  const key = JSON.stringify(sharingKeys);
  assert.doesNotMatch(key, /"hub"|"message"|"automation"/);
  assert.equal(sharingQueries.drafts().retry, false);
  assert.equal(sharingQueries.mailbox("inbox").getNextPageParam({ next_cursor: "next" }), "next");
  assert.equal(sharingQueries.mailbox("inbox").getNextPageParam({ next_cursor: null }), undefined);
  assert.notDeepEqual(sharingKeys.mailbox("inbox"), sharingKeys.mailbox("sent"));
});

test("Account invalidation fences and erases every new sharing cache; Project and Team notices also invalidate the Type projection", async () => {
  setRequestConnectionEpoch(72);
  updateConnectionState({ compatible: true, identityVerified: true, transitioning: false, network: "online" });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  client.setQueryData(["deployment-probe", "principal"], { authed: true, principal: { id: "owner" } });
  for (const key of [sharingKeys.drafts, sharingKeys.draft("d"), sharingKeys.mailbox("inbox"), sharingKeys.importPreview("p"), ["account-center", "self"]]) {
    client.setQueryData(key, { private: "owner only" });
  }
  const listeners = new Set();
  const port = {
    owner: "main", state: async () => ({ type: "state", state: "connecting", epoch: 72 }),
    observe(listener) { listeners.add(listener); return () => listeners.delete(listener); },
  };
  const stop = initializeResourceChanges(client, port);
  try {
    for (const listener of [...listeners]) listener({ type: "change", change: { resource: "account", id: "principal://owner", sequence: 1 }, epoch: 72 });
    assert.equal(client.getQueryData(sharingKeys.drafts), undefined);
    assert.equal(client.getQueryData(sharingKeys.draft("d")), undefined);
    assert.equal(client.getQueryData(sharingKeys.mailbox("inbox")), undefined);
    assert.equal(client.getQueryData(sharingKeys.importPreview("p")), undefined);
    assert.equal(client.getQueryData(["account-center", "self"]), undefined);
    assert.equal(resourceAffectsQuery("project", projectTypeKeys.all), true);
    assert.equal(resourceAffectsQuery("team", projectTypeKeys.all), true);
    assert.equal(resourceAffectsQuery("team", sharingKeys.catalog("", "")), true);
    // Re-entering after the existing identity probe must read, not reuse an old user's snapshot.
    let reads = 0;
    await client.fetchQuery({ queryKey: sharingKeys.drafts, queryFn: async () => { reads++; return { drafts: [] }; } });
    assert.equal(reads, 1);
  } finally {
    stop(); client.clear(); setRequestConnectionEpoch(null);
    updateConnectionState({ compatible: true, identityVerified: true, transitioning: false });
  }
});

test("type application preserves every Project Type and cannot remove a missing required Role to evade the existing write gate", () => {
  const project = { slug: "research", title: "Research", revision: 4, status: "active", types: ["goal", "research"] };
  const catalog = { entries: ["goal", "research", "area"].map((key) => ({ key, status: "resolved" })) };
  assert.deepEqual(projectTypeChange(project, "area", true, catalog), ["area", "goal", "research"]);
  assert.deepEqual(projectTypeChange(project, "goal", false, catalog), ["research"]);
  assert.deepEqual(project.types, ["goal", "research"]);
  assert.throws(() => projectTypeChange(project, "research", false, { entries: [{ key: "goal", status: "resolved" }] }), /移除类型也不能绕过/);
  assert.throws(() => projectTypeChange({ ...project, status: "archived" }, "area", true, catalog), /只读/);
});

test("Account binding projection only offers actual live revocable kinds, deduplicating OAuth token rows", () => {
  const now = Date.parse("2026-11-26T00:00:00Z");
  const base = { label: "device", engine: "client", kind: "app_session", expires_at: null, revoked: false };
  const rows = [
    base, { ...base, label: "revoked", revoked: true }, { ...base, label: "expired", expires_at: "2020-01-01" },
    { ...base, label: "invalid-date", expires_at: "nope" }, { ...base, label: "bootstrap", kind: "bootstrap" },
    { ...base, label: "oauth-a", kind: "oauth_mcp", oauth_client_id: "client-a" },
    { ...base, label: "oauth-b", kind: "oauth_mcp", oauth_client_id: "client-a" },
    { ...base, label: "oauth-no-client", kind: "oauth_mcp" },
  ];
  assert.deepEqual(revocableAccountCredentials(rows, now).map((row) => row.label), ["device", "oauth-a"]);
});
