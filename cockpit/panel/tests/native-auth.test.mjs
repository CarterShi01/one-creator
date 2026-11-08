import assert from "node:assert/strict";
import { createHash, generateKeyPairSync, randomBytes } from "node:crypto";
import { createServer } from "node:http";
import test from "node:test";
import { HOME_STATE_SCHEMA } from "../dist/contract/home.js";
import { checksumOf, loadHomeState, validateHomeState } from "../dist/panel/src/home/file-store.js";
import { createHomeBackup, verifyHomeBackup } from "../dist/panel/src/home/backup.js";
import { NativeAuthService, handleNativeAuth } from "../dist/panel/src/home/native-auth.js";
import { HomeService } from "../dist/panel/src/home/service.js";
import { WorkosIdentityClient } from "../dist/panel/src/identity-client.js";
import { existingHomeHandoffLogin, homeHandoffLoginPage } from "../dist/panel/src/home/handoff-login.js";
import { IdentityHandoffSigner, OfficialIdentityHandoffService } from "../dist/panel/src/home/handoff.js";
import { HomeHandoffIdentityClient } from "../dist/panel/src/home-handoff-client.js";
import { publicKeyThumbprint } from "../dist/panel/src/home/activation.js";

const digest = (value) => createHash("sha256").update(value).digest("base64url");
const identity = { issuer: "https://idp.example", subject: "person", email: "person@example.com", displayName: "Person" };
function fixture() {
  let now = Date.parse("2026-11-06T00:00:00Z");
  const initial = {
    schema: HOME_STATE_SCHEMA, revision: 0, accounts: [], sessions: [], instances: [],
    checkouts: [], billingEvents: [], activations: [], claimChallenges: [], claims: [], nativeGrants: [],
  };
  let persisted = JSON.stringify({ ...initial, checksum: checksumOf(initial) });
  const repository = {
    read: () => validateHomeState(JSON.parse(persisted)),
    update(mutate) {
      const { checksum, ...draft } = this.read();
      const result = mutate(draft);
      draft.revision++;
      persisted = JSON.stringify(validateHomeState({ ...draft, checksum: checksumOf(draft) }));
      return result;
    },
  };
  const home = new HomeService(repository, () => now);
  const service = new NativeAuthService(repository, () => now);
  const verifier = randomBytes(48).toString("base64url");
  const state = randomBytes(32).toString("base64url");
  const input = {
    redirect_uri: "http://127.0.0.1:49152/oc-account/callback",
    state, code_challenge_method: "S256", code_challenge: digest(verifier),
  };
  const start = () => service.start(input);
  const approve = (request, token) => service.approve({
    request_id: request.request_id,
    csrf_token: service.request(request.request_id, token).csrf_token,
  }, token);
  const exchangeInput = (approved) => ({
    code: new URL(approved.redirect_url).searchParams.get("code"), state,
    code_verifier: verifier, redirect_uri: input.redirect_uri,
  });
  return { repository, home, service, input, start, approve, exchangeInput,
    advance: (ms) => { now += ms; },
    restart: () => new NativeAuthService(repository, () => now),
    persisted: () => persisted,
  };
}

test("native grants require explicit browser approval and persist digest-only credentials across restart", () => {
  const f = fixture();
  const request = f.start();
  assert.equal(f.service.request(request.request_id, null).account, null);
  assert.equal(f.repository.read().sessions.length, 0);
  const browser = f.home.signIn(identity, 3600);
  const approved = f.approve(request, browser.token);
  assert.equal(new URL(approved.redirect_url).origin, "http://127.0.0.1:49152");
  assert.equal(new URL(approved.redirect_url).pathname, "/oc-account/callback");
  const input = f.exchangeInput(approved);
  const native = f.restart().exchange(input, 3600);
  assert.deepEqual(f.home.authenticate(native.token), browser.account);
  assert.equal(f.repository.read().instances.length, 0);
  for (const secret of [browser.token, native.token, input.code, input.code_verifier, request.cancel_token]) {
    assert.equal(f.persisted().includes(secret), false);
  }
  assert.throws(() => f.service.exchange(input, 3600), (error) => error.code === "invalid_grant");
  f.home.revoke(native.token);
  assert.equal(f.home.authenticate(native.token), null);
  assert.deepEqual(f.home.authenticate(browser.token), browser.account);
});

test("state, verifier, callback, approval session and CSRF are bound without consuming a valid grant", () => {
  const f = fixture();
  const request = f.start();
  const browser = f.home.signIn(identity, 3600);
  assert.throws(() => f.service.approve({ request_id: request.request_id, csrf_token: "x".repeat(43) }, browser.token),
    (error) => error.code === "invalid_csrf");
  const detail = f.service.request(request.request_id, browser.token);
  const other = f.home.signIn({ ...identity, subject: "other", email: "other@example.com" }, 3600);
  assert.throws(() => f.service.approve({ request_id: request.request_id, csrf_token: detail.csrf_token }, other.token),
    (error) => error.code === "invalid_csrf");
  assert.throws(() => f.service.approve({ request_id: request.request_id, csrf_token: detail.csrf_token }, "home1.machine"),
    (error) => error.code === "official_session_required");
  const approved = f.approve(request, browser.token);
  const input = f.exchangeInput(approved);
  for (const patch of [
    { state: "x".repeat(43) }, { code_verifier: "x".repeat(43) },
    { redirect_uri: "http://127.0.0.1:49153/oc-account/callback" },
    { code: "x".repeat(43) },
  ]) assert.throws(() => f.service.exchange({ ...input, ...patch }, 3600), (error) => error.code === "invalid_grant");
  const result = f.service.exchange(input, 3600);
  assert.equal(result.account.id, browser.account.id);
  assert.throws(() => f.approve(request, browser.token));
});

test("redirects are exact IPv4 loopback, bounded requests use only S256", () => {
  const f = fixture();
  for (const redirect_uri of [
    "https://evil.example/oc-account/callback", "http://localhost:1234/oc-account/callback",
    "http://0.0.0.0:1234/oc-account/callback", "http://[::1]:1234/oc-account/callback",
    "http://127.0.0.1:1234/other", "http://127.0.0.1:1234/oc-account/callback?x=1",
    "http://127.0.0.1:1234/oc-account/callback#x", "http://127.0.0.1:65536/oc-account/callback",
    "http://127.0.0.1:0/oc-account/callback",
  ]) assert.throws(() => f.service.start({ ...f.input, redirect_uri }));
  for (const patch of [{ code_challenge_method: "plain" }, { state: "tiny" }, { code_challenge: "tiny" }]) {
    assert.throws(() => f.service.start({ ...f.input, ...patch }));
  }
});

test("v5 persistence and historical backups migrate while active sessions and grants never enter backups", () => {
  const f = fixture();
  const { checksum, nativeGrants, ...current } = f.repository.read();
  const old = { ...current, schema: "contextoctopus.home-state/5" };
  const oldState = { ...old, checksum: checksumOf(old) };
  const loaded = loadHomeState(oldState);
  assert.equal(loaded.migrated, true);
  assert.equal(loaded.state.schema, HOME_STATE_SCHEMA);
  assert.deepEqual(loaded.state.nativeGrants, []);
  const unsignedBackup = {
    schema: "contextoctopus.home-backup/1", created_at: "2026-11-06T00:00:00Z",
    source_revision: 0, state: { ...oldState, revision: 1 }, state_checksum: "",
  };
  unsignedBackup.state.checksum = checksumOf({ ...old, revision: 1 });
  unsignedBackup.state_checksum = unsignedBackup.state.checksum;
  const restored = verifyHomeBackup({ ...unsignedBackup, backup_checksum: checksumOf(unsignedBackup) });
  assert.equal(restored.state.schema, HOME_STATE_SCHEMA);
  assert.deepEqual(verifyHomeBackup(restored), restored);
  f.start();
  f.home.signIn(identity, 3600);
  const backup = createHomeBackup(f.repository);
  assert.deepEqual(backup.state.sessions, []);
  assert.deepEqual(backup.state.nativeGrants, []);
  assert.equal(backup.state.accounts.length, 1);
});

test("expiry, cancellation and logout races cannot reinstate a session", () => {
  for (const when of ["pending", "approved", "consumed"]) {
    const f = fixture();
    const request = f.start();
    const browser = f.home.signIn(identity, 3600);
    const approved = when === "pending" ? null : f.approve(request, browser.token);
    const native = when === "consumed" ? f.service.exchange(f.exchangeInput(approved), 3600) : null;
    assert.throws(() => f.service.cancel({ request_id: request.request_id, cancel_token: "x".repeat(43) }));
    f.restart().cancel(request);
    assert.throws(() => f.approve(request, browser.token));
    if (approved) assert.throws(() => f.service.exchange(f.exchangeInput(approved), 3600));
    if (native) assert.equal(f.home.authenticate(native.token), null);
    assert.ok(f.home.authenticate(browser.token));
  }
  const f = fixture();
  const request = f.start();
  const browser = f.home.signIn(identity, 3600);
  const approved = f.approve(request, browser.token);
  f.advance(60000);
  assert.throws(() => f.service.exchange(f.exchangeInput(approved), 3600), (error) => error.code === "invalid_grant");
  f.advance(600000);
  assert.throws(() => f.service.request(request.request_id, browser.token), (error) => error.code === "request_expired");
});

test("native Home sessions reuse verified private SSO without an embedded IdP or membership bypass", () => {
  const f = fixture();
  const { privateKey, publicKey } = generateKeyPairSync("ed25519");
  const key = publicKey.export({ type: "spki", format: "pem" }).toString();
  const officialOrigin = "https://home.example";
  const signer = new IdentityHandoffSigner(
    Buffer.from(privateKey.export({ type: "pkcs8", format: "pem" })).toString("base64"), officialOrigin,
  );
  const handoff = new OfficialIdentityHandoffService(f.repository, signer);
  const browser = f.home.signIn(identity, 3600);
  f.home.ensureConfiguredInstance(browser.account.id, {
    id: "private-fixture", name: "Private", placement: "existing_server",
    cockpitPath: "https://private.example/cockpit", version: null,
    publicKeyPem: key, publicKeyThumbprint: publicKeyThumbprint(key),
  });
  const request = f.start();
  const native = f.service.exchange(f.exchangeInput(f.approve(request, browser.token)), 3600);
  const client = new HomeHandoffIdentityClient({
    officialOrigin, publicOrigin: "https://private.example", instanceId: "private-fixture",
    instancePublicKeyThumbprint: publicKeyThumbprint(key),
    verificationPublicKeyBase64: Buffer.from(key).toString("base64"), assertionSecret: "s".repeat(64),
  });
  const begin = new URL(client.begin("/cockpit?project=one"));
  const returnTo = `${begin.pathname}${begin.search}`;
  const page = homeHandoffLoginPage(returnTo);
  assert.match(page.body, /http-equiv="refresh"/);
  assert.match(page.body, /content="0;url=\/api\/auth\/start\?return_to=/);
  assert.equal(page.body.includes("<script"), false);
  assert.equal(page.body.includes("idp.example"), false);
  assert.match(page.headers["content-security-policy"], /frame-ancestors 'none'/);
  assert.equal(page.headers["content-security-policy"].includes("script-src"), false);
  assert.equal(existingHomeHandoffLogin(returnTo, null, f.home, handoff), null);
  assert.equal(existingHomeHandoffLogin("//evil.example", native.token, f.home, handoff), null);
  const target = new URL(existingHomeHandoffLogin(returnTo, native.token, f.home, handoff));
  assert.equal(target.origin, "https://private.example");
  assert.equal(target.pathname, "/api/auth/callback");
  const completed = client.complete(target.searchParams.get("handoff"), target.searchParams.get("state"));
  assert.equal(completed.identity.subject, identity.subject);
  assert.equal(completed.returnTo, "/cockpit?project=one");
  const outsider = f.home.signIn({ ...identity, subject: "outsider", email: "outside@example.com" }, 3600);
  assert.throws(() => existingHomeHandoffLogin(returnTo, outsider.token, f.home, handoff),
    (error) => error.code === "instance_not_found");
  assert.throws(() => existingHomeHandoffLogin(`${returnTo}&state=duplicate`, native.token, f.home, handoff),
    (error) => error.code === "invalid_identity_handoff");
  assert.throws(() => client.complete(target.searchParams.get("handoff"), target.searchParams.get("state")));
});

test("real HTTP authority enforces browser origin/CSRF and issues only an HttpOnly Home cookie", async (t) => {
  const f = fixture();
  let origin;
  const server = createServer(async (req, res) => {
    try {
      await handleNativeAuth(req, res, new URL(req.url, origin), {
        service: f.service, home: f.home, officialOrigin: origin, ttlSec: 3600, secure: true,
      });
    } catch { res.writeHead(500); res.end(); }
  });
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  origin = `http://127.0.0.1:${server.address().port}`;
  t.after(() => { server.closeAllConnections(); server.close(); });
  const post = (action, body, headers = {}) => fetch(`${origin}/api/native-auth/${action}`, {
    method: "POST", headers: { "content-type": "application/json", ...headers }, body: JSON.stringify(body),
  });
  assert.equal((await post("start", f.input, { origin })).status, 403);
  assert.equal((await post("start", f.input, { "sec-fetch-site": "cross-site" })).status, 403);
  const request = await (await post("start", f.input)).json();
  const client = new WorkosIdentityClient({
    clientId: "fixture", apiKey: "fixture-secret", redirectUri: `${origin}/api/auth/callback`,
    issuer: identity.issuer, assertionSecret: "s".repeat(64),
    authorizationEndpoint: "https://idp.example/authorize", authenticationEndpoint: "https://idp.example/token",
    logoutEndpoint: "https://idp.example/logout", logoutReturnUri: `${origin}/account`,
  }, async (_url, init) => {
    const body = JSON.parse(init.body);
    assert.equal(body.grant_type, "authorization_code");
    assert.ok(body.code_verifier);
    return Response.json({ user: { id: identity.subject, email: identity.email, email_verified: true } });
  });
  const idp = new URL(client.begin(`/desktop-auth?request=${request.request_id}`));
  const completed = await client.complete("fixture-code", idp.searchParams.get("state"));
  assert.equal(completed.returnTo, `/desktop-auth?request=${request.request_id}`);
  const browser = f.home.signIn({ ...completed.identity, displayName: completed.identity.display_name }, 3600);
  const cookie = `oc_home_session=${browser.token}`;
  const detail = await (await fetch(`${origin}/api/native-auth/request?request=${request.request_id}`, {
    headers: { cookie },
  })).json();
  const body = { request_id: request.request_id, csrf_token: detail.csrf_token };
  assert.equal((await post("approve", body, { cookie, origin: "https://evil.example", "sec-fetch-site": "same-origin" })).status, 403);
  assert.equal((await post("approve", body, { cookie, origin })).status, 403);
  const approval = await (await post("approve", body, { cookie, origin, "sec-fetch-site": "same-origin" })).json();
  const response = await post("exchange", f.exchangeInput(approval));
  assert.equal(response.status, 200);
  assert.match(response.headers.get("set-cookie"), /^oc_home_session=home1\..*; Path=\/; HttpOnly; SameSite=Strict; Max-Age=3600; Secure$/);
  const value = await response.json();
  assert.deepEqual(Object.keys(value), ["account"]);
  const nativeCookie = response.headers.get("set-cookie").split(";")[0];
  assert.equal((await post("exchange", f.exchangeInput(approval))).status, 400);
  assert.equal((await post("logout", {}, { cookie: nativeCookie })).status, 200);
  assert.equal(f.home.authenticate(nativeCookie.split("=")[1]), null);
});
