import assert from "node:assert/strict";
import { createHash, generateKeyPairSync, randomBytes, sign } from "node:crypto";
import { chmodSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import {
  exchangeProofMessage,
  InstanceClaimService,
  registrationProofMessage,
} from "../dist/panel/src/home/claim.js";
import { FileHomeRepository } from "../dist/panel/src/home/file-store.js";
import { HomeService } from "../dist/panel/src/home/service.js";

function keyPair() {
  const keys = generateKeyPairSync("ed25519");
  return {
    privateKey: keys.privateKey,
    publicPem: keys.publicKey.export({ type: "spki", format: "pem" }).toString(),
  };
}

function fixture() {
  const directory = mkdtempSync(join(tmpdir(), "contextoctopus-claim-"));
  chmodSync(directory, 0o700);
  let now = Date.parse("2026-10-30T08:00:00.000Z");
  const repository = new FileHomeRepository(directory);
  const home = new HomeService(repository, () => now);
  const signedIn = home.signIn({
    issuer: "https://api.workos.com/",
    subject: "user_claim_owner",
    email: "owner@example.com",
    displayName: "Claim Owner",
  }, 3600);
  const claims = new InstanceClaimService(
    repository,
    randomBytes(32).toString("base64"),
    () => now,
  );
  return {
    directory, repository, home, signedIn, claims,
    advance(milliseconds) { now += milliseconds; },
    requestedAt() { return new Date(now).toISOString(); },
    close() { rmSync(directory, { recursive: true, force: true }); },
  };
}

function register(context, keys, overrides = {}) {
  const challenge = context.claims.challenge("private-claim-01", keys.publicPem);
  const input = {
    challengeId: challenge.challenge_id,
    nonce: challenge.nonce,
    instanceId: challenge.instance_id,
    instanceName: "My claimed brain",
    placement: "existing_server",
    version: "0.2.0",
    cockpitPath: "/cockpit",
    ...overrides,
  };
  const message = registrationProofMessage({
    challengeId: challenge.challenge_id,
    nonce: challenge.nonce,
    instanceId: challenge.instance_id,
    publicKeyThumbprint: challenge.public_key_thumbprint,
    expiresAt: challenge.expires_at,
    instanceName: input.instanceName,
    placement: input.placement,
    version: input.version,
    cockpitLocation: input.cockpitPath,
  });
  return {
    challenge,
    claim: context.claims.register({
      ...input,
      proof: sign(null, Buffer.from(message), keys.privateKey).toString("base64url"),
    }),
  };
}

function exchange(context, keys, claim, nonce = randomBytes(18).toString("base64url")) {
  const requestedAt = context.requestedAt();
  const secretDigest = createHash("sha256")
    .update(claim.claim_secret, "utf8").digest("hex");
  const message = exchangeProofMessage({
    claimId: claim.claim_id,
    secretDigest,
    requestNonce: nonce,
    requestedAt,
  });
  return {
    nonce,
    request: {
      claimId: claim.claim_id,
      claimSecret: claim.claim_secret,
      requestNonce: nonce,
      requestedAt,
      proof: sign(null, Buffer.from(message), keys.privateKey).toString("base64url"),
    },
  };
}

test("proof-of-possession claim binds one official Account and exchanges identity once accepted", async () => {
  const context = fixture();
  try {
    const keys = keyPair();
    const { challenge, claim } = register(context, keys);
    assert.match(claim.human_code, /^[2-9A-HJ-NP-Z]{4}-[2-9A-HJ-NP-Z]{4}$/);
    assert.equal(claim.claim_path, `/console#claim=${claim.human_code}`);
    const disk = readFileSync(join(context.directory, "home-state.json"), "utf8");
    assert.equal(disk.includes(challenge.nonce), false);
    assert.equal(disk.includes(claim.claim_secret), false);
    assert.equal(disk.includes(claim.human_code), false);

    assert.equal(context.claims.preview(claim.human_code).instance_name, "My claimed brain");
    const pendingExchange = await exchange(context, keys, claim);
    assert.deepEqual(context.claims.exchange(pendingExchange.request), {
      state: "pending", retry_after_seconds: 2,
    });
    assert.throws(
      () => context.claims.exchange(pendingExchange.request),
      (error) => error.code === "exchange_replayed",
    );

    const accepted = context.claims.accept(context.signedIn.account.id, claim.human_code);
    assert.equal(accepted.state, "claimed");
    assert.equal(context.claims.accept(context.signedIn.account.id, claim.human_code).state, "claimed");
    const home = context.home.home(context.signedIn.account.id, "disabled");
    assert.equal(home.instances[0].id, "private-claim-01");
    assert.equal(home.instances[0].plan_id, "free");

    const claimedExchange = await exchange(context, keys, claim);
    const result = context.claims.exchange(claimedExchange.request);
    assert.equal(result.state, "claimed");
    assert.equal(result.account.email, "owner@example.com");
    assert.match(result.account.owner_id, /^owner-[a-f0-9]{12}$/);
    assert.equal(result.plan_id, "free");
    assert.throws(
      () => context.claims.challenge("private-claim-01", keys.publicPem),
      (error) => error.code === "instance_already_claimed",
    );
  } finally {
    context.close();
  }
});

test("claim rejects wrong proof, wrong Account, replay, and expiry without leaking secrets", async () => {
  const context = fixture();
  try {
    const keys = keyPair();
    const wrongKeys = keyPair();
    const challenge = context.claims.challenge("private-wrong-proof", keys.publicPem);
    assert.throws(() => context.claims.register({
      challengeId: challenge.challenge_id,
      nonce: challenge.nonce,
      instanceId: challenge.instance_id,
      instanceName: "Wrong proof",
      placement: "local",
      version: null,
      cockpitPath: "/cockpit",
      proof: sign(null, Buffer.from("wrong"), wrongKeys.privateKey).toString("base64url"),
    }), (error) => error.code === "proof_invalid");

    const boundMessage = registrationProofMessage({
      challengeId: challenge.challenge_id,
      nonce: challenge.nonce,
      instanceId: challenge.instance_id,
      publicKeyThumbprint: challenge.public_key_thumbprint,
      expiresAt: challenge.expires_at,
      instanceName: "Bound metadata",
      placement: "local",
      version: null,
      cockpitLocation: "http://127.0.0.1:8787/cockpit",
    });
    assert.throws(() => context.claims.register({
      challengeId: challenge.challenge_id,
      nonce: challenge.nonce,
      instanceId: challenge.instance_id,
      instanceName: "Bound metadata",
      placement: "local",
      version: null,
      cockpitPath: "https://attacker.example/cockpit",
      proof: sign(null, Buffer.from(boundMessage), keys.privateKey).toString("base64url"),
    }), (error) => error.code === "proof_invalid");

    const registered = register(context, keys, { instanceId: "private-claim-01" });
    assert.throws(() => context.claims.register({
      challengeId: registered.challenge.challenge_id,
      nonce: registered.challenge.nonce,
      instanceId: registered.challenge.instance_id,
      instanceName: "Replay",
      placement: "existing_server",
      version: null,
      cockpitPath: "/cockpit",
      proof: "invalid",
    }), (error) => error.code === "challenge_invalid");
    const another = context.home.signIn({
      issuer: "https://api.workos.com/", subject: "other", email: "other@example.com", displayName: "Other",
    }, 3600);
    context.claims.accept(context.signedIn.account.id, registered.claim.human_code);
    assert.throws(
      () => context.claims.accept(another.account.id, registered.claim.human_code),
      (error) => error.code === "claim_already_used",
    );
  } finally {
    context.close();
  }

  const expired = fixture();
  try {
    const keys = keyPair();
    const { claim } = register(expired, keys);
    expired.advance(16 * 60 * 1_000);
    assert.throws(() => expired.claims.preview(claim.human_code), (error) => error.code === "claim_not_found");
    const request = await exchange(expired, keys, claim);
    assert.throws(() => expired.claims.exchange(request.request), (error) => error.code === "claim_not_found");
    assert.equal(readFileSync(join(expired.directory, "home-state.json"), "utf8").includes(claim.claim_secret), false);
  } finally {
    expired.close();
  }
});

