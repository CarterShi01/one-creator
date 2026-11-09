import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import { chmodSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { publicKeyThumbprint } from "../dist/src/home/activation.js";
import { FileHomeRepository } from "../dist/src/home/file-store.js";
import {
  IdentityHandoffSigner,
  normalizeCockpitLocation,
  OfficialIdentityHandoffService,
  verifyIdentityHandoff,
} from "../dist/src/home/handoff.js";
import { HomeService } from "../dist/src/home/service.js";
import { seedInstance } from "./fixtures.mjs";

function pemBase64(key) {
  return Buffer.from(key.export({ type: "pkcs8", format: "pem" })).toString("base64");
}

function fixture() {
  const directory = mkdtempSync(join(tmpdir(), "contextoctopus-handoff-"));
  chmodSync(directory, 0o700);
  const now = Date.parse("2026-10-31T08:00:00.000Z");
  const repository = new FileHomeRepository(directory);
  const home = new HomeService(repository, () => now);
  const signedIn = home.signIn({
    issuer: "https://api.workos.com/",
    subject: "user_handoff_owner",
    email: "owner@example.com",
    displayName: "Private Owner",
  }, 3_600);
  const instanceKeys = generateKeyPairSync("ed25519");
  const instancePublicPem = instanceKeys.publicKey.export({ type: "spki", format: "pem" }).toString();
  seedInstance(repository, signedIn.account.id, {
    id: "private-handoff-01",
    name: "Private brain",
    placement: "existing_server",
    cockpitPath: "https://brain.example.com/cockpit",
    version: "0.3.0",
    publicKeyPem: instancePublicPem,
    publicKeyThumbprint: publicKeyThumbprint(instancePublicPem),
  }, () => now);
  const handoffKeys = generateKeyPairSync("ed25519");
  const signer = new IdentityHandoffSigner(
    pemBase64(handoffKeys.privateKey),
    "https://oc.example.com",
    () => now,
  );
  const service = new OfficialIdentityHandoffService(repository, signer);
  return {
    directory, now, repository, home, signedIn, instancePublicPem, signer, service,
    close() { rmSync(directory, { recursive: true, force: true }); },
  };
}

test("one official sign-in becomes one Instance-bound handoff for the OC App callback", () => {
  const context = fixture();
  try {
    const nonce = Buffer.alloc(32, 3).toString("base64url");
    const issued = context.service.issue(context.signedIn.account.id, "private-handoff-01", nonce);
    // The Instance's OC App (Python) verifies the token and establishes its own session.
    assert.equal(issued.callbackUrl, "https://brain.example.com/v1/auth/callback");
    assert.match(issued.token, /^ih1\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/);
    const identity = verifyIdentityHandoff(issued.token, context.signer.publicKeyPem, {
      issuer: "https://oc.example.com",
      instanceId: "private-handoff-01",
      instancePublicKeyThumbprint: publicKeyThumbprint(context.instancePublicPem),
      callbackOrigin: "https://brain.example.com",
      nonce,
    }, () => context.now);
    assert.deepEqual(identity, {
      issuer: "https://api.workos.com",
      subject: "user_handoff_owner",
      email: "owner@example.com",
      display_name: "Private Owner",
      sessionId: null,
    });
  } finally {
    context.close();
  }
});

test("handoff rejects another Instance, nonce, origin, signature and unowned Instance", () => {
  const context = fixture();
  try {
    const nonce = Buffer.alloc(32, 7).toString("base64url");
    const issued = context.service.issue(context.signedIn.account.id, "private-handoff-01", nonce);
    const expected = {
      issuer: "https://oc.example.com",
      instanceId: "private-handoff-01",
      instancePublicKeyThumbprint: publicKeyThumbprint(context.instancePublicPem),
      callbackOrigin: "https://brain.example.com",
      nonce,
    };
    assert.equal(
      verifyIdentityHandoff(issued.token, context.signer.publicKeyPem, expected, () => context.now).email,
      "owner@example.com",
    );
    for (const changed of [
      { ...expected, instanceId: "another-instance" },
      { ...expected, nonce: Buffer.alloc(32, 8).toString("base64url") },
      { ...expected, callbackOrigin: "https://attacker.example" },
    ]) {
      assert.throws(
        () => verifyIdentityHandoff(issued.token, context.signer.publicKeyPem, changed, () => context.now),
        /binding is invalid/,
      );
    }
    const wrongKey = generateKeyPairSync("ed25519").publicKey
      .export({ type: "spki", format: "pem" }).toString();
    assert.throws(
      () => verifyIdentityHandoff(issued.token, wrongKey, expected, () => context.now),
      /signature is invalid/,
    );
    const another = context.home.signIn({
      issuer: "https://api.workos.com/", subject: "another", email: "another@example.com", displayName: "Another",
    }, 3_600);
    assert.throws(
      () => context.service.issue(another.account.id, "private-handoff-01", nonce),
      (error) => error.code === "instance_not_found",
    );
  } finally {
    context.close();
  }
});

test("Cockpit callback allowlist accepts HTTPS and loopback only", () => {
  assert.equal(normalizeCockpitLocation("/cockpit"), "/cockpit");
  assert.equal(
    normalizeCockpitLocation("https://brain.example.com/cockpit/"),
    "https://brain.example.com/cockpit",
  );
  assert.equal(
    normalizeCockpitLocation("http://127.0.0.1:8787/cockpit"),
    "http://127.0.0.1:8787/cockpit",
  );
  for (const value of [
    "https://user:secret@brain.example.com/cockpit",
    "http://brain.example.com/cockpit",
    "//attacker.example/cockpit",
    "https://brain.example.com/cockpit?token=secret",
  ]) assert.throws(() => normalizeCockpitLocation(value));
});

test("opening a Cockpit always starts the Instance's own login", async () => {
  const { cockpitStartUrl } = await import("../dist/src/launch.js");
  assert.equal(
    cockpitStartUrl("https://brain.example.com/cockpit", "https://oc.example.com"),
    "https://brain.example.com/v1/auth/start?return_to=%2Fcockpit",
  );
  assert.equal(
    cockpitStartUrl("http://127.0.0.1:8787", "https://oc.example.com"),
    "http://127.0.0.1:8787/v1/auth/start?return_to=%2F",
  );
});

test("handoff continuation page resumes without executable inline content", async () => {
  const { homeHandoffLoginPage } = await import("../dist/src/home/handoff-login.js");
  const state = "s".repeat(43);
  const nonce = "n".repeat(43);
  const returnTo = `/api/home/identity-handoff?instance_id=private-handoff-01&state=${state}&nonce=${nonce}`;
  const page = homeHandoffLoginPage(returnTo);
  assert.equal(page.headers["content-security-policy"], "default-src 'none'; frame-ancestors 'none'; base-uri 'none'");
  assert.doesNotMatch(page.body, /<script/i);
  const target = `/api/auth/start?return_to=${encodeURIComponent(returnTo)}`;
  assert.ok(page.body.includes(`<meta http-equiv="refresh" content="0;url=${target}">`));
  assert.throws(() => homeHandoffLoginPage("/elsewhere"));
});
