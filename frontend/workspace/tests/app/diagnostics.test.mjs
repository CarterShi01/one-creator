import assert from "node:assert/strict";
import test from "node:test";
import { ApiClient } from "../../src/query/api-client.ts";
import { beginOperation, configureDiagnostics, recordDiagnostic } from "../../src/platform/diagnostics.ts";
import { nativeFetch } from "../../../client/src/native.ts";

test("request ids and operation ids join concurrent completions without logging payloads", async () => {
  const records = [];
  const pending = [];
  configureDiagnostics({ append: async (entry) => { records.push(entry); } });
  const client = new ApiClient({
    fetch: async (_url, init) => {
      const requestId = new Headers(init.headers).get("x-request-id");
      assert.match(requestId, /^[a-f0-9-]{36}$/);
      return new Promise((resolve) => pending.push(() => resolve(new Response('{"ok":true}', { headers: { "x-request-id": requestId } }))));
    },
  });
  try {
    const first = beginOperation({ event: "click", control: "button", name: "保存" });
    const a = client.mutate("POST", "/v1/work/submit", { private: "input" });
    const second = beginOperation({ event: "command", control: "keyboard" });
    const b = client.get("/v1/work/tasks");
    pending[1](); pending[0]();
    await Promise.all([a, b]);
    const requests = records.filter((record) => record.type === "request");
    assert.equal(requests.find((record) => record.content.method === "GET").operationId, second);
    assert.equal(requests.find((record) => record.content.method === "POST").operationId, first);
    assert.notEqual(requests[0].content.requestId, requests[1].content.requestId);
    assert.doesNotMatch(JSON.stringify(records), /private|input/);
  } finally { configureDiagnostics(null); }
});

test("network failure, HTTP failure and broken storage are explicit without interrupting requests", async () => {
  const records = [];
  configureDiagnostics({ append: async (entry) => { records.push(entry); } });
  try {
    const offline = new ApiClient({ fetch: async () => { throw new TypeError("private"); } });
    await assert.rejects(offline.get("/v1/me"));
    assert.equal(records.at(-1).content.status, 0);
    const denied = new ApiClient({ fetch: async () => new Response('{"error":"forbidden"}', { status: 403 }) });
    await assert.rejects(denied.get("/v1/me"));
    assert.equal(records.at(-1).content.status, 403);
    assert.doesNotMatch(JSON.stringify(records), /private|forbidden/);
    configureDiagnostics({ append: async () => { throw new Error("storage"); } });
    recordDiagnostic("error", { event: "uncaught", error: "Error" });
    const ok = new ApiClient({ fetch: async () => new Response('{"ok":true}') });
    assert.deepEqual(await ok.get("/v1/me"), { ok: true });
  } finally { configureDiagnostics(null); }
});

test("an explicitly scoped client carries a deferred action and background reads do not inherit it", async () => {
  const records = [];
  configureDiagnostics({ append: async (entry) => { records.push(entry); } });
  const client = new ApiClient({ fetch: async () => new Response('{"ok":true}') });
  try {
    const first = beginOperation({ event: "click", control: "button" });
    const scoped = client.forOperation(first);
    await new Promise((resolve) => setTimeout(resolve, 5));
    beginOperation({ event: "click", control: "button" });
    await scoped.get("/v1/work/tasks");
    await new Promise((resolve) => setTimeout(resolve, 5));
    await client.get("/v1/me");
    const requests = records.filter((record) => record.type === "request");
    assert.equal(requests[0].operationId, first);
    assert.equal(requests[1].operationId, null);
  } finally { configureDiagnostics(null); }
});

test("operation context reaches native IPC without an extra HTTP header or a credential in the page", async () => {
  const calls = [];
  const client = new ApiClient({
    fetch: nativeFetch({
      api: { request: async (request) => {
        calls.push(request);
        return { status: 200, headers: { "content-type": "application/json" }, body: '{"ok":true}' };
      } },
    }),
  });
  const operationId = beginOperation({ event: "click", control: "button" });
  const scoped = client.forOperation(operationId);
  await new Promise((resolve) => setTimeout(resolve, 5));
  beginOperation({ event: "command", control: "keyboard" });
  await scoped.get("/v1/me");
  assert.equal(calls[0].operationId, operationId);
  assert.match(calls[0].headers["x-request-id"], /^[a-f0-9-]{36}$/);
  assert.equal(calls[0].headers["x-oc-operation-id"], undefined);
  assert.equal(calls[0].headers.authorization, undefined);
  await new Promise((resolve) => setTimeout(resolve, 5));
  await client.get("/v1/work/tasks");
  assert.equal(calls[1].operationId, null);
});

test("the native host owns request logging, avoiding duplicate renderer records", async () => {
  const records = [];
  configureDiagnostics({ capturesRequests: true, append: async (entry) => { records.push(entry); } });
  try {
    const client = new ApiClient({ fetch: async () => new Response('{"ok":true}') });
    await client.get("/v1/me");
    assert.equal(records.length, 0);
    beginOperation({ event: "click", control: "button" });
    assert.equal(records.length, 1);
    assert.equal(records[0].type, "action");
  } finally { configureDiagnostics(null); }
});
