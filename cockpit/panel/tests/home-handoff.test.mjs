import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import { chmodSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { HomeHandoffIdentityClient } from "../dist/panel/src/home-handoff-client.js";
import { publicKeyThumbprint } from "../dist/panel/src/home/activation.js";
import { FileHomeRepository } from "../dist/panel/src/home/file-store.js";
import {
  IdentityHandoffSigner,
  normalizeCockpitLocation,
  OfficialIdentityHandoffService,
  verifyIdentityHandoff,
} from "../dist/panel/src/home/handoff.js";
import { HomeService } from "../dist/panel/src/home/service.js";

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
  home.ensureConfiguredInstance(signedIn.account.id, {
    id: "private-handoff-01",
    name: "Private brain",
    placement: "existing_server",
    cockpitPath: "https://brain.example.com/cockpit",
    version: "0.3.0",
    publicKeyPem: instancePublicPem,
    publicKeyThumbprint: publicKeyThumbprint(instancePublicPem),
  });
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

test("one official sign-in becomes one Instance-bound private session assertion", () => {
  const context = fixture();
  try {
    let randomCounter = 0;
    const client = new HomeHandoffIdentityClient({
      officialOrigin: "https://oc.example.com",
      publicOrigin: "https://brain.example.com",
      instanceId: "private-handoff-01",
      instancePublicKeyThumbprint: publicKeyThumbprint(context.instancePublicPem),
      verificationPublicKeyBase64: Buffer.from(context.signer.publicKeyPem).toString("base64"),
      assertionSecret: "private-instance-assertion-secret-32-bytes",
    }, () => context.now, (size) => Buffer.alloc(size, ++randomCounter));
    const start = new URL(client.begin("/cockpit?project=alpha"));
    assert.equal(start.origin, "https://oc.example.com");
    assert.equal(start.pathname, "/api/home/identity-handoff");
    assert.equal(start.searchParams.get("instance_id"), "private-handoff-01");
    const issued = context.service.issue(
      context.signedIn.account.id,
      "private-handoff-01",
      start.searchParams.get("nonce"),
    );
    assert.equal(issued.callbackUrl, "https://brain.example.com/api/auth/callback");
    const completed = client.complete(issued.token, start.searchParams.get("state"));
    assert.equal(completed.returnTo, "/cockpit?project=alpha");
    assert.deepEqual(completed.identity, {
      issuer: "https://api.workos.com",
      subject: "user_handoff_owner",
      email: "owner@example.com",
      display_name: "Private Owner",
      sessionId: null,
    });
    assert.match(client.assertion(completed.identity).signature, /^[a-f0-9]{64}$/);
    assert.throws(
      () => client.complete(issued.token, start.searchParams.get("state")),
      /invalid_identity_handoff_flow/,
    );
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
