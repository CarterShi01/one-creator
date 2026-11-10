import assert from "node:assert/strict";
import { generateKeyPairSync, sign } from "node:crypto";
import { chmodSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import test from "node:test";

import { HOME_STATE_SCHEMA } from "../dist/contract/home.js";
import {
  ActivationSigner,
  InstanceActivationExchange,
  activationRequestProofMessage,
  publicKeyThumbprint,
  verifyActivation,
} from "../dist/src/home/activation.js";
import { PreviewBillingService } from "../dist/src/home/billing.js";
import { CATALOG_VERSION } from "../dist/src/home/catalog.js";
import { checksumOf, FileHomeRepository } from "../dist/src/home/file-store.js";
import { homeMutationRejection } from "../dist/src/home/http.js";
import { HomeService } from "../dist/src/home/service.js";
import { seedInstance } from "./fixtures.mjs";

const identity = {
  issuer: "https://api.workos.com/",
  subject: "user_preview_billing",
  email: "preview@example.com",
  displayName: "Preview Builder",
};

function pemPair() {
  const pair = generateKeyPairSync("ed25519");
  return {
    privatePem: pair.privateKey.export({ type: "pkcs8", format: "pem" }).toString(),
    publicPem: pair.publicKey.export({ type: "spki", format: "pem" }).toString(),
  };
}

function fixture({ paired = true } = {}) {
  const directory = mkdtempSync(join(tmpdir(), "contextoctopus-billing-"));
  chmodSync(directory, 0o700);
  let now = Date.parse("2026-10-30T08:00:00.000Z");
  let nonce = 0;
  const random = (size) => Buffer.alloc(size, ++nonce);
  const repository = new FileHomeRepository(directory);
  const home = new HomeService(repository, () => now, random);
  const signedIn = home.signIn(identity, 3600);
  const instanceKeys = pemPair();
  seedInstance(repository, signedIn.account.id, {
    id: "private-preview-01",
    name: "My private brain",
    placement: "existing_server",
    cockpitPath: "/cockpit",
    version: "0.1.0",
    publicKeyPem: paired ? instanceKeys.publicPem : null,
    publicKeyThumbprint: paired ? publicKeyThumbprint(instanceKeys.publicPem) : null,
  }, () => now);
  const signingKeys = pemPair();
  const signer = new ActivationSigner(
    Buffer.from(signingKeys.privatePem).toString("base64"),
    "https://oc.example.test",
    () => now,
    random,
  );
  const billing = new PreviewBillingService(repository, signer, () => now, random);
  const activationExchange = new InstanceActivationExchange(repository, signer, () => now);
  return {
    directory, repository, home, signedIn, instanceKeys, signingKeys, signer, billing, activationExchange,
    advance(milliseconds) { now += milliseconds; },
    now() { return now; },
    close() { rmSync(directory, { recursive: true, force: true }); },
  };
}

function activationRequest(context, overrides = {}) {
  const input = {
    instanceId: "private-preview-01",
    requestNonce: "nonce_0123456789_abcdef",
    requestedAt: new Date(context.now()).toISOString(),
    ...overrides,
  };
  const proof = sign(
    null,
    Buffer.from(activationRequestProofMessage({
      instanceId: input.instanceId,
      publicKeyThumbprint: publicKeyThumbprint(context.instanceKeys.publicPem),
      requestNonce: input.requestNonce,
      requestedAt: input.requestedAt,
    }), "utf8"),
    context.instanceKeys.privatePem,
  ).toString("base64url");
  return { ...input, proof };
}

function checkoutRequest(overrides = {}) {
  return {
    instanceId: "private-preview-01",
    targetPlanId: "personal_pro",
    catalogVersion: CATALOG_VERSION,
    idempotencyKey: "browser-generated-key-0001",
    returnTo: "/console?upgrade=done",
    simulation: "success",
    ...overrides,
  };
}

test("preview checkout is idempotent and activates exactly one paired Instance", () => {
  const context = fixture();
  try {
    const accountId = context.signedIn.account.id;
    const pending = context.billing.create(accountId, checkoutRequest());
    assert.equal(pending.status, "pending");
    assert.equal(pending.preview, true);
    assert.equal(pending.amount_minor, 1900);
    assert.deepEqual(context.billing.create(accountId, checkoutRequest()), pending);
    assert.equal(readFileSync(join(context.directory, "home-state.json"), "utf8")
      .includes("browser-generated-key-0001"), false);

    const completed = context.billing.complete(accountId, pending.id);
    assert.equal(completed.status, "completed");
    assert.equal(context.home.home(accountId, "preview").instances[0].plan_id, "personal_pro");
    assert.equal(context.home.home(accountId, "preview").instances[0].activation_status, "activating");
    const state = context.repository.read();
    assert.equal(state.billingEvents.length, 1);
    assert.equal(state.activations.length, 1);

    assert.deepEqual(context.billing.complete(accountId, pending.id), completed);
    assert.equal(context.repository.read().billingEvents.length, 1);
    const lease = state.activations[0];
    const verified = verifyActivation(lease.token, context.signer.publicKeyPem, {
      issuer: "https://oc.example.test",
      accountId,
      instanceId: "private-preview-01",
      publicKeyThumbprint: publicKeyThumbprint(context.instanceKeys.publicPem),
      catalogVersion: CATALOG_VERSION,
    }, context.now());
    assert.equal(verified.state, "active");
    assert.equal(verified.payload.plan_id, "personal_pro");
    assert(verified.payload.capabilities.includes("work.automation"));
    assert.equal("token" in context.billing.activation(accountId, "private-preview-01"), false);
  } finally {
    context.close();
  }
});

test("paired Instance refreshes a signed lease while Free remains tokenless", () => {
  const context = fixture();
  try {
    const free = context.activationExchange.refresh(activationRequest(context));
    assert.equal(free.plan_id, "free");
    assert.equal(free.activation_token, null);
    assert.equal(free.verification_keys[0].key_id, context.signer.keyId);

    const checkout = context.billing.create(context.signedIn.account.id, checkoutRequest());
    context.billing.complete(context.signedIn.account.id, checkout.id);
    const paidRequest = activationRequest(context, { requestNonce: "nonce_0123456789_paid_01" });
    const paid = context.activationExchange.refresh(paidRequest);
    assert.equal(paid.plan_id, "personal_pro");
    assert.match(paid.activation_token, /^act1\./);
    const verified = verifyActivation(paid.activation_token, paid.verification_keys[0].public_key_pem, {
      issuer: "https://oc.example.test",
      accountId: context.signedIn.account.id,
      instanceId: "private-preview-01",
      publicKeyThumbprint: publicKeyThumbprint(context.instanceKeys.publicPem),
      catalogVersion: CATALOG_VERSION,
    }, context.now());
    assert(!verified.payload.capabilities.includes("work.scheduling"));
    assert.equal(context.repository.read().activations.at(-1).leaseId, verified.payload.lease_id);
    assert.equal(context.repository.read().activations.length, 1);
    assert.equal(
      context.home.home(context.signedIn.account.id, "preview").instances[0].activation_status,
      "ready",
    );
  } finally {
    context.close();
  }
});

test("signed Instance heartbeat drives honest health and renews only near lease expiry", () => {
  const context = fixture();
  try {
    const accountId = context.signedIn.account.id;
    context.advance(5 * 60_000 + 1);
    assert.equal(context.home.home(accountId, "preview").instances[0].status, "offline");

    context.activationExchange.refresh(activationRequest(context));
    const healthy = context.home.home(accountId, "preview").instances[0];
    assert.equal(healthy.status, "ready");
    assert.equal(healthy.status_reason, "healthy");

    const checkout = context.billing.create(accountId, checkoutRequest());
    context.billing.complete(accountId, checkout.id);
    const first = context.activationExchange.refresh(activationRequest(context, {
      requestNonce: "nonce_0123456789_paid_health",
    }));
    assert.equal(context.repository.read().activations.length, 1);

    context.advance(6 * 24 * 60 * 60_000);
    const renewed = context.activationExchange.refresh(activationRequest(context, {
      requestNonce: "nonce_0123456789_paid_renew",
    }));
    assert.notEqual(renewed.activation_token, first.activation_token);
    assert.equal(context.repository.read().activations.length, 2);
  } finally {
    context.close();
  }
});

test("Instance activation rejects bad proof, stale time, and nonce replay", () => {
  const context = fixture();
  try {
    const request = activationRequest(context);
    assert.throws(
      () => context.activationExchange.refresh({ ...request, proof: "A".repeat(86) }),
      (error) => error.code === "instance_not_found" && error.status === 404,
    );
    context.activationExchange.refresh(request);
    assert.throws(
      () => context.activationExchange.refresh(request),
      (error) => error.code === "activation_request_replayed" && error.status === 409,
    );
    assert.throws(
      () => context.activationExchange.refresh(activationRequest(context, {
        requestNonce: "nonce_0123456789_stale_1",
        requestedAt: new Date(context.now() - 10 * 60_000).toISOString(),
      })),
      (error) => error.code === "invalid_activation_request" && error.status === 400,
    );
  } finally {
    context.close();
  }
});

test("preview simulator fails, delays, and cancels without changing Plan", () => {
  for (const scenario of ["failure", "delayed"]) {
    const context = fixture();
    try {
      const accountId = context.signedIn.account.id;
      const pending = context.billing.create(accountId, checkoutRequest({
        simulation: scenario,
        idempotencyKey: `browser-generated-${scenario}`,
      }));
      const result = context.billing.complete(accountId, pending.id);
      assert.equal(result.status, scenario === "failure" ? "failed" : "pending");
      assert.equal(context.home.home(accountId, "preview").instances[0].plan_id, "free");
      assert.equal(context.repository.read().activations.length, 0);
      if (scenario === "delayed") {
        assert.equal(context.billing.complete(accountId, pending.id).status, "completed");
        assert.equal(context.home.home(accountId, "preview").instances[0].plan_id, "personal_pro");
      }
    } finally {
      context.close();
    }
  }

  const context = fixture();
  try {
    const accountId = context.signedIn.account.id;
    const pending = context.billing.create(accountId, checkoutRequest());
    assert.equal(context.billing.cancel(accountId, pending.id).status, "cancelled");
    assert.throws(
      () => context.billing.complete(accountId, pending.id),
      (error) => error.code === "checkout_not_pending" && error.status === 409,
    );
    assert.equal(context.home.home(accountId, "preview").instances[0].plan_id, "free");
  } finally {
    context.close();
  }
});

test("checkout fails closed for stale catalog, wrong Account, unsafe route, and unpaired Instance", () => {
  const context = fixture();
  try {
    const accountId = context.signedIn.account.id;
    assert.throws(
      () => context.billing.create(accountId, checkoutRequest({ catalogVersion: CATALOG_VERSION + 1 })),
      (error) => error.code === "catalog_changed",
    );
    assert.throws(
      () => context.billing.create(accountId, checkoutRequest({ returnTo: "https://evil.example/" })),
      (error) => error.code === "invalid_return_path",
    );
    const another = context.home.signIn({
      ...identity, subject: "another", email: "another@example.com",
    }, 3600);
    assert.throws(
      () => context.billing.create(another.account.id, checkoutRequest()),
      (error) => error.code === "instance_not_found",
    );
    const pending = context.billing.create(accountId, checkoutRequest());
    assert.throws(
      () => context.billing.get(another.account.id, pending.id),
      (error) => error.code === "checkout_not_found",
    );
    context.repository.update((state) => {
      state.checkouts = state.checkouts.map((item) => item.id === pending.id
        ? { ...item, catalogVersion: CATALOG_VERSION + 1 } : item);
    });
    assert.throws(
      () => context.billing.complete(accountId, pending.id),
      (error) => error.code === "catalog_changed",
    );
  } finally {
    context.close();
  }

  const unpaired = fixture({ paired: false });
  try {
    assert.throws(
      () => unpaired.billing.create(unpaired.signedIn.account.id, checkoutRequest()),
      (error) => error.code === "instance_not_paired",
    );
  } finally {
    unpaired.close();
  }

  const mismatched = fixture({ paired: false });
  try {
    const differentKey = pemPair();
    assert.throws(() => seedInstance(mismatched.repository, mismatched.signedIn.account.id, {
      id: "private-preview-01",
      name: "My private brain",
      placement: "existing_server",
      cockpitPath: "/cockpit",
      version: "0.1.0",
      publicKeyPem: mismatched.instanceKeys.publicPem,
      publicKeyThumbprint: publicKeyThumbprint(differentKey.publicPem),
    }), /does not match/);
  } finally {
    mismatched.close();
  }
});

test("activation signature, key binding, time bounds, and catalog binding fail closed", () => {
  let now = Date.parse("2026-10-30T08:00:00.000Z");
  const signing = pemPair();
  const instance = pemPair();
  const thumbprint = publicKeyThumbprint(instance.publicPem);
  const signer = new ActivationSigner(
    Buffer.from(signing.privatePem).toString("base64"),
    "https://oc.example.test",
    () => now,
    () => Buffer.alloc(18, 9),
  );
  const issued = signer.issue({
    accountId: "acct_test",
    instanceId: "instance_test",
    publicKeyThumbprint: thumbprint,
    planId: "personal_pro",
    catalogVersion: CATALOG_VERSION,
    capabilities: ["work.automation"],
  });
  const expected = {
    issuer: "https://oc.example.test",
    accountId: "acct_test",
    instanceId: "instance_test",
    publicKeyThumbprint: thumbprint,
    catalogVersion: CATALOG_VERSION,
  };
  assert.equal(verifyActivation(issued.token, signer.publicKeyPem, expected, now).state, "active");
  assert.throws(() => verifyActivation(`${issued.token}x`, signer.publicKeyPem, expected, now), /signature/);
  assert.throws(() => verifyActivation(issued.token, signer.publicKeyPem, {
    ...expected, publicKeyThumbprint: "0".repeat(64),
  }, now), /binding/);
  assert.throws(() => verifyActivation(issued.token, signer.publicKeyPem, {
    ...expected, catalogVersion: CATALOG_VERSION + 1,
  }, now), /binding/);

  now = Date.parse(issued.payload.expires_at) + 1;
  assert.equal(verifyActivation(issued.token, signer.publicKeyPem, expected, now).state, "offline_grace");
  now = Date.parse(issued.payload.offline_grace_until) + 1;
  assert.throws(() => verifyActivation(issued.token, signer.publicKeyPem, expected, now), /expired/);
});

test("v1 official state migrates only after its original checksum verifies", () => {
  const context = fixture();
  try {
    const path = join(context.directory, "home-state.json");
    const current = context.repository.read();
    const unsigned = {
      schema: "contextoctopus.home-state/1",
      revision: current.revision,
      accounts: current.accounts,
      sessions: current.sessions,
      instances: current.instances.map(({ activationStatus, publicKeyPem, publicKeyThumbprint, componentsRevision, activationRequestDigests, ...row }) => row),
      checkouts: [],
    };
    writeFileSync(path, `${JSON.stringify({ ...unsigned, checksum: checksumOf(unsigned) }, null, 2)}\n`, { mode: 0o600 });
    const migrated = new FileHomeRepository(context.directory).read();
    assert.equal(migrated.schema, HOME_STATE_SCHEMA);
    assert.equal(migrated.revision, unsigned.revision + 1);
    assert.equal(migrated.instances[0].activationStatus, "free");
    assert.equal(migrated.instances[0].componentsRevision, 1);
    assert.deepEqual(migrated.instances[0].activationRequestDigests, []);
    assert.deepEqual(migrated.activations, []);
    assert.deepEqual(migrated.claims, []);
    assert.deepEqual(migrated.nativeGrants, []);
  } finally {
    context.close();
  }
});

test("v2 billing state migrates without changing checkout or activation facts", () => {
  const context = fixture();
  try {
    const accountId = context.signedIn.account.id;
    const checkout = context.billing.create(accountId, checkoutRequest());
    context.billing.complete(accountId, checkout.id);
    const current = context.repository.read();
    const unsigned = {
      schema: "contextoctopus.home-state/2",
      revision: current.revision,
      accounts: current.accounts,
      sessions: current.sessions,
      instances: current.instances.map(({ componentsRevision, activationRequestDigests, ...row }) => row),
      checkouts: current.checkouts,
      billingEvents: current.billingEvents,
      activations: current.activations,
    };
    const path = join(context.directory, "home-state.json");
    writeFileSync(path, `${JSON.stringify({ ...unsigned, checksum: checksumOf(unsigned) }, null, 2)}\n`, { mode: 0o600 });
    const migrated = new FileHomeRepository(context.directory).read();
    assert.equal(migrated.schema, HOME_STATE_SCHEMA);
    assert.equal(migrated.revision, current.revision + 1);
    assert.equal(migrated.checkouts[0].status, "completed");
    assert.equal(migrated.activations.length, 1);
    assert.deepEqual(migrated.claimChallenges, []);
    assert.deepEqual(migrated.claims, []);
    assert.deepEqual(migrated.nativeGrants, []);
    assert.equal(migrated.instances[0].componentsRevision, 1);
    assert.deepEqual(migrated.instances[0].activationRequestDigests, []);
  } finally {
    context.close();
  }
});

test("v3 claim state migrates with a Component revision and unchanged ownership", () => {
  const context = fixture();
  try {
    const current = context.repository.read();
    const unsigned = {
      schema: "contextoctopus.home-state/3",
      revision: current.revision,
      accounts: current.accounts,
      sessions: current.sessions,
      instances: current.instances.map(({ componentsRevision, activationRequestDigests, ...row }) => row),
      checkouts: current.checkouts,
      billingEvents: current.billingEvents,
      activations: current.activations,
      claimChallenges: current.claimChallenges,
      claims: current.claims,
    };
    const path = join(context.directory, "home-state.json");
    writeFileSync(path, `${JSON.stringify({ ...unsigned, checksum: checksumOf(unsigned) }, null, 2)}\n`, { mode: 0o600 });
    const migrated = new FileHomeRepository(context.directory).read();
    assert.equal(migrated.schema, HOME_STATE_SCHEMA);
    assert.equal(migrated.revision, current.revision + 1);
    assert.equal(migrated.instances[0].ownerAccountId, current.instances[0].ownerAccountId);
    assert.equal(migrated.instances[0].componentsRevision, 1);
    assert.deepEqual(migrated.instances[0].activationRequestDigests, []);
    assert.deepEqual(migrated.nativeGrants, []);
  } finally {
    context.close();
  }
});

test("v4 Component state migrates with an empty activation replay window", () => {
  const context = fixture();
  try {
    const current = context.repository.read();
    const unsigned = {
      schema: "contextoctopus.home-state/4",
      revision: current.revision,
      accounts: current.accounts,
      sessions: current.sessions,
      instances: current.instances.map(({ activationRequestDigests, ...row }) => row),
      checkouts: current.checkouts,
      billingEvents: current.billingEvents,
      activations: current.activations,
      claimChallenges: current.claimChallenges,
      claims: current.claims,
    };
    const path = join(context.directory, "home-state.json");
    writeFileSync(path, `${JSON.stringify({ ...unsigned, checksum: checksumOf(unsigned) }, null, 2)}\n`, { mode: 0o600 });
    const migrated = new FileHomeRepository(context.directory).read();
    assert.equal(migrated.schema, HOME_STATE_SCHEMA);
    assert.equal(migrated.revision, current.revision + 1);
    assert.equal(migrated.instances[0].componentsRevision, current.instances[0].componentsRevision);
    assert.deepEqual(migrated.instances[0].activationRequestDigests, []);
    assert.deepEqual(migrated.nativeGrants, []);
  } finally {
    context.close();
  }
});

test("Home mutations require JSON from a same-origin browser request", () => {
  assert.equal(homeMutationRejection({
    "content-type": "application/json; charset=utf-8",
    "sec-fetch-site": "same-origin",
  }), null);
  assert.deepEqual(homeMutationRejection({
    "content-type": "text/plain",
    "sec-fetch-site": "same-origin",
  }), {
    status: 415, error: "json_required", detail: "Home changes require application/json.",
  });
  assert.deepEqual(homeMutationRejection({
    "content-type": "application/json",
    "sec-fetch-site": "cross-site",
  }), {
    status: 403, error: "same_origin_required", detail: "Home changes must come from this product origin.",
  });
  assert.equal(homeMutationRejection({ "content-type": "application/json" })?.status, 403);
});
