import assert from "node:assert/strict";
import { generateKeyPairSync } from "node:crypto";
import test from "node:test";
import { HomeHandoffIdentityClient } from "../dist/panel/src/home-handoff-client.js";
import { IdentityHandoffSigner, OfficialIdentityHandoffService } from "../dist/panel/src/home/handoff.js";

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
  const client = new HomeHandoffIdentityClient({
    officialOrigin: signer.issuer, publicOrigin: "https://private.example.test",
    instanceId: instance.id, instancePublicKeyThumbprint: instance.publicKeyThumbprint,
    verificationPublicKeyBase64: Buffer.from(signer.publicKeyPem).toString("base64"),
    assertionSecret: "private-device-assertion-fixture-" + "x".repeat(32),
  }, () => now);
  return { client, service, account, instance };
}

test("existing official handoff returns browser login to the same private device request", () => {
  const { client, service, account, instance } = fixture();
  const returnTo = "/link?request=ABCD-EFGH";
  const start = new URL(client.begin(returnTo));
  assert.equal(start.origin, "https://home.example.test");
  assert.equal(start.pathname, "/api/home/identity-handoff");
  const issued = service.issue(account.id, instance.id, start.searchParams.get("nonce"));
  assert.equal(issued.callbackUrl, "https://private.example.test/api/auth/callback");
  const completed = client.complete(issued.token, start.searchParams.get("state"));
  assert.equal(completed.returnTo, returnTo);
  assert.equal(completed.identity.subject, account.subject);
  assert.match(client.assertion(completed.identity).signature, /^[a-f0-9]{64}$/);
  assert.throws(() => client.complete(issued.token, start.searchParams.get("state")), /invalid_identity_handoff_flow/);
});

test("private device login does not authorize an unowned instance or caller-selected external return origin", () => {
  const { client, service, account, instance } = fixture();
  const start = new URL(client.begin("//attacker.example/link"));
  assert.throws(() => service.issue("another-owner", instance.id, start.searchParams.get("nonce")),
    (error) => error.code === "instance_not_found");
  assert.throws(() => service.issue(account.id, "another-instance", start.searchParams.get("nonce")),
    (error) => error.code === "instance_not_found");
  const issued = service.issue(account.id, instance.id, start.searchParams.get("nonce"));
  assert.equal(client.complete(issued.token, start.searchParams.get("state")).returnTo, "/account");
});
