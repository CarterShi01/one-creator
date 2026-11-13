"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const http = require("node:http");

const { resolveAppFile, APP_ORIGIN, isAppUrl } = require("../lib/app-protocol.cjs");
const { apiRequest, createApiProxy } = require("../lib/api-proxy.cjs");
const { createCredentialStore } = require("../lib/credential-store.cjs");
const { createDeviceAuth, deviceLabel } = require("../lib/device-auth.cjs");
const { serverCompatibility, trustedAppSender } = require("../lib/policy.cjs");

test("bundled interface is served from the app protocol with client-route fallback", () => {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "oc-app-"));
  fs.writeFileSync(path.join(root, "index.html"), "<html></html>");
  fs.mkdirSync(path.join(root, "assets"));
  fs.writeFileSync(path.join(root, "assets", "main.js"), "");
  const exists = (file) => fs.existsSync(file);
  assert.equal(resolveAppFile(root, `${APP_ORIGIN}/assets/main.js`, exists).file, path.join(root, "assets", "main.js"));
  assert.match(resolveAppFile(root, `${APP_ORIGIN}/assets/main.js`, exists).contentType, /javascript/);
  for (const route of ["/", "/cockpit", "/cockpit?v=agent", "/connect"]) {
    assert.equal(resolveAppFile(root, `${APP_ORIGIN}${route}`, exists).file, path.join(root, "index.html"), route);
  }
  assert.equal(resolveAppFile(root, `${APP_ORIGIN}/assets/missing.js`, exists).status, 404);
  for (const bad of ["/../secret.txt", "/%2e%2e/secret.txt", "/.env", "/assets/%5c..%5csecret"]) {
    assert.notEqual(resolveAppFile(root, `${APP_ORIGIN}${bad}`, exists).status, 200, bad);
  }
  assert.equal(resolveAppFile(root, "oc-app://other/index.html", exists).status, 404);
  assert.equal(resolveAppFile(root, "https://workspace/index.html", exists).status, 404);
});

test("bundled client routes are recognized without relying on custom URL.origin", () => {
  assert.equal(new URL(`${APP_ORIGIN}/cockpit`).origin, "null");
  for (const route of ["/", "/connect", "/cockpit?v=agent", "/handbook/01.html"]) {
    assert.equal(isAppUrl(`${APP_ORIGIN}${route}`), true, route);
  }
  for (const bad of ["https://workspace/cockpit", "oc-app://other/cockpit", "file:///cockpit", "not a URL"]) {
    assert.equal(isAppUrl(bad), false, bad);
  }
});

test("only the bundled app main frame receives product IPC", () => {
  const contents = { mainFrame: { url: `${APP_ORIGIN}/cockpit?v=agent` } };
  assert.equal(trustedAppSender({ sender: contents, senderFrame: contents.mainFrame }, contents), true);
  assert.equal(trustedAppSender({ sender: contents, senderFrame: { url: contents.mainFrame.url } }, contents), false);
  for (const url of ["https://oc.example/cockpit", "oc-app://other/", "file:///tmp/index.html"]) {
    const other = { mainFrame: { url } };
    assert.equal(trustedAppSender({ sender: other, senderFrame: other.mainFrame }, other), false, url);
  }
});

test("data requests are limited to /v1 of the connected server", () => {
  assert.deepEqual(apiRequest({ path: "/v1/me" }), { path: "/v1/me", method: "GET", headers: {}, body: undefined });
  const post = apiRequest({ path: "/v1/receipts", method: "post", headers: { "Content-Type": "application/json", Cookie: "x", Authorization: "Bearer y" }, body: "{}" });
  assert.deepEqual(post.headers, { "content-type": "application/json" });
  for (const bad of [
    { path: "https://evil.example/v1/me" }, { path: "/api/me" }, { path: "//evil.example/v1" },
    { path: "/v1/../admin" }, { path: "/v1/%2e%2e/admin" }, { path: "/v1/me", method: "TRACE" },
    { path: "/v1/me", body: "x" }, { path: "/v1/x", method: "POST", body: 1 },
    { path: "/v1/x", headers: { accept: "a\r\nb" } },
    { path: "/v1/auth/client/exchange", method: "POST", body: "{}" },
    { path: "/v1/auth/client/start" }, { path: "/v1/auth/logout" },
    { path: "/v1/changes" }, { path: "/v1/changes?extra=1" },
    { path: "/v1/%63hanges" }, { path: "/v1/%61uth/client/exchange", method: "POST", body: "{}" },
  ]) assert.throws(() => apiRequest(bad), JSON.stringify(bad));
});

test("the proxy attaches the device credential, never follows redirects and reports 401", async () => {
  const calls = [];
  const unauthorized = [];
  const responses = [
    new Response('{"ok":true}', { status: 200, headers: { "content-type": "application/json", etag: '"1"', "set-cookie": "x=y" } }),
    new Response(null, { status: 302, headers: { location: "https://evil.example" } }),
    new Response('{"error":"unauthorized"}', { status: 401 }),
  ];
  const proxy = createApiProxy({
    fetch: async (url, init) => { calls.push([url, init]); return responses.shift(); },
    getConnection: async () => ({ origin: "https://oc.example", token: "oc_app_session_abc" }),
    onUnauthorized: (origin) => unauthorized.push(origin),
  });
  const ok = await proxy({ path: "/v1/me" });
  assert.equal(ok.status, 200);
  assert.deepEqual(ok.headers, { "content-type": "application/json", etag: '"1"' });
  assert.equal(calls[0][0], "https://oc.example/v1/me");
  assert.equal(calls[0][1].headers.authorization, "Bearer oc_app_session_abc");
  assert.equal(calls[0][1].redirect, "manual");
  assert.equal(calls[0][1].credentials, "omit");
  assert.equal((await proxy({ path: "/v1/me" })).status, 502);
  assert.equal((await proxy({ path: "/v1/me" })).status, 401);
  assert.deepEqual(unauthorized, ["https://oc.example"]);
  const offline = createApiProxy({ fetch: async () => { throw new TypeError("fail"); }, getConnection: async () => ({ origin: "https://oc.example" }) });
  assert.equal((await offline({ path: "/v1/me" })).status, 0);
  const none = createApiProxy({ fetch: async () => { throw new Error("unused"); }, getConnection: async () => null });
  assert.equal((await none({ path: "/v1/me" })).status, 503);
});

test("device labels stay readable and unique per installation", () => {
  assert.equal(deviceLabel("MacBook-Pro", "darwin"), "oc-mac-macbook-pro");
  assert.equal(deviceLabel("MacBook-Pro", "darwin", "a1b2c3d4e5f6a7b8"), "oc-mac-macbook-pro-a1b2c3");
  assert.notEqual(deviceLabel("MacBook-Pro", "darwin", "a1b2c3d4"), deviceLabel("MacBook-Pro", "darwin", "ffeedd00"));
  assert.ok(deviceLabel("x".repeat(80), "win32", "abcdef0123").length <= 48);
  assert.ok(deviceLabel("x".repeat(80), "win32", "abcdef0123").endsWith("-abcdef"));
});

test("oversized proxied responses are refused while streaming", async () => {
  const chunk = new Uint8Array(1024 * 1024).fill(97);
  let sent = 0;
  const body = new ReadableStream({
    pull(controller) {
      if (sent >= 40) { controller.close(); return; }
      sent += 1;
      controller.enqueue(chunk);
    },
  });
  const proxy = createApiProxy({
    fetch: async () => new Response(body, { status: 200 }),
    getConnection: async () => ({ origin: "https://oc.example", token: "t" }),
  });
  const result = await proxy({ path: "/v1/big" });
  assert.equal(result.status, 502);
  assert.match(result.body, /response_too_large/);
  assert.ok(sent < 40, "the body is not read past the cap");
});

test("device sessions are sealed with the keychain before reaching disk", () => {
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), "oc-cred-")), "sessions.json");
  const store = createCredentialStore({
    file, encrypt: (value) => Buffer.from(`sealed:${value}`), decrypt: (buffer) => buffer.toString().replace(/^sealed:/, ""),
  });
  store.set("https://oc.example", { token: "oc_app_session_secret", label: "oc-mac-a", account: "alice" });
  assert.ok(!fs.readFileSync(file, "utf8").includes("oc_app_session_secret"));
  assert.equal(store.get("https://oc.example").token, "oc_app_session_secret");
  assert.equal(store.get("https://other.example"), null);
  assert.equal(store.delete("https://oc.example"), true);
  assert.equal(store.get("https://oc.example"), null);
  const locked = createCredentialStore({ file, encrypt: () => Buffer.alloc(0), decrypt: () => "", available: () => false });
  assert.throws(() => locked.set("https://oc.example", { token: "t" }));
});

test("compatible servers declare a supported API contract", () => {
  assert.equal(serverCompatibility({ schema: "oc.server-info/1", api_contract: 1 }).compatible, true);
  assert.equal(serverCompatibility({ schema: "oc.server-info/1", api_contract: 2 }).compatible, false);
  assert.equal(serverCompatibility(null).compatible, false);
  assert.equal(serverCompatibility({ schema: "other", api_contract: 1 }).compatible, false);
});

test("device login uses a one-time loopback callback with PKCE and stores the session", async () => {
  const saved = new Map();
  const store = { get: (o) => saved.get(o) ?? null, set: (o, v) => saved.set(o, { origin: o, ...v }), delete: (o) => saved.delete(o) };
  const exchanges = [];
  const revokes = [];
  let started;
  const auth = createDeviceAuth({
    store,
    label: deviceLabel("Alice's MacBook", "darwin"),
    fetch: async (url, init) => {
      if (url.endsWith("/v1/auth/client/exchange")) {
        const body = JSON.parse(init.body);
        exchanges.push(body);
        const crypto = require("node:crypto");
        const challenge = crypto.createHash("sha256").update(body.code_verifier).digest("base64url");
        assert.equal(challenge, started.searchParams.get("code_challenge"));
        return new Response(JSON.stringify({ ok: true, token: "oc_app_session_new", label: "oc-mac-alice-s-macbook", account_id: "alice" }), { status: 200 });
      }
      revokes.push([url, init.headers.authorization]);
      return new Response("{}", { status: 200 });
    },
    openBrowser: async (url) => {
      started = new URL(url);
      assert.equal(`${started.origin}${started.pathname}`, "https://oc.example/v1/auth/client/start");
      assert.equal(started.searchParams.get("device_label"), "oc-mac-alice-s-macbook");
      const callback = new URL(started.searchParams.get("redirect_uri"));
      assert.equal(callback.hostname, "127.0.0.1");
      // A forged state is rejected without ending the flow.
      await get(`${callback}?code=x&state=forged`, 400);
      await get(`${callback}?code=one-time&state=${started.searchParams.get("state")}`, 200);
    },
  });
  assert.deepEqual(auth.state("https://oc.example"), { phase: "signed_out", origin: "https://oc.example" });
  const result = await auth.begin("https://oc.example");
  assert.equal(result.phase, "signed_in");
  assert.equal(exchanges[0].code, "one-time");
  assert.equal(saved.get("https://oc.example").token, "oc_app_session_new");
  assert.equal(auth.state("https://oc.example").phase, "signed_in");
  await auth.signOut("https://oc.example");
  assert.deepEqual(revokes, [["https://oc.example/v1/auth/client/revoke", "Bearer oc_app_session_new"]]);
  assert.equal(auth.state("https://oc.example").phase, "signed_out");
});

test("device login can be cancelled and times out", async () => {
  const store = { get: () => null, set: () => {}, delete: () => false };
  const auth = createDeviceAuth({ store, fetch: async () => { throw new Error("unused"); }, openBrowser: async () => {}, timeoutMs: 50 });
  await assert.rejects(auth.begin("https://oc.example"), /超时/);
  const again = auth.begin("https://oc.example");
  auth.cancel();
  await assert.rejects(again, /取消/);
});

function get(url, expected) {
  return new Promise((resolve, reject) => {
    http.get(url, (response) => {
      response.resume();
      response.on("end", () => {
        try { assert.equal(response.statusCode, expected); resolve(); } catch (error) { reject(error); }
      });
    }).on("error", reject);
  });
}
