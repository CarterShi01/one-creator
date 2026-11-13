"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");
const { createDeviceAuth } = require("../lib/device-auth.cjs");
const { createApiProxy } = require("../lib/api-proxy.cjs");

const origin = "https://fixture.invalid";
function deferred() {
  let resolve;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}
function callback(start, code) {
  const url = new URL(start.searchParams.get("redirect_uri"));
  url.searchParams.set("state", start.searchParams.get("state"));
  url.searchParams.set("code", code);
  return url.href;
}
function storeFixture() {
  const values = new Map();
  return { get: (key) => values.get(key), set: (key, value) => values.set(key, value), delete: (key) => values.delete(key) };
}

test("a canceled exchange cannot overwrite or finish a newer login", async () => {
  const store = storeFixture(), oldExchange = deferred(), entered = deferred();
  const opened = [], starts = [], revokes = [];
  const auth = createDeviceAuth({
    store,
    openBrowser: async (url) => {
      const start = new URL(url);
      starts.push(start);
      opened.shift()?.(start);
    },
    fetch: async (url, init) => {
      if (url.endsWith("/exchange")) {
        const code = JSON.parse(init.body).code;
        if (code === "old") { entered.resolve(); return oldExchange.promise; }
        return Response.json({ ok: true, token: "new-fixture-device-token", account_id: "new-account" });
      }
      revokes.push(init.headers.authorization);
      return Response.json({ ok: true });
    },
  });
  const nextStart = () => new Promise((resolve) => opened.push(resolve));
  const firstStarted = nextStart();
  const first = auth.begin(origin);
  const firstRejected = assert.rejects(first, /取消/);
  const firstCallback = fetch(callback(await firstStarted, "old"));
  await entered.promise;
  auth.cancel(origin);
  await firstRejected;
  const secondStarted = nextStart();
  const second = auth.begin(origin);
  const secondStart = await secondStarted;
  oldExchange.resolve(Response.json({ ok: true, token: "old-fixture-device-token", account_id: "old-account" }));
  assert.equal((await firstCallback).status, 400);
  assert.equal(auth.state(origin).phase, "waiting");
  assert.equal(store.get(origin), undefined);
  assert.deepEqual(revokes, ["Bearer old-fixture-device-token"]);
  const response = await fetch(callback(secondStart, "new"));
  assert.equal(response.status, 200);
  assert.equal((await second).account, "new-account");
  assert.equal(store.get(origin).token, "new-fixture-device-token");
});

test("signout removes the old credential immediately without deleting a subsequent login", async () => {
  const store = storeFixture(), revoke = deferred(), observed = [];
  store.set(origin, { token: "old-fixture-device-token", account: "old" });
  const auth = createDeviceAuth({ store, openBrowser: async () => {}, fetch: () => revoke.promise,
    onChange: (value) => observed.push(value.phase) });
  const pending = auth.signOut(origin);
  assert.equal(store.get(origin), undefined);
  assert.equal(observed[0], "signed_out");
  store.set(origin, { token: "new-fixture-device-token", account: "new" });
  revoke.resolve(Response.json({ ok: true }));
  const state = await pending;
  assert.equal(state.phase, "signed_in");
  assert.equal(state.account, "new");
  assert.equal(store.get(origin).token, "new-fixture-device-token");
});

test("a late unauthorized probe cannot forget a replacement credential", () => {
  const store = storeFixture();
  store.set(origin, { token: "new-fixture-device-token", account: "new" });
  const auth = createDeviceAuth({ store, openBrowser: async () => {}, fetch: async () => Response.json({}) });
  assert.equal(auth.forget(origin, "old-fixture-device-token").account, "new");
  assert.equal(store.get(origin).token, "new-fixture-device-token");
  assert.equal(auth.forget(origin, "new-fixture-device-token").phase, "signed_out");
});

test("raw device credentials in a response body or header never cross generic IPC", async () => {
  const token = "fixture-only-private-device-token";
  for (const response of [
    Response.json({ nested: { token } }),
    new Response("{}", { headers: { "content-type": "application/json", etag: token } }),
  ]) {
    const proxy = createApiProxy({ getConnection: async () => ({ origin, token }), fetch: async () => response });
    const value = await proxy({ path: "/v1/me" });
    assert.equal(value.status, 502);
    assert.equal(value.headers["x-oc-local-error"], "credential_response_blocked");
    assert.doesNotMatch(JSON.stringify(value), new RegExp(token));
  }
});
