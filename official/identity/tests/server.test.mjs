import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import { chmodSync, mkdtempSync, rmSync } from "node:fs";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import test from "node:test";

import { FileHomeRepository } from "../dist/src/home/file-store.js";
import { HomeService } from "../dist/src/home/service.js";
import { seedInstance } from "./fixtures.mjs";

async function freePort() {
  return new Promise((resolve, reject) => {
    const server = createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function startServer(env) {
  const port = await freePort();
  const child = spawn(process.execPath, [fileURLToPath(new URL("../dist/src/server.js", import.meta.url))], {
    env: { PATH: process.env.PATH, OC_IDENTITY_HOST: "127.0.0.1", OC_IDENTITY_PORT: String(port), ...env },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  await new Promise((resolve, reject) => {
    child.stdout.on("data", (chunk) => { if (String(chunk).includes("official identity")) resolve(); });
    child.once("exit", (code) => reject(new Error(`server exited ${code}: ${stderr}`)));
  });
  return { base: `http://127.0.0.1:${port}`, stop: () => child.kill() };
}

test("official server opens an owned Cockpit only through the Instance's own login", async () => {
  const stateDir = mkdtempSync(join(tmpdir(), "contextoctopus-official-server-"));
  chmodSync(stateDir, 0o700);
  const repository = new FileHomeRepository(stateDir);
  const home = new HomeService(repository);
  const signedIn = home.signIn({
    issuer: "https://api.workos.com/", subject: "user_server", email: "server@example.com", displayName: "Server",
  }, 3600);
  seedInstance(repository, signedIn.account.id, {
    id: "private-server-01", name: "Server brain", placement: "existing_server",
    cockpitPath: "https://brain.example.com/cockpit", version: "0.1.0",
  });
  const handoffKey = generateKeyPairSync("ed25519").privateKey.export({ type: "pkcs8", format: "pem" });
  const server = await startServer({
    OC_HOME_ENABLED: "1",
    OC_HOME_PUBLIC_ORIGIN: "https://oc.example.com",
    OC_HOME_STATE_DIR: stateDir,
    OC_HOME_CLAIM_HASH_SECRET_B64: randomBytes(32).toString("base64"),
    OC_HOME_HANDOFF_SIGNING_PRIVATE_KEY_B64: Buffer.from(handoffKey).toString("base64"),
  });
  try {
    const health = await (await fetch(`${server.base}/api/health`)).json();
    assert.deepEqual(health, { ok: true, identity: "disabled", home: "ready" });

    const anonymous = await fetch(`${server.base}/api/home`);
    assert.equal(anonymous.status, 401);

    const cookie = `oc_home_session=${signedIn.token}`;
    const view = await fetch(`${server.base}/api/home`, { headers: { cookie } });
    assert.equal(view.status, 200);
    assert.equal((await view.json()).instances[0].id, "private-server-01");

    const open = await fetch(`${server.base}/api/home/cockpits/private-server-01/open`, {
      headers: { cookie }, redirect: "manual",
    });
    assert.equal(open.status, 303);
    assert.equal(open.headers.get("location"), "https://brain.example.com/v1/auth/start?return_to=%2Fcockpit");
    assert.equal(open.headers.get("set-cookie"), null);

    const unowned = await fetch(`${server.base}/api/home/cockpits/someone-else/open`, {
      headers: { cookie }, redirect: "manual",
    });
    assert.equal(unowned.status, 404);

    // Arriving from an OC this Account does not own is a browser navigation:
    // the answer is a page a person can act on, not a JSON error.
    const handoffQuery = `instance_id=someone-elses-oc&state=${"s".repeat(43)}&nonce=${"n".repeat(43)}`;
    for (const route of [`/api/home/identity-handoff?${handoffQuery}`,
      `/api/auth/start?return_to=${encodeURIComponent(`/api/home/identity-handoff?${handoffQuery}`)}`]) {
      const refused = await fetch(`${server.base}${route}`, { headers: { cookie }, redirect: "manual" });
      assert.equal(refused.status, 403, route);
      assert.match(refused.headers.get("content-type"), /^text\/html/);
      const page = await refused.text();
      assert.match(page, /server@example\.com/);
      assert.match(page, /换一个账号/);
      assert.equal(page.includes("someone-elses-oc"), false);
    }

    for (const removed of ["/api/me", "/api/native-auth/start", "/api/setup"]) {
      assert.equal((await fetch(`${server.base}${removed}`)).status, 404, removed);
    }
  } finally {
    server.stop();
    rmSync(stateDir, { recursive: true, force: true });
  }
});
