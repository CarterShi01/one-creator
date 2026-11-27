import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createHash, randomBytes } from "node:crypto";
import { createServer } from "node:net";
import { fileURLToPath } from "node:url";
import test from "node:test";

import { PREVIEW_ACCESS_COOKIE, PreviewAccessGate } from "../dist/src/preview-access.js";

const code = "OC-PREVIEW-7KQ9-MX4R-P2VD-H8CN";
const codeSha256 = createHash("sha256").update(code).digest("hex");
const sessionSecretBase64 = randomBytes(32).toString("base64");

function gate() {
  return new PreviewAccessGate({
    codeSha256,
    sessionSecretBase64,
    ttlSec: 7 * 24 * 3600,
    cookieSecure: true,
  });
}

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

async function startPreviewServer() {
  const port = await freePort();
  const child = spawn(process.execPath, [fileURLToPath(new URL("../dist/src/server.js", import.meta.url))], {
    env: {
      PATH: process.env.PATH,
      OC_IDENTITY_HOST: "127.0.0.1",
      OC_IDENTITY_PORT: String(port),
      OC_COOKIE_SECURE: "0",
      OC_PREVIEW_ACCESS_CODE_SHA256: codeSha256,
      OC_PREVIEW_SESSION_SECRET_B64: sessionSecretBase64,
    },
    stdio: ["ignore", "pipe", "pipe"],
  });
  let stderr = "";
  child.stderr.on("data", (chunk) => { stderr += chunk; });
  await new Promise((resolve, reject) => {
    child.stdout.on("data", (chunk) => { if (String(chunk).includes("official identity")) resolve(); });
    child.once("exit", (exitCode) => reject(new Error(`server exited ${exitCode}: ${stderr}`)));
  });
  return { base: `http://127.0.0.1:${port}`, stop: () => child.kill() };
}

test("preview code produces only a signed, expiring HttpOnly session", () => {
  const access = gate();
  const now = Date.UTC(2026, 10, 10);
  assert.deepEqual(access.authorize("not-the-code", "203.0.113.10", now), { allowed: false });
  assert.deepEqual(access.authorize(`  ${code}  `, "203.0.113.10", now), { allowed: true });

  const cookie = access.sessionCookie(now);
  assert.match(cookie, new RegExp(`^${PREVIEW_ACCESS_COOKIE}=v1\\.`));
  assert.match(cookie, /; Path=\/; Max-Age=604800; HttpOnly; SameSite=Lax; Secure$/);
  const value = cookie.split(";", 1)[0].split("=", 2)[1];
  assert.equal(access.accepts(value, now), true);
  // Change a signature byte, not potentially unused base64url tail bits.
  const signatureStart = value.lastIndexOf(".") + 1;
  const changed = value[signatureStart] === "A" ? "B" : "A";
  assert.equal(access.accepts(`${value.slice(0, signatureStart)}${changed}${value.slice(signatureStart + 1)}`, now), false);
  assert.equal(access.accepts(value, now + 7 * 24 * 3600 * 1_000 + 1_000), false);
});

test("preview code attempts are bounded per client", () => {
  const access = gate();
  const now = Date.UTC(2026, 10, 10);
  for (let attempt = 1; attempt < 8; attempt += 1) {
    assert.deepEqual(access.authorize("wrong", "203.0.113.11", now), { allowed: false });
  }
  assert.deepEqual(access.authorize("wrong", "203.0.113.11", now), {
    allowed: false,
    retryAfterSec: 900,
  });
  assert.deepEqual(access.authorize(code, "203.0.113.11", now), {
    allowed: false,
    retryAfterSec: 900,
  });
  assert.deepEqual(access.authorize(code, "203.0.113.11", now + 901_000), { allowed: true });
});

test("official server exchanges the code without exposing it to Nginx", async () => {
  const server = await startPreviewServer();
  try {
    assert.equal((await fetch(`${server.base}/api/preview/session`)).status, 401);

    const wrong = await fetch(`${server.base}/api/preview/access`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-real-ip": "203.0.113.20" },
      body: JSON.stringify({ code: "wrong" }),
    });
    assert.equal(wrong.status, 401);
    assert.deepEqual(await wrong.json(), { error: "invalid_preview_access_code" });

    const accepted = await fetch(`${server.base}/api/preview/access`, {
      method: "POST",
      headers: { "content-type": "application/json", "x-real-ip": "203.0.113.20" },
      body: JSON.stringify({ code }),
    });
    assert.equal(accepted.status, 204);
    const setCookie = accepted.headers.get("set-cookie");
    assert.match(setCookie, /^oc_preview_access=v1\./);
    assert.match(setCookie, /; Max-Age=2592000;/);
    assert.match(setCookie, /; HttpOnly; SameSite=Lax$/);
    assert.doesNotMatch(setCookie, /; Secure$/);
    const browserCookie = setCookie.split(";", 1)[0];

    assert.equal((await fetch(`${server.base}/api/preview/session`, {
      headers: { cookie: browserCookie },
    })).status, 204);
    assert.equal((await fetch(`${server.base}/api/preview/session`, {
      headers: { cookie: `${browserCookie}x` },
    })).status, 401);
  } finally {
    server.stop();
  }
});
