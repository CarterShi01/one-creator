import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { chmodSync, mkdtempSync, rmSync } from "node:fs";
import { createServer as createHttpServer } from "node:http";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

import { AUTH_STAGES, flowIdOf, IdentityStageError, stageEvent } from "../dist/src/auth-log.js";
import { WorkosIdentityClient } from "../dist/src/identity-client.js";
import { UpstreamMonitor } from "../dist/src/upstream-monitor.js";

const config = {
  clientId: "client_test",
  apiKey: "sk_test_secret",
  redirectUri: "https://oc.example/api/auth/callback",
  issuer: "https://api.workos.com/",
  authorizationEndpoint: "https://api.workos.com/user_management/authorize",
  authenticationEndpoint: "https://api.workos.com/user_management/authenticate",
  logoutEndpoint: "https://api.workos.com/user_management/sessions/logout",
  logoutReturnUri: "https://oc.example/",
  exchangeTimeoutMs: 1_000,
};

const user = { id: "user_stage", email: "stage@example.com", email_verified: true };
const json = (value, status = 200) => new Response(JSON.stringify(value), { status, headers: { "content-type": "application/json" } });
const stateOf = (client) => new URL(client.begin("/account")).searchParams.get("state");

async function stageOf(promise) {
  try { await promise; } catch (error) {
    assert.ok(error instanceof IdentityStageError, String(error));
    return { stage: error.stage, code: error.message, upstream: error.upstreamStatusClass };
  }
  assert.fail("expected the sign-in to fail");
}

test("each sign-in failure names the stage it stopped in", async () => {
  const unknown = new WorkosIdentityClient(config, async () => json({ user }));
  assert.deepEqual(await stageOf(unknown.complete("code", "never-issued")),
    { stage: "state_validation", code: "invalid_identity_flow", upstream: null });

  const refused = new WorkosIdentityClient(config, async () => json({ error: "invalid_grant", error_description: "secret detail" }, 400));
  assert.deepEqual(await stageOf(refused.complete("code", stateOf(refused))),
    { stage: "code_exchange_response", code: "identity_exchange_failed", upstream: "4xx" });

  const broken = new WorkosIdentityClient(config, async () => json({ error: "down" }, 503));
  assert.equal((await stageOf(broken.complete("code", stateOf(broken)))).upstream, "5xx");

  const shapeless = new WorkosIdentityClient(config, async () => json({ user: "nobody" }));
  assert.deepEqual(await stageOf(shapeless.complete("code", stateOf(shapeless))),
    { stage: "identity_validation", code: "identity_response_invalid", upstream: "2xx" });

  const unverified = new WorkosIdentityClient(config, async () => json({ user: { ...user, email_verified: false } }));
  assert.deepEqual(await stageOf(unverified.complete("code", stateOf(unverified))),
    { stage: "identity_validation", code: "identity_email_unverified", upstream: "2xx" });
});

test("an unreachable provider is retried once and then reported as a network stage", async () => {
  let attempts = 0;
  const recovering = new WorkosIdentityClient(config, async () => {
    attempts += 1;
    if (attempts === 1) throw new TypeError("fetch failed");
    return json({ user });
  });
  const completed = await recovering.complete("code", stateOf(recovering));
  assert.equal(completed.identity.subject, "user_stage");
  assert.equal(attempts, 2);

  let failures = 0;
  const down = new WorkosIdentityClient(config, async () => { failures += 1; throw new TypeError("fetch failed"); });
  assert.deepEqual(await stageOf(down.complete("code", stateOf(down))),
    { stage: "code_exchange_network", code: "identity_exchange_unreachable", upstream: "network" });
  assert.equal(failures, 2);

  const slow = new WorkosIdentityClient({ ...config, exchangeTimeoutMs: 20 }, (_url, init) => new Promise((_resolve, reject) => {
    // The abort timer does not hold the event loop open on its own.
    const hold = setTimeout(() => {}, 5_000);
    init.signal.addEventListener("abort", () => { clearTimeout(hold); reject(init.signal.reason); });
  }));
  assert.equal((await stageOf(slow.complete("code", stateOf(slow)))).upstream, "timeout");
});

test("a stage event carries only bounded, non-secret fields", () => {
  const event = stageEvent({
    event: "official_sign_in", stage: "code_exchange_response", result: "failed",
    publicErrorCode: "Provider said: code abc123 for owner@example.com", upstreamStatusClass: "4xx",
    flowId: "not a flow id", requestId: "short", durationMs: 12.6, now: 0,
  });
  assert.deepEqual(event, {
    event: "official_sign_in", flow_id: null, request_id: null, stage: "code_exchange_response",
    result: "failed", public_error_code: "unclassified", upstream_status_class: "4xx",
    duration_ms: 13, timestamp: "1970-01-01T00:00:00.000Z",
  });
  const state = randomBytes(32).toString("base64url");
  assert.match(flowIdOf(state), /^[a-f0-9]{16}$/);
  assert.equal(flowIdOf(state), flowIdOf(state));
  assert.equal(flowIdOf(state).includes(state.slice(0, 8)), false);
  assert.equal(flowIdOf(""), null);
  assert.equal(AUTH_STAGES.length, 8);
});

test("the upstream monitor reports reachability without touching liveness", async () => {
  const events = [];
  let now = 1_000;
  let mode = "up";
  const monitor = new UpstreamMonitor("https://api.workos.com/user_management/authenticate", (event) => events.push(event),
    async (url, init) => {
      assert.equal(url, "https://api.workos.com");
      assert.equal(init.method, "HEAD");
      assert.equal("authorization" in (init.headers ?? {}), false);
      now += 40;
      if (mode === "down") throw new TypeError("fetch failed");
      return new Response(null, { status: 404 });
    }, () => now);
  assert.equal(monitor.health.state, "unknown");
  assert.deepEqual(await monitor.check(), { state: "reachable", checked_at: new Date(1_040).toISOString(), latency_ms: 40, consecutive_failures: 0 });
  await monitor.check();
  assert.equal(events.length, 1, "a steady reachable upstream is not logged again");
  mode = "down";
  await monitor.check();
  const health = await monitor.check();
  assert.equal(health.state, "unreachable");
  assert.equal(health.consecutive_failures, 2);
  assert.equal(health.latency_ms, null);
  assert.deepEqual(events.slice(1).map((event) => [event.result, event.public_error_code, event.upstream_status_class]),
    [["failed", "identity_upstream_unreachable", "network"], ["failed", "identity_upstream_unreachable", "network"]]);
});

async function freePort() {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => { const { port } = server.address(); server.close(() => resolve(port)); });
  });
}

test("the callback logs the stage of a real round trip and never a secret", async () => {
  const stateDir = mkdtempSync(join(tmpdir(), "contextoctopus-auth-stage-"));
  chmodSync(stateDir, 0o700);
  let exchangeStatus = 200;
  const provider = createHttpServer((request, response) => {
    if (request.method === "HEAD") { response.writeHead(404).end(); return; }
    request.resume();
    request.on("end", () => {
      response.writeHead(exchangeStatus, { "content-type": "application/json" });
      response.end(JSON.stringify(exchangeStatus === 200
        ? { user: { id: "user_round_trip", email: "Round.Trip@Example.com", email_verified: true } }
        : { error: "server_error", error_description: "provider-private-detail" }));
    });
  });
  await new Promise((resolve) => provider.listen(0, "127.0.0.1", resolve));
  const providerOrigin = `http://127.0.0.1:${provider.address().port}`;
  const port = await freePort();
  const handoffKey = generateKeyPairSync("ed25519").privateKey.export({ type: "pkcs8", format: "pem" });
  const child = spawn(process.execPath, [fileURLToPath(new URL("../dist/src/server.js", import.meta.url))], {
    env: {
      PATH: process.env.PATH, OC_IDENTITY_HOST: "127.0.0.1", OC_IDENTITY_PORT: String(port), OC_COOKIE_SECURE: "0",
      OC_IDENTITY_PROVIDER: "workos", WORKOS_CLIENT_ID: "client_round_trip", WORKOS_API_KEY: "sk_test_round_trip_secret",
      WORKOS_REDIRECT_URI: `http://127.0.0.1:${port}/api/auth/callback`, WORKOS_LOGOUT_RETURN_URI: `http://127.0.0.1:${port}/`,
      WORKOS_AUTHORIZATION_ENDPOINT: `${providerOrigin}/authorize`, WORKOS_AUTHENTICATION_ENDPOINT: `${providerOrigin}/authenticate`,
      OC_HOME_ENABLED: "1", OC_HOME_PUBLIC_ORIGIN: "https://oc.example.com", OC_HOME_STATE_DIR: stateDir,
      OC_HOME_CLAIM_HASH_SECRET_B64: randomBytes(32).toString("base64"),
      OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64: Buffer.from(handoffKey).toString("base64"),
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stdout = "";
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  await new Promise((resolve, reject) => {
    child.stdout.on("data", (chunk) => { stdout += chunk; if (stdout.includes("official identity")) resolve(); });
    child.once("exit", (code) => reject(new Error(`server exited ${code}: ${stderr}`)));
  });
  const base = `http://127.0.0.1:${port}`;
  const events = () => stdout.split("\n").filter((line) => line.startsWith("{")).map((line) => JSON.parse(line));
  const signIn = async (code) => {
    const begin = await fetch(`${base}/api/auth/start?return_to=%2Faccount`, { redirect: "manual" });
    const state = new URL(begin.headers.get("location")).searchParams.get("state");
    const callback = await fetch(`${base}/api/auth/callback?code=${code}&state=${state}`, { redirect: "manual" });
    await new Promise((resolve) => setTimeout(resolve, 50));
    return { state, callback };
  };
  try {
    const ok = await signIn("authorization-code-ok");
    assert.equal(ok.callback.status, 303);
    assert.equal(ok.callback.headers.get("location"), "/account");
    assert.match(ok.callback.headers.get("set-cookie"), /oc_home_session=/);
    const flow = events().filter((event) => event.event === "official_sign_in" && event.flow_id === flowIdOf(ok.state));
    assert.deepEqual(flow.map((event) => [event.stage, event.result]), [["begin", "ok"], ["redirect_complete", "ok"]]);
    assert.notEqual(flow[0].request_id, flow[1].request_id);

    exchangeStatus = 500;
    const failed = await signIn("authorization-code-refused");
    assert.equal(failed.callback.headers.get("location"), "/account?auth_error=sign_in_failed");
    const failure = events().find((event) => event.flow_id === flowIdOf(failed.state) && event.result === "failed");
    assert.equal(failure.stage, "code_exchange_response");
    assert.equal(failure.upstream_status_class, "5xx");
    assert.equal(failure.public_error_code, "sign_in_failed");

    const replay = await fetch(`${base}/api/auth/callback?code=x&state=${failed.state}`, { redirect: "manual" });
    assert.equal(replay.headers.get("location"), "/account?auth_error=sign_in_expired");
    const denied = await fetch(`${base}/api/auth/callback?error=access_denied&state=${ok.state}`, { redirect: "manual" });
    assert.equal(denied.headers.get("location"), "/account?auth_error=cancelled");
    await new Promise((resolve) => setTimeout(resolve, 50));
    const stages = events().filter((event) => event.result === "failed").map((event) => event.stage);
    assert.deepEqual(stages.slice(-2), ["state_validation", "provider_authorization"]);

    for (const secret of ["authorization-code-ok", "authorization-code-refused", ok.state, failed.state,
      "sk_test_round_trip_secret", "example.com", "provider-private-detail", "oc_home_session"]) {
      assert.equal(stdout.includes(secret), false, `log must not contain ${secret}`);
    }

    const health = await (await fetch(`${base}/api/health`)).json();
    assert.equal(health.ok, true);
    assert.equal(health.identity_upstream.state, "reachable");
    const anonymous = await (await fetch(`${base}/api/home`)).json();
    assert.equal(anonymous.identity_upstream, "reachable");
  } finally {
    child.kill();
    provider.close();
    rmSync(stateDir, { recursive: true, force: true });
  }
});
