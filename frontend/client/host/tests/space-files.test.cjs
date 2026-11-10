"use strict";

const assert = require("node:assert/strict");
const test = require("node:test");
const { createApiProxy, isTextType } = require("../lib/api-proxy.cjs");
const { isLocalOrigin, openPathRequest } = require("../lib/open-path.cjs");

test("binary responses cross the bridge as base64 and text stays UTF-8", async () => {
  const zip = Uint8Array.from([0x50, 0x4b, 0x03, 0x04, 0xff, 0x00, 0x80]);
  const responses = [
    new Response(zip, { status: 200, headers: { "content-type": "application/zip" } }),
    new Response('{"ok":"空间"}', { status: 200, headers: { "content-type": "application/json; charset=utf-8" } }),
  ];
  const proxy = createApiProxy({
    fetch: async () => responses.shift(),
    getConnection: async () => ({ origin: "https://oc.example", token: "t" }),
  });
  const binary = await proxy({ path: "/v1/space/export?history=0" });
  assert.equal(binary.bodyEncoding, "base64");
  assert.deepEqual([...Buffer.from(binary.body, "base64")], [...zip]);
  const text = await proxy({ path: "/v1/me" });
  assert.equal(text.bodyEncoding, undefined);
  assert.equal(text.body, '{"ok":"空间"}');
  assert.equal(isTextType("text/markdown"), true);
  assert.equal(isTextType(undefined), true);
  assert.equal(isTextType("application/octet-stream"), false);
});

test("opening the space folder is allowed only for a local server and an absolute path", () => {
  assert.equal(isLocalOrigin("http://127.0.0.1:8787"), true);
  assert.equal(isLocalOrigin("http://localhost:8787"), true);
  assert.equal(isLocalOrigin("https://oc.example"), false);
  assert.equal(isLocalOrigin(null), false);
  assert.equal(openPathRequest("/home/a/oc/content/projects", "http://127.0.0.1:8787", "linux"), "/home/a/oc/content/projects");
  assert.equal(openPathRequest("C:\\Users\\a\\oc\\content", "http://localhost:1", "win32"), "C:\\Users\\a\\oc\\content");
  assert.throws(() => openPathRequest("/home/a", "https://oc.example", "linux"), /本机/);
  assert.throws(() => openPathRequest("relative/path", "http://127.0.0.1:1", "linux"), /绝对路径/);
  assert.throws(() => openPathRequest("/home/a\u0000b", "http://127.0.0.1:1", "linux"));
  assert.throws(() => openPathRequest(42, "http://127.0.0.1:1", "linux"));
});

test("whole-space import bodies may exceed the ordinary request bound", () => {
  const { apiRequest } = require("../lib/api-proxy.cjs");
  const big = "x".repeat(9 * 1024 * 1024);
  assert.throws(() => apiRequest({ path: "/v1/project-resources/write", method: "POST", body: big }));
  assert.equal(apiRequest({ path: "/v1/space/import/preview", method: "POST", body: big }).body.length, big.length);
  assert.throws(() => apiRequest({ path: "/v1/space/import/preview", method: "POST", body: "x".repeat(97 * 1024 * 1024) }));
});
