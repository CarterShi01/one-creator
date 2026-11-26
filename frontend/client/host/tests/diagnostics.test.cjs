"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const { randomUUID } = require("node:crypto");
const { gunzipSync } = require("node:zlib");
const { createDiagnostics, safePath, safeRoute } = require("../lib/diagnostics.cjs");
const { createApiProxy, apiRequest } = require("../lib/api-proxy.cjs");
const { createDiagnosticRequest, createDiagnosticFetch } = require("../lib/diagnostic-request.cjs");
const { AsyncLocalStorage } = require("node:async_hooks");

function fixture(t, options = {}) {
  const directory = fs.mkdtempSync(path.join(os.tmpdir(), "oc-diagnostics-"));
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));
  return { directory, log: createDiagnostics({ directory, ...options }) };
}
const action = (operationId = randomUUID()) => ({ type: "action", operationId, content: { event: "click", control: "button", name: "保存", ordinal: 3 } });

test("exports join a click to each request without content, credentials, query strings or dynamic names", async (t) => {
  const { directory, log } = fixture(t);
  const operationId = randomUUID();
  const requestId = randomUUID();
  log.append({ ...action(operationId), content: { ...action().content, body: "private input", token: "secret", cookie: "secret", name: "private title" } });
  const proxy = createApiProxy({
    fetch: async (_url, init) => {
      assert.equal(init.headers["x-request-id"], requestId);
      return new Response('{"private":"response"}', { headers: { "x-request-id": requestId } });
    },
    getConnection: async () => ({ origin: "https://example.test", token: "secret" }),
  });
  const result = await proxy({ path: "/v1/project-resources/search?q=private", headers: { "x-request-id": requestId } });
  assert.equal(result.headers["x-request-id"], requestId);
  log.append({ type: "request", operationId, content: { event: "request", method: "GET", path: "/v1/project-resources/search?q=private", requestId, status: result.status, durationMs: 42, response: result.body } });
  log.append({ type: "navigation", operationId, content: { event: "navigate", from: "/cockpit?v=projects&obj=private", to: "/cockpit?v=work&task=private" } });
  log.append({ type: "error", operationId, content: { event: "uncaught", error: "TypeError", message: "private input", stack: "private" } });
  const exported = gunzipSync(log.export()).toString();
  assert.doesNotMatch(exported, /private|secret|response|cookie|token|body|message|stack/);
  const records = exported.trim().split("\n").map(JSON.parse);
  assert.equal(records.length, 4);
  assert.ok(records.every((record) => record.operationId === operationId && record.sessionId === log.sessionId));
  assert.equal(records[1].content.requestId, requestId);
  assert.equal(records[1].content.status, 200);
  assert.equal(log.read(operationId).records.length, 4);
  assert.equal(log.read(randomUUID()).records.length, 0);
  assert.equal(fs.readdirSync(directory).filter((name) => name.endsWith(".jsonl")).length, 1);
});

test("retains no more than 20 MB or 7 days, rolls whole JSONL records, and bounds the panel", (t) => {
  let time = Date.now();
  const { directory, log } = fixture(t, { now: () => time, maxBytes: 2400, fileBytes: 600 });
  for (let index = 0; index < 60; index += 1) { time += 1; log.append(action()); }
  const files = fs.readdirSync(directory).filter((name) => name.endsWith(".jsonl"));
  assert.ok(files.length > 1);
  assert.ok(files.reduce((sum, name) => sum + fs.statSync(path.join(directory, name)).size, 0) <= 2400);
  assert.ok(log.read().records.length < 60);
  time += 7 * 24 * 60 * 60 * 1000;
  assert.equal(log.read().records.length, 0);
  assert.equal(gunzipSync(log.export()).length, 0);
  const full = createDiagnostics({ directory, now: () => time });
  for (let index = 0; index < 510; index += 1) full.append(action());
  assert.equal(full.read().records.length, 500);
  assert.equal(gunzipSync(full.export()).toString().trim().split("\n").length, 510);
});

test("default enabled, disable persists across restarts, clear does not re-enable", (t) => {
  const { directory, log } = fixture(t);
  assert.equal(log.read().enabled, true);
  log.append(action());
  assert.equal(log.setEnabled(false).enabled, false);
  log.append(action());
  const restarted = createDiagnostics({ directory });
  assert.notEqual(restarted.sessionId, log.sessionId);
  assert.equal(restarted.read().enabled, false);
  assert.equal(restarted.read().records.length, 1);
  assert.equal(restarted.clear().records.length, 0);
  assert.equal(restarted.read().enabled, false);
});

test("corrupt settings report an error rather than silently re-enabling a possible opt-out", (t) => {
  const { directory } = fixture(t);
  fs.writeFileSync(path.join(directory, "settings.json"), "{truncated");
  const log = createDiagnostics({ directory, warn: () => {} });
  assert.equal(log.read().enabled, false);
  assert.ok(log.read().error);
  log.append(action());
  assert.equal(log.read().records.length, 0);
  assert.equal(log.setEnabled(true).enabled, true);
  log.append(action());
  assert.equal(log.read().records.length, 1);
});

test("disk failures never break logging and are reported in diagnostics", (t) => {
  const { directory } = fixture(t);
  const blocked = path.join(directory, "not-a-directory");
  fs.writeFileSync(blocked, "");
  const warnings = [];
  const log = createDiagnostics({ directory: blocked, warn: (warning) => warnings.push(warning) });
  assert.doesNotThrow(() => log.append(action()));
  assert.doesNotThrow(() => log.append(action()));
  assert.ok(log.read().error);
  assert.equal(warnings.length, 1);
  assert.throws(() => log.export(), /日志文件暂不可用/);
});

test("IPC schema and correlation headers reject malformed input", (t) => {
  const { log } = fixture(t);
  assert.throws(() => log.append({ type: "body", content: { event: "click" } }));
  assert.throws(() => log.append({ ...action(), operationId: "secret" }));
  assert.throws(() => log.read("secret"));
  assert.throws(() => log.setEnabled("false"));
  assert.throws(() => apiRequest({ path: "/v1/me", headers: { "x-request-id": "arbitrary private text" } }));
  assert.equal(safePath("/v1/space/files/private-name?token=secret"), "/v1/space/files/:resource");
  assert.equal(safePath("/v1/agent/overview"), "/v1/agent/overview");
  assert.equal(safeRoute("/cockpit?v=private&path=private"), "/cockpit");
  log.append({ type: "error", content: { event: "request-failed", stage: "ipc", method: "GET",
    path: "/v1/agent/overview", error: "Error", code: "ipc_channel_closed" } });
  assert.equal(log.read().records.at(-1).content.code, "ipc_channel_closed");
});

test("noncanonical or corrupted timestamps cannot smuggle text through a diagnostic export", (t) => {
  const { directory, log } = fixture(t, { warn: () => {} });
  log.append(action());
  const file = fs.readdirSync(directory).find((name) => name.endsWith(".jsonl"));
  const record = log.read().records[0];
  fs.writeFileSync(path.join(directory, file), JSON.stringify({
    ...record, time: `${new Date().toUTCString()} (private-input)`,
  }) + "\n");
  assert.ok(log.read().error);
  assert.throws(() => log.export(), /日志文件暂不可用/);
});

test("the production 20 MB ceiling prunes files before an append", (t) => {
  const { directory, log } = fixture(t);
  log.append(action());
  const record = JSON.stringify(log.read().records[0]) + "\n";
  const megabyte = record.repeat(Math.ceil(1024 * 1024 / Buffer.byteLength(record)));
  const time = Date.now();
  for (let index = 0; index < 21; index += 1) {
    fs.writeFileSync(path.join(directory, `${time}-${randomUUID()}-${index}.jsonl`), megabyte);
  }
  log.append(action());
  const total = fs.readdirSync(directory).filter((name) => name.endsWith(".jsonl"))
    .reduce((sum, name) => sum + fs.statSync(path.join(directory, name)).size, 0);
  assert.ok(total <= 20 * 1024 * 1024);
  assert.ok(total > 18 * 1024 * 1024);
});

test("main-process requests preserve operation context across async completions and log offline responses", async (t) => {
  const { log } = fixture(t);
  const context = new AsyncLocalStorage();
  const write = (type, content) => log.append({ type, content, operationId: context.getStore() ?? null });
  const pending = [];
  const request = createDiagnosticRequest({
    request: async (value) => new Promise((resolve) => pending.push(() => resolve({
      status: value.path === "/v1/me" ? 200 : 503, headers: {}, body: "private",
    }))),
    log: write,
  });
  const first = randomUUID();
  const second = randomUUID();
  const a = context.run(first, () => request({ path: "/v1/me" }));
  const b = context.run(second, () => request({ path: "/v1/work/tasks" }));
  pending[1](); pending[0]();
  await Promise.all([a, b]);
  const records = log.read().records;
  assert.equal(records.find((record) => record.content.status === 200).operationId, first);
  assert.equal(records.find((record) => record.content.status === 503).operationId, second);
  assert.ok(records.every((record) => record.content.requestId));
  assert.doesNotMatch(gunzipSync(log.export()).toString(), /private/);
});

test("host sign-in and status fetches send request ids and never log credentials", async (t) => {
  const { log } = fixture(t);
  const write = (type, content) => log.append({ type, content, operationId: null });
  const fetch = createDiagnosticFetch({
    fetch: async (_url, init) => {
      assert.match(new Headers(init.headers).get("x-request-id"), /^[a-f0-9-]{36}$/);
      return new Response("private");
    },
    log: write,
  });
  await fetch("https://example.test/v1/auth/client/exchange?code=private", {
    method: "POST", headers: { authorization: "private" }, body: "private",
  });
  assert.equal(log.read().records[0].content.status, 200);
  assert.doesNotMatch(gunzipSync(log.export()).toString(), /private|authorization|body/);
});
