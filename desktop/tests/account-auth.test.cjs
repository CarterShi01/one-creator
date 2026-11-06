"use strict";

const assert = require("node:assert/strict");
const { createHash, randomBytes } = require("node:crypto");
const { createServer } = require("node:http");
const test = require("node:test");
const { createAccountAuth } = require("../lib/account-auth.cjs");

const account = { id: "acct_fixture", email: "person@example.com", display_name: "Person" };
const tick = () => new Promise((resolve) => setTimeout(resolve, 5));
async function until(predicate) {
  for (let i = 0; i < 200; i++) { if (await predicate()) return; await tick(); }
  assert.fail("Timed out waiting for account state");
}

test("account names retain multibyte UTF-8 characters split across response chunks", async () => {
  const multilingual = { ...account, display_name: "上下文创作者 🐙" };
  const bytes = Buffer.from(JSON.stringify({ account: multilingual }), "utf8");
  const auth = createAccountAuth({
    officialOrigin: "https://official.example",
    session: { cookies: { async get() {
      return [{ name: "oc_home_session", value: `home1.${"t".repeat(43)}`,
        httpOnly: true, hostOnly: true, path: "/", secure: true }];
    } } },
    openBrowser: async () => {},
    fetcher: async () => new Response(new ReadableStream({
      start(controller) {
        for (const byte of bytes) controller.enqueue(Uint8Array.of(byte));
        controller.close();
      },
    }), { headers: { "content-type": "application/json" } }),
  });
  assert.deepEqual(await auth.getState(), { phase: "signed_in", account: multilingual, error: null });
});

async function fixture(t, options = {}) {
  const calls = [];
  const opened = [];
  let issued = null;
  const activeTokens = new Set();
  let stored = [];
  let request;
  let consumed = false;
  let cancelled = false;
  let cancelledCount = 0;
  let loggedOut = false;
  let origin;
  let releaseFlush;
  let flushStarted = false;
  const server = createServer(async (req, res) => {
    let text = "";
    for await (const chunk of req) text += chunk;
    const body = text ? JSON.parse(text) : null;
    calls.push({ path: req.url, body, headers: req.headers });
    const send = (status, body, headers = {}) => {
      res.writeHead(status, { "content-type": "application/json", ...headers });
      res.end(JSON.stringify(body));
    };
    if (req.url === "/api/native-auth/start") {
      request = body;
      assert.equal(body.code_challenge_method, "S256");
      assert.equal(req.headers.origin, undefined);
      assert.equal(body.code_verifier, undefined);
      const requestId = "r".repeat(43);
      return send(201, {
        request_id: requestId, cancel_token: "c".repeat(43),
        authorization_path: options.unsafeUrl ?? `/desktop-auth?request=${requestId}`,
        expires_at: new Date(Date.now() + 600000).toISOString(),
      });
    }
    if (req.url === "/api/native-auth/exchange") {
      assert.equal(body.redirect_uri, request.redirect_uri);
      assert.equal(body.state, request.state);
      assert.equal(createHash("sha256").update(body.code_verifier).digest("base64url"), request.code_challenge);
      assert.equal(body.code, "k".repeat(43));
      if (options.exchangeFailure) return send(400, { error: "secret-error-description" });
      if (cancelled || consumed) return send(400, { error: "invalid_grant" });
      consumed = true;
      issued = `home1.${randomBytes(32).toString("base64url")}`;
      activeTokens.add(issued);
      return send(200, { account }, {
        "set-cookie": `oc_home_session=${issued}; Path=/; HttpOnly; SameSite=Strict; Max-Age=3600`,
      });
    }
    if (req.url === "/api/native-auth/cancel") {
      assert.equal(body.cancel_token, "c".repeat(43));
      cancelled = true;
      cancelledCount++;
      activeTokens.delete(issued);
      issued = null;
      return send(200, { cancelled: true });
    }
    if (req.url === "/api/native-auth/logout") {
      loggedOut = true;
      assert.equal(req.headers.cookie, `oc_home_session=${issued}`);
      if (options.logoutFailure) return send(503, { error: "secret-error-description" });
      activeTokens.delete(issued);
      issued = null;
      return send(200, { signed_out: true });
    }
    if (req.url === "/api/home") {
      const token = req.headers.cookie?.replace(/^oc_home_session=/, "");
      if (!activeTokens.has(token)) return send(401, { error: "official_session_required" });
      return send(200, { account });
    }
    send(404, { error: "not_found" });
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
  const cookies = {
    async get() { return stored; },
    async set(value) {
      if (options.cookieFailure) throw new Error("secret-cookie-error");
      stored = [{ ...value, hostOnly: true }];
    },
    async remove() { stored = []; },
    async flushStore() {
      if (options.delayFlush && !flushStarted) {
        flushStarted = true;
        await new Promise((resolve) => { releaseFlush = resolve; });
      }
    },
  };
  const auth = createAccountAuth({
    officialOrigin: origin, session: { cookies },
    openBrowser: async (url) => { opened.push(url); },
    ...(options.timeoutMs ? { timeoutMs: options.timeoutMs } : {}),
  });
  t.after(async () => { await auth.cancel(); server.closeAllConnections(); server.close(); });
  return {
    auth, calls, opened, cookies, origin, request: () => request, stored: () => stored,
    cancelled: () => cancelledCount, loggedOut: () => loggedOut,
    flushing: () => flushStarted,
    releaseFlush: () => releaseFlush(),
    seedSession() {
      const token = `home1.${randomBytes(32).toString("base64url")}`;
      activeTokens.add(token);
      stored = [{ name: "oc_home_session", value: token, path: "/", httpOnly: true,
        secure: false, hostOnly: true, sameSite: "strict", expirationDate: Date.now() / 1000 + 3600 }];
      return stored[0];
    },
    async ready() { await until(() => opened.length > 0); },
    async complete(patch = {}) {
      const callback = new URL(request.redirect_uri);
      callback.searchParams.set("state", patch.state ?? request.state);
      callback.searchParams.set("code", "k".repeat(43));
      return fetch(patch.url ?? callback, { ...(patch.headers ? { headers: patch.headers } : {}) });
    },
  };
}

test("begin returns while the system browser works; exact loopback callback installs only the Home HttpOnly cookie", async (t) => {
  const f = await fixture(t);
  assert.deepEqual(await f.auth.getState(), { phase: "signed_out", account: null, error: null });
  const initial = await f.auth.begin();
  assert.deepEqual(initial, { phase: "waiting", account: null, error: null });
  assert.equal((await f.auth.begin()).phase, "waiting");
  await f.ready();
  assert.equal(f.opened.length, 1);
  assert.equal(new URL(f.opened[0]).origin, f.origin);
  assert.equal(new URL(f.opened[0]).pathname, "/desktop-auth");
  assert.match(f.request().redirect_uri, /^http:\/\/127\.0\.0\.1:\d+\/oc-account\/callback$/);
  assert.equal((await f.complete({ state: "x".repeat(43) })).status, 400);
  assert.equal((await f.auth.getState()).phase, "waiting");
  const wrongPath = new URL(f.request().redirect_uri); wrongPath.pathname = "/not-the-callback";
  assert.equal((await f.complete({ url: wrongPath })).status, 400);
  assert.equal((await f.complete({ headers: { origin: "https://evil.example" } })).status, 400);
  const response = await f.complete();
  assert.equal(response.status, 200);
  assert.match(await response.text(), /Return to the application/);
  assert.deepEqual(await f.auth.getState(), { phase: "signed_in", account, error: null });
  assert.equal(f.stored()[0].httpOnly, true);
  assert.equal(f.stored()[0].sameSite, "strict");
  assert.equal(f.stored()[0].path, "/");
  assert.equal(Object.keys(await f.auth.getState()).join(","), "phase,account,error");
  for (const value of [...f.opened, JSON.stringify(await f.auth.getState())]) {
    assert.equal(value.includes("home1."), false);
    assert.equal(value.includes(f.request().state), false);
    assert.equal(value.includes("code_verifier"), false);
  }
  const restored = createAccountAuth({ officialOrigin: f.origin, session: { cookies: f.cookies }, openBrowser: async () => {} });
  assert.deepEqual(await restored.getState(), { phase: "signed_in", account, error: null });
  assert.deepEqual(await f.auth.logout(), { phase: "signed_out", account: null, error: null });
  assert.equal(f.loggedOut(), true);
  assert.deepEqual(f.stored(), []);
});

test("cancel and timeout close the same app callback and cancel the official request", async (t) => {
  const f = await fixture(t);
  await f.auth.begin(); await f.ready();
  assert.deepEqual(await f.auth.cancel(), { phase: "signed_out", account: null, error: null });
  assert.equal(f.cancelled(), 1);
  await assert.rejects(() => f.complete());
  const expiring = await fixture(t, { timeoutMs: 100 });
  await expiring.auth.begin(); await expiring.ready();
  await until(async () => (await expiring.auth.getState()).phase === "error");
  assert.equal((await expiring.auth.getState()).error, "sign_in_expired");
  await until(() => expiring.cancelled() === 1);
  const immediate = await fixture(t);
  await immediate.auth.begin();
  assert.equal((await immediate.auth.cancel()).phase, "signed_out");
  await tick();
  assert.equal(immediate.opened.length, 0);
});

test("unsafe official browser URLs never open, native failures never expose raw secrets", async (t) => {
  const bad = await fixture(t, { unsafeUrl: "https://evil.example/desktop-auth" });
  await bad.auth.begin();
  await until(async () => (await bad.auth.getState()).phase === "error");
  assert.deepEqual(bad.opened, []);
  assert.equal((await bad.auth.getState()).error, "sign_in_failed");
  for (const options of [{ exchangeFailure: true }, { cookieFailure: true }]) {
    const f = await fixture(t, options);
    await f.auth.begin(); await f.ready();
    assert.equal((await f.complete()).status, 400);
    const state = await f.auth.getState();
    assert.equal(state.phase, "error");
    assert.equal(state.error, "sign_in_failed");
    assert.equal(JSON.stringify(state).includes("secret"), false);
    assert.deepEqual(f.stored(), []);
    await until(() => f.cancelled() === 1);
  }
});

test("failed revocation is not reported as successful logout", async (t) => {
  const f = await fixture(t, { logoutFailure: true });
  await f.auth.begin(); await f.ready(); await f.complete();
  const state = await f.auth.logout();
  assert.equal(state.phase, "error");
  assert.equal(state.error, "logout_failed");
  assert.equal(f.stored().length, 1);
});

test("cancellation during cookie persistence restores the prior session and cannot report signed in", async (t) => {
  const f = await fixture(t, { delayFlush: true });
  const original = structuredClone(f.seedSession());
  assert.equal((await f.auth.getState()).phase, "signed_in");
  await f.auth.begin(); await f.ready();
  const completing = f.complete();
  await until(f.flushing);
  const cancelling = f.auth.cancel();
  await until(() => f.cancelled() === 1);
  f.releaseFlush();
  assert.equal((await completing).status, 400);
  assert.deepEqual(await cancelling, { phase: "signed_in", account, error: null });
  assert.equal(f.stored()[0].value, original.value);
});

test("only HTTPS official origins or a literal development loopback origin are accepted", () => {
  for (const officialOrigin of [
    "http://official.example", "https://user:password@official.example", "https://official.example/path",
    "https://official.example/?token=secret", "https://official.example/#secret",
  ]) assert.throws(() => createAccountAuth({ officialOrigin, session: { cookies: {} }, openBrowser() {} }));
});
