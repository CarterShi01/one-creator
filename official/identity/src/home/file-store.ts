import { createHash, randomBytes } from "node:crypto";
import {
  closeSync,
  constants,
  existsSync,
  fsyncSync,
  lstatSync,
  mkdirSync,
  openSync,
  readFileSync,
  renameSync,
  statSync,
  unlinkSync,
  writeSync,
} from "node:fs";
import { dirname, isAbsolute, join } from "node:path";
import {
  HOME_STATE_SCHEMA,
  HOME_STATE_SCHEMA_V1,
  HOME_STATE_SCHEMA_V2,
  HOME_STATE_SCHEMA_V3,
  HOME_STATE_SCHEMA_V4,
  HOME_STATE_SCHEMA_V5,
  type HomeComponentId,
  type HomePlanId,
} from "../../contract/home.js";
import { COMPONENT_IDS, PLAN_IDS } from "./catalog.js";
import { normalizeCockpitLocation } from "./handoff.js";
import type {
  HomeRepository,
  MutableOfficialHomeState,
  OfficialHomeState,
} from "./repository.js";

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

function checksumValue(state: unknown): string {
  return createHash("sha256").update(canonical(state), "utf8").digest("hex");
}

function checksumOf(state: Omit<OfficialHomeState, "checksum">): string {
  return checksumValue(state);
}

function withChecksum(state: Omit<OfficialHomeState, "checksum">): OfficialHomeState {
  return { ...state, checksum: checksumOf(state) };
}

function initialState(): OfficialHomeState {
  return withChecksum({
    schema: HOME_STATE_SCHEMA,
    revision: 0,
    accounts: [],
    sessions: [],
    instances: [],
    checkouts: [],
    billingEvents: [],
    activations: [],
    claimChallenges: [],
    claims: [],
    nativeGrants: [],
  });
}

function requireString(value: unknown, label: string, max = 512): asserts value is string {
  if (typeof value !== "string" || !value || value.length > max) {
    throw new Error(`invalid Home state ${label}`);
  }
}

function requireNullableString(value: unknown, label: string, max = 512): asserts value is string | null {
  if (value !== null && (typeof value !== "string" || value.length > max)) {
    throw new Error(`invalid Home state ${label}`);
  }
}

function requireTimestamp(value: unknown, label: string): asserts value is string {
  requireString(value, label, 64);
  if (!Number.isFinite(Date.parse(value))) throw new Error(`invalid Home state ${label}`);
}

function requireNullableTimestamp(value: unknown, label: string): asserts value is string | null {
  if (value !== null) requireTimestamp(value, label);
}

function migrateV1(document: Record<string, unknown>): OfficialHomeState {
  const expected = ["accounts", "checkouts", "checksum", "instances", "revision", "schema", "sessions"];
  if (JSON.stringify(Object.keys(document).sort()) !== JSON.stringify(expected)
      || document.schema !== HOME_STATE_SCHEMA_V1
      || !Number.isSafeInteger(document.revision)
      || !Array.isArray(document.accounts) || !Array.isArray(document.sessions)
      || !Array.isArray(document.instances) || !Array.isArray(document.checkouts)
      || document.checkouts.length !== 0) {
    throw new Error("invalid Home v1 state fields");
  }
  requireString(document.checksum, "v1 checksum", 64);
  const unsigned = {
    schema: document.schema,
    revision: document.revision,
    accounts: document.accounts,
    sessions: document.sessions,
    instances: document.instances,
    checkouts: document.checkouts,
  };
  if (!/^[a-f0-9]{64}$/.test(document.checksum) || checksumValue(unsigned) !== document.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return withChecksum({
    schema: HOME_STATE_SCHEMA,
    revision: Number(document.revision) + 1,
    accounts: document.accounts as OfficialHomeState["accounts"],
    sessions: document.sessions as OfficialHomeState["sessions"],
    instances: (document.instances as Record<string, unknown>[]).map((instance) => ({
      ...instance,
      activationStatus: "free",
      publicKeyPem: null,
      publicKeyThumbprint: null,
      componentsRevision: 1,
      activationRequestDigests: [],
    })) as unknown as OfficialHomeState["instances"],
    checkouts: [],
    billingEvents: [],
    activations: [],
    claimChallenges: [],
    claims: [],
    nativeGrants: [],
  });
}

function migrateV2(document: Record<string, unknown>): OfficialHomeState {
  const expected = [
    "accounts", "activations", "billingEvents", "checkouts", "checksum",
    "instances", "revision", "schema", "sessions",
  ];
  if (JSON.stringify(Object.keys(document).sort()) !== JSON.stringify(expected)
      || document.schema !== HOME_STATE_SCHEMA_V2
      || !Number.isSafeInteger(document.revision)
      || !Array.isArray(document.accounts) || !Array.isArray(document.sessions)
      || !Array.isArray(document.instances) || !Array.isArray(document.checkouts)
      || !Array.isArray(document.billingEvents) || !Array.isArray(document.activations)) {
    throw new Error("invalid Home v2 state fields");
  }
  requireString(document.checksum, "v2 checksum", 64);
  const unsigned = {
    schema: document.schema,
    revision: document.revision,
    accounts: document.accounts,
    sessions: document.sessions,
    instances: document.instances,
    checkouts: document.checkouts,
    billingEvents: document.billingEvents,
    activations: document.activations,
  };
  if (!/^[a-f0-9]{64}$/.test(document.checksum) || checksumValue(unsigned) !== document.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return withChecksum({
    ...unsigned,
    schema: HOME_STATE_SCHEMA,
    revision: Number(document.revision) + 1,
    instances: (document.instances as Record<string, unknown>[]).map((instance) => ({
      ...instance,
      componentsRevision: 1,
      activationRequestDigests: [],
    })),
    claimChallenges: [],
    claims: [],
    nativeGrants: [],
  } as unknown as Omit<OfficialHomeState, "checksum">);
}

function migrateV3(document: Record<string, unknown>): OfficialHomeState {
  const expected = [
    "accounts", "activations", "billingEvents", "checkouts", "checksum",
    "claimChallenges", "claims", "instances", "revision", "schema", "sessions",
  ];
  if (JSON.stringify(Object.keys(document).sort()) !== JSON.stringify(expected)
      || document.schema !== HOME_STATE_SCHEMA_V3
      || !Number.isSafeInteger(document.revision)
      || !Array.isArray(document.accounts) || !Array.isArray(document.sessions)
      || !Array.isArray(document.instances) || !Array.isArray(document.checkouts)
      || !Array.isArray(document.billingEvents) || !Array.isArray(document.activations)
      || !Array.isArray(document.claimChallenges) || !Array.isArray(document.claims)) {
    throw new Error("invalid Home v3 state fields");
  }
  requireString(document.checksum, "v3 checksum", 64);
  const unsigned = {
    schema: document.schema,
    revision: document.revision,
    accounts: document.accounts,
    sessions: document.sessions,
    instances: document.instances,
    checkouts: document.checkouts,
    billingEvents: document.billingEvents,
    activations: document.activations,
    claimChallenges: document.claimChallenges,
    claims: document.claims,
  };
  if (!/^[a-f0-9]{64}$/.test(document.checksum) || checksumValue(unsigned) !== document.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return withChecksum({
    ...unsigned,
    schema: HOME_STATE_SCHEMA,
    nativeGrants: [],
    revision: Number(document.revision) + 1,
    instances: (document.instances as Record<string, unknown>[]).map((instance) => ({
      ...instance,
      componentsRevision: 1,
      activationRequestDigests: [],
    })),
  } as unknown as Omit<OfficialHomeState, "checksum">);
}

function migrateV4(document: Record<string, unknown>): OfficialHomeState {
  const expected = [
    "accounts", "activations", "billingEvents", "checkouts", "checksum",
    "claimChallenges", "claims", "instances", "revision", "schema", "sessions",
  ];
  if (JSON.stringify(Object.keys(document).sort()) !== JSON.stringify(expected)
      || document.schema !== HOME_STATE_SCHEMA_V4
      || !Number.isSafeInteger(document.revision)
      || !Array.isArray(document.accounts) || !Array.isArray(document.sessions)
      || !Array.isArray(document.instances) || !Array.isArray(document.checkouts)
      || !Array.isArray(document.billingEvents) || !Array.isArray(document.activations)
      || !Array.isArray(document.claimChallenges) || !Array.isArray(document.claims)) {
    throw new Error("invalid Home v4 state fields");
  }
  requireString(document.checksum, "v4 checksum", 64);
  const unsigned = {
    schema: document.schema,
    revision: document.revision,
    accounts: document.accounts,
    sessions: document.sessions,
    instances: document.instances,
    checkouts: document.checkouts,
    billingEvents: document.billingEvents,
    activations: document.activations,
    claimChallenges: document.claimChallenges,
    claims: document.claims,
  };
  if (!/^[a-f0-9]{64}$/.test(document.checksum) || checksumValue(unsigned) !== document.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return withChecksum({
    ...unsigned,
    schema: HOME_STATE_SCHEMA,
    nativeGrants: [],
    revision: Number(document.revision) + 1,
    instances: (document.instances as Record<string, unknown>[]).map((instance) => ({
      ...instance,
      activationRequestDigests: [],
    })),
  } as unknown as Omit<OfficialHomeState, "checksum">);
}

function migrateV5(document: Record<string, unknown>): OfficialHomeState {
  const expected = [
    "accounts", "activations", "billingEvents", "checkouts", "checksum",
    "claimChallenges", "claims", "instances", "revision", "schema", "sessions",
  ];
  if (JSON.stringify(Object.keys(document).sort()) !== JSON.stringify(expected)
      || !Number.isSafeInteger(document.revision) || Number(document.revision) < 0) {
    throw new Error("invalid Home v5 state fields");
  }
  const { checksum, ...unsigned } = document;
  if (typeof checksum !== "string" || checksumValue(unsigned) !== checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return withChecksum({
    ...unsigned,
    schema: HOME_STATE_SCHEMA,
    revision: Number(document.revision) + 1,
    nativeGrants: [],
  } as unknown as Omit<OfficialHomeState, "checksum">);
}

function validate(document: unknown): OfficialHomeState {
  if (document == null || typeof document !== "object" || Array.isArray(document)) {
    throw new Error("invalid Home state document");
  }
  const row = document as Record<string, unknown>;
  const expected = [
    "accounts", "activations", "billingEvents", "checkouts", "checksum",
    "claimChallenges", "claims", "instances", "nativeGrants", "revision", "schema", "sessions",
  ];
  if (JSON.stringify(Object.keys(row).sort()) !== JSON.stringify(expected)
      || row.schema !== HOME_STATE_SCHEMA
      || !Number.isSafeInteger(row.revision) || Number(row.revision) < 0
      || !Array.isArray(row.accounts) || !Array.isArray(row.sessions)
      || !Array.isArray(row.instances) || !Array.isArray(row.checkouts)
      || !Array.isArray(row.billingEvents) || !Array.isArray(row.activations)
      || !Array.isArray(row.claimChallenges) || !Array.isArray(row.claims)
      || !Array.isArray(row.nativeGrants) || row.nativeGrants.length > 1024) {
    throw new Error("invalid Home state fields");
  }

  const accountIds = new Set<string>();
  const subjects = new Set<string>();
  const emails = new Set<string>();
  for (const account of row.accounts as Record<string, unknown>[]) {
    requireString(account.id, "account id", 96);
    requireString(account.issuer, "account issuer", 512);
    requireString(account.subject, "account subject", 256);
    requireString(account.email, "account email", 320);
    if (typeof account.displayName !== "string" || account.displayName.length > 80) {
      throw new Error("invalid Home state account display name");
    }
    requireTimestamp(account.createdAt, "account createdAt");
    requireTimestamp(account.updatedAt, "account updatedAt");
    const identity = `${account.issuer}\n${account.subject}`;
    if (accountIds.has(account.id) || subjects.has(identity) || emails.has(account.email)) {
      throw new Error("duplicate Home account identity");
    }
    accountIds.add(account.id);
    subjects.add(identity);
    emails.add(account.email);
  }

  const sessionDigests = new Set<string>();
  for (const session of row.sessions as Record<string, unknown>[]) {
    requireString(session.digest, "session digest", 64);
    requireString(session.accountId, "session account", 96);
    requireTimestamp(session.createdAt, "session createdAt");
    requireTimestamp(session.expiresAt, "session expiresAt");
    if (!/^[a-f0-9]{64}$/.test(session.digest) || !accountIds.has(session.accountId)
        || sessionDigests.has(session.digest)) {
      throw new Error("invalid Home session relation");
    }
    sessionDigests.add(session.digest);
  }

  const grantIds = new Set<string>();
  for (const grant of row.nativeGrants as Record<string, unknown>[]) {
    requireString(grant.id, "native grant id", 64);
    requireString(grant.state, "native state", 128);
    requireString(grant.redirectUri, "native redirect", 160);
    requireString(grant.challenge, "native challenge", 64);
    requireString(grant.cancelDigest, "native cancellation", 64);
    requireNullableString(grant.codeDigest, "native code", 64);
    requireNullableString(grant.accountId, "native account", 96);
    requireNullableString(grant.sessionDigest, "native session", 64);
    requireTimestamp(grant.createdAt, "native createdAt");
    requireTimestamp(grant.expiresAt, "native expiresAt");
    requireNullableTimestamp(grant.codeExpiresAt, "native codeExpiresAt");
    if (grantIds.has(grant.id) || !/^[A-Za-z0-9_-]{32,64}$/.test(grant.id)
        || !/^[A-Za-z0-9_-]{43,128}$/.test(grant.state)
        || !/^[A-Za-z0-9_-]{43}$/.test(grant.challenge)
        || !/^[a-f0-9]{64}$/.test(grant.cancelDigest)
        || !/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/oc-account\/callback$/.test(grant.redirectUri)
        || Number(new URL(grant.redirectUri).port) > 65535
        || !["pending", "approved", "consumed", "cancelled"].includes(String(grant.status))
        || (grant.codeDigest !== null && !/^[a-f0-9]{64}$/.test(String(grant.codeDigest)))
        || (grant.sessionDigest !== null && !/^[a-f0-9]{64}$/.test(String(grant.sessionDigest)))
        || (grant.accountId !== null && !accountIds.has(String(grant.accountId)))
        || (grant.status === "approved" && (!grant.accountId || !grant.codeDigest || !grant.codeExpiresAt))
        || (grant.status === "pending" && (grant.accountId !== null || grant.codeDigest !== null
          || grant.codeExpiresAt !== null || grant.sessionDigest !== null))
        || (grant.status === "consumed" && (!grant.accountId || !grant.codeDigest
          || !grant.codeExpiresAt || !grant.sessionDigest))
        || (grant.codeExpiresAt !== null && (Date.parse(String(grant.codeExpiresAt)) > Date.parse(grant.expiresAt)
          || Date.parse(String(grant.codeExpiresAt)) <= Date.parse(grant.createdAt)))
        || Date.parse(grant.createdAt) >= Date.parse(grant.expiresAt)) {
      throw new Error("invalid Home native grant relation");
    }
    grantIds.add(grant.id);
  }

  const instanceIds = new Set<string>();
  const instanceOwners = new Map<string, string>();
  for (const instance of row.instances as Record<string, unknown>[]) {
    requireString(instance.id, "instance id", 96);
    requireString(instance.ownerAccountId, "instance owner", 96);
    requireString(instance.name, "instance name", 80);
    requireString(instance.placement, "instance placement", 32);
    requireString(instance.status, "instance status", 32);
    requireString(instance.statusReason, "instance status reason", 160);
    requireString(instance.cockpitPath, "instance cockpit path", 512);
    requireString(instance.planId, "instance plan", 32);
    requireString(instance.activationStatus, "instance activation status", 32);
    requireNullableString(instance.publicKeyPem, "instance public key", 2_048);
    requireNullableString(instance.publicKeyThumbprint, "instance public key thumbprint", 64);
    requireTimestamp(instance.createdAt, "instance createdAt");
    requireTimestamp(instance.updatedAt, "instance updatedAt");
    requireNullableTimestamp(instance.lastSeenAt, "instance lastSeenAt");
    if (instance.version !== null && (typeof instance.version !== "string" || instance.version.length > 64)) {
      throw new Error("invalid Home instance version");
    }
    const components = instance.enabledComponents as unknown[];
    const activationRequestDigests = instance.activationRequestDigests as unknown[];
    const keyPairAbsent = instance.publicKeyPem === null && instance.publicKeyThumbprint === null;
    const keyPairPresent = typeof instance.publicKeyPem === "string"
      && instance.publicKeyPem.startsWith("-----BEGIN PUBLIC KEY-----")
      && typeof instance.publicKeyThumbprint === "string"
      && /^[a-f0-9]{64}$/.test(instance.publicKeyThumbprint);
    if (!accountIds.has(instance.ownerAccountId) || instanceIds.has(instance.id)
        || !new Set(["local", "recommended_cloud", "existing_server"]).has(instance.placement)
        || !new Set(["preparing", "waiting_for_claim", "ready", "offline", "needs_attention"]).has(instance.status)
        || !new Set(["free", "activating", "ready", "needs_attention"]).has(instance.activationStatus)
        || (() => {
          try { return normalizeCockpitLocation(String(instance.cockpitPath)) !== instance.cockpitPath; }
          catch { return true; }
        })()
        || !PLAN_IDS.has(instance.planId as HomePlanId)
        || !Array.isArray(components)
        || !components.every((item) => typeof item === "string" && COMPONENT_IDS.has(item as HomeComponentId))
        || !components.includes("core")
        || new Set(components).size !== components.length
        || !Number.isSafeInteger(instance.componentsRevision) || Number(instance.componentsRevision) < 1
        || !Array.isArray(activationRequestDigests) || activationRequestDigests.length > 16
        || !activationRequestDigests.every((item) => typeof item === "string" && /^[a-f0-9]{64}$/.test(item))
        || new Set(activationRequestDigests).size !== activationRequestDigests.length
        || typeof instance.primary !== "boolean"
        || (!keyPairAbsent && !keyPairPresent)
        || (instance.activationStatus === "ready" && !keyPairPresent)) {
      throw new Error("invalid Home instance relation");
    }
    instanceIds.add(instance.id);
    instanceOwners.set(instance.id, instance.ownerAccountId);
  }

  const checkoutIds = new Set<string>();
  const idempotencyDigests = new Set<string>();
  for (const checkout of row.checkouts as Record<string, unknown>[]) {
    requireString(checkout.id, "checkout id", 96);
    requireString(checkout.accountId, "checkout account", 96);
    requireString(checkout.instanceId, "checkout instance", 96);
    requireString(checkout.targetPlanId, "checkout plan", 32);
    requireString(checkout.currency, "checkout currency", 3);
    requireString(checkout.interval, "checkout interval", 16);
    requireString(checkout.status, "checkout status", 32);
    requireString(checkout.statusReason, "checkout status reason", 160);
    requireString(checkout.simulation, "checkout simulation", 16);
    requireString(checkout.idempotencyDigest, "checkout idempotency digest", 64);
    requireString(checkout.returnTo, "checkout return path", 2_048);
    requireNullableString(checkout.eventId, "checkout event", 96);
    requireNullableString(checkout.activationLeaseId, "checkout activation lease", 96);
    requireTimestamp(checkout.createdAt, "checkout createdAt");
    requireTimestamp(checkout.updatedAt, "checkout updatedAt");
    if (checkoutIds.has(checkout.id) || idempotencyDigests.has(checkout.idempotencyDigest)
        || !accountIds.has(checkout.accountId)
        || instanceOwners.get(String(checkout.instanceId)) !== checkout.accountId
        || !PLAN_IDS.has(checkout.targetPlanId as HomePlanId) || checkout.targetPlanId === "free"
        || checkout.currency !== "usd" || checkout.interval !== "month"
        || !Number.isSafeInteger(checkout.catalogVersion) || Number(checkout.catalogVersion) < 1
        || !Number.isSafeInteger(checkout.amountMinor) || Number(checkout.amountMinor) < 0
        || !new Set(["pending", "completed", "cancelled", "failed"]).has(checkout.status)
        || !new Set(["success", "failure", "delayed"]).has(checkout.simulation)
        || !/^[a-f0-9]{64}$/.test(checkout.idempotencyDigest)
        || !checkout.returnTo.startsWith("/") || checkout.returnTo.startsWith("//")) {
      throw new Error("invalid Home checkout relation");
    }
    checkoutIds.add(checkout.id);
    idempotencyDigests.add(checkout.idempotencyDigest);
  }

  const challengeIds = new Set<string>();
  for (const challenge of row.claimChallenges as Record<string, unknown>[]) {
    requireString(challenge.id, "claim challenge id", 96);
    requireString(challenge.instanceId, "claim challenge instance", 96);
    requireString(challenge.publicKeyPem, "claim challenge public key", 2_048);
    requireString(challenge.publicKeyThumbprint, "claim challenge thumbprint", 64);
    requireString(challenge.nonceDigest, "claim challenge nonce digest", 64);
    requireTimestamp(challenge.createdAt, "claim challenge createdAt");
    requireTimestamp(challenge.expiresAt, "claim challenge expiresAt");
    requireNullableTimestamp(challenge.consumedAt, "claim challenge consumedAt");
    if (challengeIds.has(challenge.id)
        || !/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(challenge.instanceId)
        || !challenge.publicKeyPem.startsWith("-----BEGIN PUBLIC KEY-----")
        || !/^[a-f0-9]{64}$/.test(challenge.publicKeyThumbprint)
        || !/^[a-f0-9]{64}$/.test(challenge.nonceDigest)
        || Date.parse(challenge.createdAt) >= Date.parse(challenge.expiresAt)) {
      throw new Error("invalid Home claim challenge relation");
    }
    challengeIds.add(challenge.id);
  }

  const claimIds = new Set<string>();
  const humanCodeDigests = new Set<string>();
  for (const claim of row.claims as Record<string, unknown>[]) {
    requireString(claim.id, "claim id", 96);
    requireString(claim.challengeId, "claim challenge", 96);
    requireString(claim.instanceId, "claim instance", 96);
    requireString(claim.instanceName, "claim instance name", 80);
    requireString(claim.placement, "claim placement", 32);
    requireString(claim.cockpitPath, "claim cockpit path", 512);
    requireString(claim.publicKeyPem, "claim public key", 2_048);
    requireString(claim.publicKeyThumbprint, "claim thumbprint", 64);
    requireString(claim.humanCodeDigest, "claim human code digest", 64);
    requireString(claim.secretDigest, "claim secret digest", 64);
    requireString(claim.state, "claim state", 16);
    requireNullableString(claim.ownerAccountId, "claim owner account", 96);
    requireTimestamp(claim.createdAt, "claim createdAt");
    requireTimestamp(claim.expiresAt, "claim expiresAt");
    requireNullableTimestamp(claim.acceptedAt, "claim acceptedAt");
    requireNullableTimestamp(claim.exchangedAt, "claim exchangedAt");
    if (claim.version !== null && (typeof claim.version !== "string" || claim.version.length > 64)) {
      throw new Error("invalid Home claim version");
    }
    const nonceDigests = claim.exchangeNonceDigests as unknown[];
    const accepted = claim.state === "accepted";
    const relatedInstance = row.instances.find((item) => (
      (item as Record<string, unknown>).id === claim.instanceId
    )) as Record<string, unknown> | undefined;
    if (claimIds.has(claim.id) || humanCodeDigests.has(claim.humanCodeDigest)
        || !challengeIds.has(claim.challengeId)
        || !new Set(["local", "recommended_cloud", "existing_server"]).has(claim.placement)
        || (() => {
          try { return normalizeCockpitLocation(String(claim.cockpitPath)) !== claim.cockpitPath; }
          catch { return true; }
        })()
        || !claim.publicKeyPem.startsWith("-----BEGIN PUBLIC KEY-----")
        || !/^[a-f0-9]{64}$/.test(claim.publicKeyThumbprint)
        || !/^[a-f0-9]{64}$/.test(claim.humanCodeDigest)
        || !/^[a-f0-9]{64}$/.test(claim.secretDigest)
        || !new Set(["pending", "accepted", "expired"]).has(claim.state)
        || !Number.isSafeInteger(claim.attempts) || Number(claim.attempts) < 0 || Number(claim.attempts) > 20
        || !Array.isArray(nonceDigests) || nonceDigests.length > 16
        || !nonceDigests.every((item) => typeof item === "string" && /^[a-f0-9]{64}$/.test(item))
        || new Set(nonceDigests).size !== nonceDigests.length
        || Date.parse(claim.createdAt) >= Date.parse(claim.expiresAt)
        || (accepted !== (typeof claim.ownerAccountId === "string"))
        || (accepted !== (typeof claim.acceptedAt === "string"))
        || (accepted && (!relatedInstance
          || relatedInstance.ownerAccountId !== claim.ownerAccountId
          || relatedInstance.publicKeyThumbprint !== claim.publicKeyThumbprint))
        || (!accepted && relatedInstance !== undefined)) {
      throw new Error("invalid Home claim relation");
    }
    claimIds.add(claim.id);
    humanCodeDigests.add(claim.humanCodeDigest);
  }

  const eventIds = new Set<string>();
  const providerEventIds = new Set<string>();
  for (const event of row.billingEvents as Record<string, unknown>[]) {
    requireString(event.id, "billing event id", 96);
    requireString(event.providerEventId, "provider event id", 96);
    requireString(event.checkoutId, "billing checkout", 96);
    requireString(event.accountId, "billing account", 96);
    requireString(event.instanceId, "billing instance", 96);
    requireString(event.targetPlanId, "billing plan", 32);
    requireTimestamp(event.occurredAt, "billing occurredAt");
    requireTimestamp(event.consumedAt, "billing consumedAt");
    if (eventIds.has(event.id) || providerEventIds.has(event.providerEventId)
        || event.provider !== "preview" || event.type !== "checkout.completed"
        || !checkoutIds.has(event.checkoutId) || !accountIds.has(event.accountId)
        || instanceOwners.get(String(event.instanceId)) !== event.accountId
        || !PLAN_IDS.has(event.targetPlanId as HomePlanId)
        || !Number.isSafeInteger(event.catalogVersion) || Number(event.catalogVersion) < 1) {
      throw new Error("invalid Home billing event relation");
    }
    eventIds.add(event.id);
    providerEventIds.add(event.providerEventId);
  }

  const leaseIds = new Set<string>();
  for (const activation of row.activations as Record<string, unknown>[]) {
    requireString(activation.leaseId, "activation lease id", 96);
    requireString(activation.accountId, "activation account", 96);
    requireString(activation.instanceId, "activation instance", 96);
    requireString(activation.planId, "activation plan", 32);
    requireString(activation.keyId, "activation key id", 64);
    requireString(activation.publicKeyThumbprint, "activation public key thumbprint", 64);
    requireString(activation.token, "activation token", 16_384);
    requireTimestamp(activation.issuedAt, "activation issuedAt");
    requireTimestamp(activation.notBefore, "activation notBefore");
    requireTimestamp(activation.expiresAt, "activation expiresAt");
    requireTimestamp(activation.offlineGraceUntil, "activation offlineGraceUntil");
    if (leaseIds.has(activation.leaseId) || !accountIds.has(activation.accountId)
        || instanceOwners.get(String(activation.instanceId)) !== activation.accountId
        || !PLAN_IDS.has(activation.planId as HomePlanId) || activation.planId === "free"
        || !Number.isSafeInteger(activation.catalogVersion) || Number(activation.catalogVersion) < 1
        || !/^[a-f0-9]{16,64}$/.test(activation.keyId)
        || !/^[a-f0-9]{64}$/.test(activation.publicKeyThumbprint)
        || !activation.token.startsWith("act1.")) {
      throw new Error("invalid Home activation relation");
    }
    leaseIds.add(activation.leaseId);
  }

  for (const checkout of row.checkouts as Record<string, unknown>[]) {
    if (checkout.eventId !== null && !eventIds.has(String(checkout.eventId))) {
      throw new Error("invalid Home checkout event reference");
    }
    if (checkout.activationLeaseId !== null && !leaseIds.has(String(checkout.activationLeaseId))) {
      throw new Error("invalid Home checkout activation reference");
    }
  }

  requireString(row.checksum, "checksum", 64);
  const unsigned = {
    schema: row.schema,
    revision: row.revision,
    accounts: row.accounts,
    sessions: row.sessions,
    instances: row.instances,
    checkouts: row.checkouts,
    billingEvents: row.billingEvents,
    activations: row.activations,
    claimChallenges: row.claimChallenges,
    claims: row.claims,
    nativeGrants: row.nativeGrants,
  } as unknown as Omit<OfficialHomeState, "checksum">;
  if (!/^[a-f0-9]{64}$/.test(row.checksum) || checksumOf(unsigned) !== row.checksum) {
    throw new Error("Home state checksum mismatch");
  }
  return row as unknown as OfficialHomeState;
}

function loadState(document: unknown): { readonly state: OfficialHomeState; readonly migrated: boolean } {
  if (document && typeof document === "object" && !Array.isArray(document)
      && (document as Record<string, unknown>).schema === HOME_STATE_SCHEMA_V5) {
    return { state: validate(migrateV5(document as Record<string, unknown>)), migrated: true };
  }
  if (document && typeof document === "object" && !Array.isArray(document)
      && (document as Record<string, unknown>).schema === HOME_STATE_SCHEMA_V1) {
    return { state: validate(migrateV1(document as Record<string, unknown>)), migrated: true };
  }
  if (document && typeof document === "object" && !Array.isArray(document)
      && (document as Record<string, unknown>).schema === HOME_STATE_SCHEMA_V2) {
    return { state: validate(migrateV2(document as Record<string, unknown>)), migrated: true };
  }
  if (document && typeof document === "object" && !Array.isArray(document)
      && (document as Record<string, unknown>).schema === HOME_STATE_SCHEMA_V3) {
    return { state: validate(migrateV3(document as Record<string, unknown>)), migrated: true };
  }
  if (document && typeof document === "object" && !Array.isArray(document)
      && (document as Record<string, unknown>).schema === HOME_STATE_SCHEMA_V4) {
    return { state: validate(migrateV4(document as Record<string, unknown>)), migrated: true };
  }
  return { state: validate(document), migrated: false };
}

function ensurePrivateDirectory(directory: string): void {
  if (!isAbsolute(directory) || directory === "/") {
    throw new Error("OC_HOME_STATE_DIR must be an absolute private directory");
  }
  if (!existsSync(directory)) mkdirSync(directory, { recursive: true, mode: 0o700 });
  const info = lstatSync(directory);
  if (!info.isDirectory() || info.isSymbolicLink()
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o700)) {
    throw new Error("OC_HOME_STATE_DIR must be a real mode-0700 directory");
  }
}

function ensurePrivateFile(path: string): void {
  const info = lstatSync(path);
  if (!info.isFile() || info.isSymbolicLink()
      || (process.platform !== "win32" && (info.mode & 0o777) !== 0o600)) {
    throw new Error("Home state must be a real mode-0600 file");
  }
}

export class FileHomeRepository implements HomeRepository {
  readonly path: string;
  private state: OfficialHomeState;

  constructor(directory: string) {
    ensurePrivateDirectory(directory);
    this.path = join(directory, "home-state.json");
    if (!existsSync(this.path)) this.write(initialState());
    ensurePrivateFile(this.path);
    const loaded = loadState(JSON.parse(readFileSync(this.path, "utf8")) as unknown);
    this.state = loaded.state;
    if (loaded.migrated) this.write(this.state);
  }

  read(): OfficialHomeState {
    return structuredClone(this.state);
  }

  update<Result>(mutation: (state: MutableOfficialHomeState) => Result): Result {
    const unsigned = structuredClone(this.state) as unknown as { checksum?: string };
    delete unsigned.checksum;
    const draft = unsigned as unknown as MutableOfficialHomeState;
    const result = mutation(draft);
    draft.revision += 1;
    const next = validate(withChecksum(draft));
    this.write(next);
    this.state = next;
    return result;
  }

  restoreIntoEmpty(state: OfficialHomeState): void {
    const material = [
      this.state.accounts, this.state.sessions, this.state.instances, this.state.checkouts,
      this.state.billingEvents, this.state.activations, this.state.claimChallenges, this.state.claims,
      this.state.nativeGrants,
    ];
    if (this.state.revision !== 0 || material.some((items) => items.length > 0)) {
      throw new Error("Home restore target must be a new empty state directory");
    }
    const restored = validate(structuredClone(state));
    if (restored.sessions.length !== 0 || restored.nativeGrants.length !== 0) {
      throw new Error("Home restore cannot reinstate browser sessions");
    }
    this.write(restored);
    this.state = restored;
  }

  private write(state: OfficialHomeState): void {
    const directoryPath = dirname(this.path);
    const temporary = join(directoryPath, `.home-state-${process.pid}-${randomBytes(8).toString("hex")}`);
    let descriptor: number | null = null;
    try {
      descriptor = openSync(temporary, constants.O_CREAT | constants.O_EXCL | constants.O_WRONLY, 0o600);
      const bytes = Buffer.from(`${JSON.stringify(state, null, 2)}\n`, "utf8");
      let offset = 0;
      while (offset < bytes.length) {
        offset += writeSync(descriptor, bytes, offset, bytes.length - offset);
      }
      fsyncSync(descriptor);
      closeSync(descriptor);
      descriptor = null;
      renameSync(temporary, this.path);
      if (process.platform !== "win32") {
        const directory = openSync(directoryPath, constants.O_RDONLY);
        try { fsyncSync(directory); } finally { closeSync(directory); }
      }
    } finally {
      if (descriptor !== null) closeSync(descriptor);
      if (existsSync(temporary)) unlinkSync(temporary);
    }
    ensurePrivateFile(this.path);
    if (statSync(this.path).size > 16 * 1024 * 1024) {
      throw new Error("Home state exceeds bounded size");
    }
  }
}

export { checksumOf, validate as validateHomeState, loadState as loadHomeState };
