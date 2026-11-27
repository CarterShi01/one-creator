import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash, generateKeyPairSync, randomBytes } from "node:crypto";
import { request } from "node:http";
import { createServer } from "node:net";
import { fileURLToPath } from "node:url";
import test from "node:test";
import { SHARING_LIMITS } from "../dist/contract/sharing.js";
import { fixture, payload, signedHeaders, validationRoot } from "./sharing-fixtures.mjs";

async function freePort() {
  const server = createServer();
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const { port } = server.address();
  await new Promise((resolve) => server.close(resolve));
  return port;
}

async function startServer(context = null, extraEnv = {}) {
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const publicOrigin = "https://official.example.test";
  const handoffKey = generateKeyPairSync("ed25519").privateKey.export({ type: "pkcs8", format: "pem" });
  const child = spawn(process.execPath, [fileURLToPath(new URL("../dist/src/server.js", import.meta.url))], {
    env: {
      PATH: process.env.PATH, SystemRoot: process.env.SystemRoot, WINDIR: process.env.WINDIR,
      TEMP: validationRoot, TMP: validationRoot,
      OC_IDENTITY_HOST: "127.0.0.1", OC_IDENTITY_PORT: String(port), OC_COOKIE_SECURE: "0",
      ...(context ? {
        OC_HOME_ENABLED: "1", OC_HOME_PUBLIC_ORIGIN: publicOrigin, OC_HOME_STATE_DIR: context.homeDirectory,
        OC_HOME_CLAIM_HASH_SECRET_B64: randomBytes(32).toString("base64"),
        OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64: Buffer.from(handoffKey).toString("base64"),
        OC_SHARING_ENABLED: "1", OC_SHARING_STATE_DIR: context.sharingStateDirectory,
        OC_SHARING_MASTER_KEY_B64: context.masterKey,
      } : {}),
      ...extraEnv,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  let errors = "";
  child.stdout.on("data", (chunk) => { output += chunk; });
  child.stderr.on("data", (chunk) => { errors += chunk; });
  let stopped = false;
  const stop = async () => {
    if (stopped || child.exitCode !== null) return;
    stopped = true;
    await new Promise((resolve) => {
      child.once("exit", resolve);
      child.kill();
    });
  };
  try {
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error(`identity did not start: ${errors}`)), 10_000);
      const ready = () => {
        if (output.includes("official identity")) {
          clearTimeout(timer);
          resolve();
        }
      };
      child.stdout.on("data", ready);
      child.once("exit", (code) => {
        clearTimeout(timer);
        reject(new Error(`identity exited ${code}: ${errors}`));
      });
      ready();
    });
    const health = await fetch(`${base}/api/health`);
    assert.equal(health.status, 200);
  } catch (error) {
    await stop();
    throw error;
  }
  return { base, publicOrigin, stop, output: () => output, errors: () => errors };
}

async function signed(context, server, path, input, overrides = {}) {
  const method = input === undefined ? "GET" : "POST";
  const body = input === undefined ? Buffer.alloc(0) : Buffer.isBuffer(input) ? input : Buffer.from(JSON.stringify(input));
  const headers = signedHeaders(context, { method, path, body });
  const response = await fetch(`${server.base}${path}`, {
    method, headers: { ...(method === "POST" ? { "content-type": "application/json" } : {}), ...headers, ...overrides },
    ...(method === "POST" ? { body } : {}),
  });
  return { response, data: await response.json(), headers, body };
}

async function discardResponse(context, server, path, input) {
  const body = Buffer.from(JSON.stringify(input));
  const headers = signedHeaders(context, { method: "POST", path, body });
  await new Promise((resolve, reject) => {
    let responseArrived = false;
    const req = request(`${server.base}${path}`, {
      method: "POST", headers: { "content-type": "application/json", ...headers },
    }, (response) => {
      responseArrived = true;
      response.on("error", () => {});
      response.destroy();
      resolve();
    });
    req.once("error", (error) => { if (!responseArrived) reject(error); });
    req.end(body);
  });
}

async function chunked(server, path, bytes, headers) {
  return new Promise((resolve, reject) => {
    const req = request(`${server.base}${path}`, {
      method: "POST", headers: { "content-type": "application/json", ...headers },
    }, (response) => {
      const chunks = [];
      response.on("data", (chunk) => chunks.push(chunk));
      response.once("end", () => resolve({
        status: response.statusCode, data: JSON.parse(Buffer.concat(chunks).toString("utf8")),
      }));
      response.once("error", reject);
    });
    req.once("error", reject);
    for (let offset = 0; offset < bytes.length; offset += 1024 * 1024) {
      req.write(bytes.subarray(offset, offset + 1024 * 1024));
    }
    req.end();
  });
}

test("an address-less owned OC refuses browser share import instead of redirecting to the official OC", async () => {
  const context = fixture();
  let server;
  try {
    context.homeRepository.update((state) => {
      state.instances = state.instances.map((instance) => instance.id === context.recipientPrincipal.instanceId
        ? { ...instance, placement: "local", cockpitPath: "/cockpit" } : instance);
    });
    server = await startServer(context);
    const sent = await signed(context, server, "/api/sharing/send", payload(context));
    assert.equal(sent.response.status, 201);
    const opened = await fetch(`${server.base}/api/home/cockpits/${context.recipientPrincipal.instanceId}/open?share_id=${sent.data.item.id}`, {
      headers: { cookie: `oc_home_session=${context.recipient.token}` }, redirect: "manual",
    });
    assert.equal(opened.status, 409);
    assert.equal(opened.headers.get("location"), null);
    assert.equal((await opened.json()).error, "share_target_address_unavailable");
  } finally {
    await server?.stop();
    context.close();
  }
});

test("unconfigured sharing returns explicit disabled/503 without enabling another account system", async () => {
  const server = await startServer();
  try {
    const status = await fetch(`${server.base}/api/sharing/status`);
    assert.equal(status.status, 503);
    assert.deepEqual(await status.json(), {
      enabled: false, account: null, instance_id: null, limits: SHARING_LIMITS, error: "sharing_disabled",
    });

    const send = await fetch(`${server.base}/api/sharing/send`, {
      method: "POST", headers: { "content-type": "application/json" }, body: "{}",
    });
    assert.equal(send.status, 503);
  } finally { await server.stop(); }
});

test("actual HTTP quota rejection is explicit, leaves no package and accepted intent replay remains available", async () => {
  const context = fixture();
  const server = await startServer(context, { OC_SHARING_SENDER_MAX_ITEMS: "1" });
  try {
    const first = await signed(context, server, "/api/sharing/send", payload(context));
    assert.equal(first.response.status, 201);
    const rejected = await signed(context, server, "/api/sharing/send", payload(context, { intent_id: "over-quota" }));
    assert.equal(rejected.response.status, 413);
    assert.equal(rejected.data.error, "sharing_sender_items_exceeded");
    const replay = await signed(context, server, "/api/sharing/send", payload(context));
    assert.equal(replay.response.status, 200);
    assert.equal(replay.data.replayed, true);
    assert.equal(replay.data.item.id, first.data.item.id);
    const status = await signed(context, server, "/api/sharing/send-status?intent_id=over-quota");
    assert.deepEqual(status.data, { state: "not_found" });
    assert.equal(context.repository.inspect((state) => state.shares.length), 1);
  } finally { await server.stop(); context.close(); }
});

test("actual identity HTTP signed roundtrip, owner binding, cookie reads, replay, lost response, revoke and restart", async () => {
  const context = fixture();
  let server = await startServer(context);
  try {
    const status = await signed(context, server, "/api/sharing/status");
    assert.equal(status.response.status, 200);
    assert.equal(status.data.enabled, true);
    assert.deepEqual(status.data.account, context.sender.account);
    assert.equal(status.data.instance_id, context.senderPrincipal.instanceId);
    const cookie = (account) => ({ cookie: `oc_home_session=${account.token}` });
    const cookieStatus = await fetch(`${server.base}/api/sharing/status`, { headers: cookie(context.recipient) });
    assert.equal(cookieStatus.status, 200);
    assert.equal((await cookieStatus.json()).instance_id, null);
    assert.equal((await fetch(`${server.base}/api/sharing/status`)).status, 401);
    const agent = await fetch(`${server.base}/api/sharing/send`, {
      method: "POST", headers: { authorization: "Bearer agent-token", "content-type": "application/json" }, body: "{}",
    });
    assert.equal(agent.status, 401);
    assert.equal((await agent.json()).error, "sharing_credential_not_supported");
    const partial = await fetch(`${server.base}/api/sharing/status`, {
      headers: { ...cookie(context.sender), "x-oc-instance-id": context.senderPrincipal.instanceId },
    });
    assert.equal(partial.status, 401, "bad signature headers must not fall back to a live cookie");

    const input = payload(context, { intent_id: "http-double" });
    const pair = await Promise.all([signed(context, server, "/api/sharing/send", input),
      signed(context, server, "/api/sharing/send", input)]);
    assert.deepEqual(pair.map((entry) => entry.response.status).sort(), [200, 201]);
    assert.equal(new Set(pair.map((entry) => entry.data.item.id)).size, 1);
    assert.equal(pair.filter((entry) => entry.data.replayed).length, 1);
    const item = pair[0].data.item;
    assert.equal(item.share_url, `${server.publicOrigin}/share/${item.id}`);
    const launch = await fetch(`${server.base}/api/home/cockpits/${context.recipientPrincipal.instanceId}/open?share_id=${item.id}`, {
      headers: cookie(context.recipient), redirect: "manual",
    });
    assert.equal(launch.status, 303);
    const destination = new URL(launch.headers.get("location"));
    assert.equal(destination.origin, "https://private.example.test");
    const imported = new URL(destination.searchParams.get("return_to"), destination.origin);
    assert.equal(imported.pathname, "/cockpit");
    assert.equal(imported.searchParams.get("v"), "user");
    assert.equal(imported.searchParams.get("share"), item.id);
    assert.equal(imported.searchParams.get("share_intent"), "import");
    assert.equal(imported.searchParams.get("share_instance"), context.recipientPrincipal.instanceId);
    const wrongTarget = await fetch(`${server.base}/api/home/cockpits/${context.senderPrincipal.instanceId}/open?share_id=${item.id}`, {
      headers: cookie(context.recipient), redirect: "manual",
    });
    assert.equal(wrongTarget.status, 404);
    const replay = await fetch(`${server.base}/api/sharing/send`, {
      method: "POST", headers: { "content-type": "application/json", ...pair[0].headers }, body: pair[0].body,
    });
    assert.equal(replay.status, 409);
    assert.equal((await replay.json()).error, "sharing_nonce_replayed");
    const inbox = await fetch(`${server.base}/api/sharing/mailbox?folder=inbox`, { headers: cookie(context.recipient) });
    assert.equal(inbox.status, 200);
    const mailbox = await inbox.json();
    assert.equal(mailbox.schema, "oc.share-mailbox/1");
    assert.deepEqual(mailbox.items, [item]);
    assert.equal(mailbox.next_cursor, null);
    const sent = await fetch(`${server.base}/api/sharing/mailbox?folder=sent`, { headers: cookie(context.sender) });
    assert.equal((await sent.json()).items[0].id, item.id);
    const detailPath = `/api/sharing/item?share_id=${item.id}`;
    const recipientSignature = signedHeaders(context, {
      path: detailPath, instanceId: context.recipientPrincipal.instanceId, privateKey: context.recipientKeys.privateKey,
    });
    const detail = await fetch(`${server.base}${detailPath}`, { headers: recipientSignature });
    assert.deepEqual(await detail.json(), { item });
    assert.equal(detail.headers.get("cache-control"), "no-store");
    const packagePath = `/api/sharing/package?share_id=${item.id}`;
    const downloaded = await fetch(`${server.base}${packagePath}`, { headers: cookie(context.recipient) });
    assert.deepEqual(await downloaded.json(), {
      package_base64: input.package_base64, digest: input.package_digest, size: item.package_size,
    });
    for (const path of [detailPath, packagePath]) {
      assert.equal((await fetch(`${server.base}${path}`, { headers: cookie(context.stranger) })).status, 404);
    }
    const recipientLookup = await fetch(`${server.base}/api/sharing/send-status?intent_id=http-double`, {
      headers: cookie(context.recipient),
    });
    assert.deepEqual(await recipientLookup.json(), { state: "not_found" });
    const reordered = signedHeaders(context, { path: "/api/sharing/mailbox?folder=sent&limit=1" });
    const reorderedResponse = await fetch(`${server.base}/api/sharing/mailbox?limit=1&folder=sent`, { headers: reordered });
    assert.equal(reorderedResponse.status, 401, "the literal query order is signed");
    const changedInput = { ...input, intent_id: "tampered", body: "altered after signing" };
    const signedOriginal = Buffer.from(JSON.stringify(input));
    const tampered = await fetch(`${server.base}/api/sharing/send`, {
      method: "POST", body: JSON.stringify(changedInput),
      headers: { "content-type": "application/json", ...signedHeaders(context, {
        method: "POST", path: "/api/sharing/send", body: signedOriginal,
      }) },
    });
    assert.equal(tampered.status, 401);
    const spoofed = await signed(context, server, "/api/sharing/send", { ...input, sender: context.stranger.account.id });
    assert.equal(spoofed.response.status, 400);
    const unknown = await signed(context, server, "/api/sharing/send", { ...input, intent_id: "unknown", recipients: ["acct_unknown"] });
    assert.equal(unknown.data.error, "unknown_recipient");

    const lost = payload(context, { intent_id: "http-lost-response" });
    await discardResponse(context, server, "/api/sharing/send", lost);
    const lookup = await signed(context, server, "/api/sharing/send-status?intent_id=http-lost-response");
    assert.equal(lookup.data.state, "accepted");
    const confirmedAgain = await signed(context, server, "/api/sharing/send", {
      ...lost,
      human_confirmation: { ...lost.human_confirmation, confirmed_at: new Date(context.clock() + 1000).toISOString() },
    });
    assert.equal(confirmedAgain.response.status, 200);
    assert.equal(confirmedAgain.data.replayed, true);
    assert.equal(confirmedAgain.data.item.id, lookup.data.item.id);
    const conflict = await signed(context, server, "/api/sharing/send", { ...lost, subject: "different content" });
    assert.equal(conflict.response.status, 409);

    const cookieMutation = {
      method: "POST", headers: { ...cookie(context.sender), "content-type": "application/json" },
      body: JSON.stringify({ share_id: item.id }),
    };
    assert.equal((await fetch(`${server.base}/api/sharing/revoke`, cookieMutation)).status, 403);
    assert.equal((await fetch(`${server.base}/api/sharing/revoke`, {
      ...cookieMutation, headers: { ...cookieMutation.headers, "sec-fetch-site": "same-origin", origin: "https://evil.example.test" },
    })).status, 403);
    const browserHeaders = {
      ...cookie(context.sender), "content-type": "application/json", "sec-fetch-site": "same-origin", origin: server.publicOrigin,
    };
    const cookieSend = await fetch(`${server.base}/api/sharing/send`, {
      method: "POST", headers: browserHeaders, body: JSON.stringify(payload(context, { intent_id: "cookie-send" })),
    });
    assert.equal(cookieSend.status, 403);
    assert.equal((await cookieSend.json()).error, "instance_signature_required");
    const recipientRevoke = await fetch(`${server.base}/api/sharing/revoke`, {
      ...cookieMutation, headers: { ...browserHeaders, ...cookie(context.recipient) },
    });
    assert.equal(recipientRevoke.status, 403);
    const revoke = await fetch(`${server.base}/api/sharing/revoke`, { ...cookieMutation, headers: browserHeaders });
    assert.equal(revoke.status, 200);
    const revokedLaunch = await fetch(`${server.base}/api/home/cockpits/${context.recipientPrincipal.instanceId}/open?share_id=${item.id}`, {
      headers: cookie(context.recipient), redirect: "manual",
    });
    assert.equal(revokedLaunch.status, 410);
    const revoked = (await revoke.json()).item;
    assert.notEqual(revoked.revoked_at, null);
    const unavailable = await signed(context, server, packagePath);
    assert.equal(unavailable.response.status, 410);
    assert.equal(unavailable.data.error, "share_revoked");

    await server.stop();
    server = await startServer(context);
    const replayAfterRestart = await fetch(`${server.base}/api/sharing/status`, { headers: status.headers });
    assert.equal(replayAfterRestart.status, 409);
    assert.equal((await replayAfterRestart.json()).error, "sharing_nonce_replayed");
    const persisted = await signed(context, server, "/api/sharing/send-status?intent_id=http-lost-response");
    assert.equal(persisted.data.item.id, lookup.data.item.id);
    const persistedPackage = await signed(context, server, `/api/sharing/package?share_id=${lookup.data.item.id}`);
    assert.equal(persistedPackage.data.package_base64, lost.package_base64);
    const stillRevoked = await signed(context, server, packagePath);
    assert.equal(stillRevoked.data.error, "share_revoked");
    const afterRestart = await signed(context, server, "/api/sharing/mailbox?folder=sent");
    assert.equal(afterRestart.data.items.length, 2);
    assert.equal(afterRestart.data.items.find((entry) => entry.id === item.id).revoked_at, revoked.revoked_at);
    assert.equal(server.output().includes(lost.body), false);
    assert.equal(server.errors(), "");
  } finally {
    await server.stop();
    context.close();
  }
});

test("actual HTTP enforces JSON/package limits, strict base64/UTF-8, methods and query fields", async () => {
  const context = fixture();
  const server = await startServer(context);
  try {
    const input = payload(context);
    const invalidBase64 = await signed(context, server, "/api/sharing/send", { ...input, package_base64: "!!!!" });
    assert.equal(invalidBase64.response.status, 400);
    assert.equal(invalidBase64.data.error, "invalid_package_base64");
    const tooMuchBody = await signed(context, server, "/api/sharing/send", { ...input, body: "a".repeat(65537) });
    assert.equal(tooMuchBody.response.status, 413);
    const invalidUtf8 = await signed(context, server, "/api/sharing/send", Buffer.from([0xff, 0x7b, 0x7d]));
    assert.equal(invalidUtf8.response.status, 400);
    assert.equal(invalidUtf8.data.error, "invalid_json");
    const invalidJson = await signed(context, server, "/api/sharing/send", Buffer.from("{"));
    assert.equal(invalidJson.data.error, "invalid_json");
    const notJson = await signed(context, server, "/api/sharing/send", input, { "content-type": "text/plain" });
    assert.equal(notJson.response.status, 415);
    const duplicate = await signed(context, server, "/api/sharing/mailbox?folder=inbox&folder=sent");
    assert.equal(duplicate.response.status, 400);
    const unknown = await signed(context, server, "/api/sharing/status?extra=1");
    assert.equal(unknown.response.status, 400);
    const wrongMethod = await fetch(`${server.base}/api/sharing/send`);
    assert.equal(wrongMethod.status, 405);
    assert.equal(wrongMethod.headers.get("allow"), "POST");

    const packageBytes = Buffer.alloc(SHARING_LIMITS.package_max_bytes, 0x42);
    const digest = createHash("sha256").update(packageBytes).digest("hex");
    const largest = payload(context, {
      intent_id: "largest-http", package_base64: packageBytes.toString("base64"), package_digest: digest,
      human_confirmation: { ...input.human_confirmation, package_digest: digest },
    });
    assert.ok(Buffer.byteLength(JSON.stringify(largest)) < SHARING_LIMITS.json_max_bytes);
    const accepted = await signed(context, server, "/api/sharing/send", largest);
    assert.equal(accepted.response.status, 201);
    assert.equal(accepted.data.item.package_size, packageBytes.length);
    const oversized = await signed(context, server, "/api/sharing/send", {
      ...largest, intent_id: "oversized-http", package_base64: Buffer.alloc(packageBytes.length + 1).toString("base64"),
    });
    assert.equal(oversized.response.status, 413);
    assert.equal(oversized.data.error, "sharing_package_too_large");
    const oversizedJson = Buffer.alloc(SHARING_LIMITS.json_max_bytes + 1, 0x20);
    const declaredTooLarge = await signed(context, server, "/api/sharing/send", oversizedJson);
    assert.equal(declaredTooLarge.response.status, 413);
    assert.equal(declaredTooLarge.data.error, "sharing_json_too_large");
    const streamingTooLarge = await chunked(server, "/api/sharing/send", oversizedJson,
      signedHeaders(context, { method: "POST", path: "/api/sharing/send", body: oversizedJson }));
    assert.equal(streamingTooLarge.status, 413);
    assert.equal(streamingTooLarge.data.error, "sharing_json_too_large");
    const mailbox = await signed(context, server, "/api/sharing/mailbox?folder=sent");
    assert.equal(mailbox.data.items.length, 1);
  } finally {
    await server.stop();
    context.close();
  }
});
