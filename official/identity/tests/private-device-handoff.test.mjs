import assert from "node:assert/strict";
import { generateKeyPairSync, randomBytes } from "node:crypto";
import test from "node:test";
import {
  IdentityHandoffSigner,
  OfficialIdentityHandoffService,
  verifyIdentityHandoff,
} from "../dist/src/home/handoff.js";
import { existingHomeHandoffLogin } from "../dist/src/home/handoff-login.js";

function fixture() {
  const now = Date.parse("2026-11-06T08:00:00Z");
  const keys = generateKeyPairSync("ed25519");
  const signer = new IdentityHandoffSigner(
    Buffer.from(keys.privateKey.export({ type: "pkcs8", format: "pem" })).toString("base64"),
    "https://home.example.test", () => now,
  );
  const account = { id: "official-owner", issuer: "https://api.workos.com", subject: "user_device_owner",
    email: "owner@example.test", displayName: "Device owner" };
  const instance = { id: "private-device-test", ownerAccountId: account.id,
    publicKeyThumbprint: "a".repeat(64), cockpitPath: "https://private.example.test/cockpit" };
  const service = new OfficialIdentityHandoffService({
    read: () => ({ accounts: [account], instances: [instance] }),
  }, signer);
  return { now, signer, service, account, instance };
}

test("existing official session resumes a private Instance login with a signed handoff", () => {
  const { now, signer, service, account, instance } = fixture();
  const nonce = randomBytes(32).toString("base64url");
  const state = randomBytes(32).toString("base64url");
  const returnTo = `/api/home/identity-handoff?instance_id=${instance.id}&state=${state}&nonce=${nonce}`;
  const home = { authenticate: (token) => token === "home1.live" ? { id: account.id } : null };
  assert.equal(existingHomeHandoffLogin(returnTo, null, home, service), null);
  const resumed = new URL(existingHomeHandoffLogin(returnTo, "home1.live", home, service));
  assert.equal(`${resumed.origin}${resumed.pathname}`, "https://private.example.test/v1/auth/callback");
  assert.equal(resumed.searchParams.get("state"), state);
  const identity = verifyIdentityHandoff(resumed.searchParams.get("handoff"), signer.publicKeyPem, {
    issuer: signer.issuer, instanceId: instance.id, instancePublicKeyThumbprint: instance.publicKeyThumbprint,
    callbackOrigin: "https://private.example.test", nonce,
  }, () => now);
  assert.equal(identity.subject, account.subject);
  // Non-handoff continuations are not resumed here; they go through WorkOS.
  assert.equal(existingHomeHandoffLogin("/account", "home1.live", home, service), null);
});

test("private device login does not authorize an unowned instance", () => {
  const { service, account, instance } = fixture();
  const nonce = randomBytes(32).toString("base64url");
  assert.throws(() => service.issue("another-owner", instance.id, nonce),
    (error) => error.code === "instance_not_found");
  assert.throws(() => service.issue(account.id, "another-instance", nonce),
    (error) => error.code === "instance_not_found");
  assert.equal(service.issue(account.id, instance.id, nonce).callbackUrl,
    "https://private.example.test/v1/auth/callback");
});
