import {
  createHash,
  createPrivateKey,
  createPublicKey,
  randomBytes,
  sign,
  verify,
  type KeyObject,
} from "node:crypto";
import type { HomeMachineActivationView, HomePlanId } from "../../../contract/home.js";
import { CATALOG_VERSION, capabilitiesFor } from "./catalog.js";
import { HomeDomainError } from "./errors.js";
import type { HomeRepository } from "./repository.js";

const ACTIVATION_SCHEMA = "contextoctopus.activation/1";
const ACTIVATION_AUDIENCE = "contextoctopus.instance.activation";
const LEASE_TTL_MS = 7 * 24 * 60 * 60 * 1_000;
const OFFLINE_GRACE_MS = 14 * 24 * 60 * 60 * 1_000;
const LEASE_RENEWAL_WINDOW_MS = 24 * 60 * 60 * 1_000;
const ACTIVATION_REQUEST_CLOCK_SKEW_MS = 5 * 60 * 1_000;

export interface ActivationPayload {
  readonly schema: typeof ACTIVATION_SCHEMA;
  readonly audience: typeof ACTIVATION_AUDIENCE;
  readonly issuer: string;
  readonly lease_id: string;
  readonly key_id: string;
  readonly account_id: string;
  readonly instance_id: string;
  readonly public_key_thumbprint: string;
  readonly plan_id: HomePlanId;
  readonly catalog_version: number;
  readonly capabilities: readonly string[];
  readonly issued_at: string;
  readonly not_before: string;
  readonly expires_at: string;
  readonly offline_grace_until: string;
}

export interface IssuedActivation {
  readonly payload: ActivationPayload;
  readonly token: string;
}

export interface ActivationExpectation {
  readonly issuer: string;
  readonly accountId: string;
  readonly instanceId: string;
  readonly publicKeyThumbprint: string;
  readonly catalogVersion: number;
}

export interface VerifiedActivation {
  readonly payload: ActivationPayload;
  readonly state: "active" | "offline_grace";
}

export function activationRequestProofMessage(input: {
  readonly instanceId: string;
  readonly publicKeyThumbprint: string;
  readonly requestNonce: string;
  readonly requestedAt: string;
}): string {
  return [
    "contextoctopus.instance-activation-request/1",
    input.instanceId,
    input.publicKeyThumbprint,
    input.requestNonce,
    input.requestedAt,
  ].join("\n");
}

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

function iso(milliseconds: number): string {
  return new Date(milliseconds).toISOString();
}

function assertEd25519(key: KeyObject, label: string): void {
  if (key.asymmetricKeyType !== "ed25519") throw new Error(`${label} must be an Ed25519 key`);
}

export function publicKeyThumbprint(publicKeyPem: string): string {
  let key: KeyObject;
  try {
    key = createPublicKey(publicKeyPem);
  } catch (error) {
    throw new Error("Instance public key must be a valid PEM key", { cause: error });
  }
  assertEd25519(key, "Instance public key");
  const der = key.export({ type: "spki", format: "der" });
  return createHash("sha256").update(der).digest("hex");
}

function parsePayload(encoded: string): ActivationPayload {
  let parsed: unknown;
  try {
    parsed = JSON.parse(Buffer.from(encoded, "base64url").toString("utf8"));
  } catch (error) {
    throw new Error("activation payload is not valid JSON", { cause: error });
  }
  if (parsed == null || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("activation payload must be an object");
  }
  const row = parsed as Record<string, unknown>;
  const expectedKeys = [
    "account_id", "audience", "capabilities", "catalog_version", "expires_at",
    "instance_id", "issued_at", "issuer", "key_id", "lease_id", "not_before",
    "offline_grace_until", "plan_id", "public_key_thumbprint", "schema",
  ];
  if (JSON.stringify(Object.keys(row).sort()) !== JSON.stringify(expectedKeys)
      || row.schema !== ACTIVATION_SCHEMA || row.audience !== ACTIVATION_AUDIENCE
      || typeof row.issuer !== "string" || !row.issuer.startsWith("https://")
      || typeof row.lease_id !== "string" || !/^lease_[A-Za-z0-9_-]{8,}$/.test(row.lease_id)
      || typeof row.key_id !== "string" || !/^[a-f0-9]{16,64}$/.test(row.key_id)
      || typeof row.account_id !== "string" || !row.account_id
      || typeof row.instance_id !== "string" || !row.instance_id
      || typeof row.public_key_thumbprint !== "string" || !/^[a-f0-9]{64}$/.test(row.public_key_thumbprint)
      || (row.plan_id !== "personal_pro" && row.plan_id !== "enterprise")
      || !Number.isSafeInteger(row.catalog_version) || Number(row.catalog_version) < 1
      || !Array.isArray(row.capabilities)
      || !row.capabilities.every((item) => typeof item === "string" && item.length <= 128)
      || new Set(row.capabilities).size !== row.capabilities.length
      || ![row.issued_at, row.not_before, row.expires_at, row.offline_grace_until]
        .every((item) => typeof item === "string" && Number.isFinite(Date.parse(item)))) {
    throw new Error("activation payload has invalid fields");
  }
  if (Buffer.from(canonical(parsed), "utf8").toString("base64url") !== encoded) {
    throw new Error("activation payload is not canonical");
  }
  const issuedAt = Date.parse(String(row.issued_at));
  const notBefore = Date.parse(String(row.not_before));
  const expiresAt = Date.parse(String(row.expires_at));
  const offlineGraceUntil = Date.parse(String(row.offline_grace_until));
  if (notBefore > issuedAt || issuedAt >= expiresAt || expiresAt >= offlineGraceUntil) {
    throw new Error("activation time window is invalid");
  }
  return parsed as ActivationPayload;
}

export class ActivationSigner {
  private readonly privateKey: KeyObject;
  readonly publicKeyPem: string;
  readonly keyId: string;

  constructor(
    privateKeyBase64: string,
    readonly issuer: string,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {
    if (!issuer.startsWith("https://") || issuer.length > 512) {
      throw new Error("OC_HOME_ACTIVATION_ISSUER must be an HTTPS origin");
    }
    try {
      this.privateKey = createPrivateKey(Buffer.from(privateKeyBase64, "base64").toString("utf8"));
    } catch (error) {
      throw new Error(
        "OC_HOME_ACTIVATION_SIGNING_PRIVATE_KEY_B64 must contain a valid base64 PEM key",
        { cause: error },
      );
    }
    assertEd25519(this.privateKey, "activation signing key");
    const publicKey = createPublicKey(this.privateKey);
    this.publicKeyPem = publicKey.export({ type: "spki", format: "pem" }).toString();
    this.keyId = createHash("sha256")
      .update(publicKey.export({ type: "spki", format: "der" }))
      .digest("hex").slice(0, 24);
  }

  issue(input: {
    readonly accountId: string;
    readonly instanceId: string;
    readonly publicKeyThumbprint: string;
    readonly planId: Exclude<HomePlanId, "free">;
    readonly catalogVersion: number;
    readonly capabilities: readonly string[];
  }): IssuedActivation {
    if (!/^[a-f0-9]{64}$/.test(input.publicKeyThumbprint)
        || !Number.isSafeInteger(input.catalogVersion) || input.catalogVersion < 1
        || !input.accountId || !input.instanceId) {
      throw new Error("invalid activation binding");
    }
    const now = this.clock();
    const payload: ActivationPayload = {
      schema: ACTIVATION_SCHEMA,
      audience: ACTIVATION_AUDIENCE,
      issuer: this.issuer,
      lease_id: `lease_${this.random(18).toString("base64url")}`,
      key_id: this.keyId,
      account_id: input.accountId,
      instance_id: input.instanceId,
      public_key_thumbprint: input.publicKeyThumbprint,
      plan_id: input.planId,
      catalog_version: input.catalogVersion,
      capabilities: [...input.capabilities],
      issued_at: iso(now),
      not_before: iso(now - 30_000),
      expires_at: iso(now + LEASE_TTL_MS),
      offline_grace_until: iso(now + LEASE_TTL_MS + OFFLINE_GRACE_MS),
    };
    const encoded = Buffer.from(canonical(payload), "utf8").toString("base64url");
    const signature = sign(null, Buffer.from(encoded, "ascii"), this.privateKey).toString("base64url");
    return { payload, token: `act1.${encoded}.${signature}` };
  }
}

export class InstanceActivationExchange {
  constructor(
    private readonly repository: HomeRepository,
    private readonly signer: ActivationSigner,
    private readonly clock: () => number = Date.now,
  ) {}

  refresh(input: {
    readonly instanceId: string;
    readonly requestNonce: string;
    readonly requestedAt: string;
    readonly proof: string;
  }): HomeMachineActivationView {
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(input.instanceId)
        || !/^[A-Za-z0-9_-]{16,128}$/.test(input.requestNonce)
        || !Number.isFinite(Date.parse(input.requestedAt))
        || Math.abs(this.clock() - Date.parse(input.requestedAt)) > ACTIVATION_REQUEST_CLOCK_SKEW_MS
        || !/^[A-Za-z0-9_-]{64,128}$/.test(input.proof)) {
      throw new HomeDomainError(400, "invalid_activation_request", "Instance activation request is invalid.");
    }
    const nonceDigest = createHash("sha256").update(input.requestNonce, "utf8").digest("hex");
    const refreshedAt = iso(this.clock());
    return this.repository.update((state) => {
      const instanceIndex = state.instances.findIndex((candidate) => candidate.id === input.instanceId);
      const instance = state.instances[instanceIndex];
      if (!instance?.publicKeyPem || !instance.publicKeyThumbprint) {
        throw new HomeDomainError(404, "instance_not_found", "Instance activation is unavailable.");
      }
      if (instance.activationRequestDigests.includes(nonceDigest)) {
        throw new HomeDomainError(409, "activation_request_replayed", "Instance activation request was already used.");
      }
      let validProof = false;
      try {
        validProof = verify(
          null,
          Buffer.from(activationRequestProofMessage({
            instanceId: instance.id,
            publicKeyThumbprint: instance.publicKeyThumbprint,
            requestNonce: input.requestNonce,
            requestedAt: input.requestedAt,
          }), "utf8"),
          createPublicKey(instance.publicKeyPem),
          Buffer.from(input.proof, "base64url"),
        );
      } catch {
        validProof = false;
      }
      if (!validProof) {
        throw new HomeDomainError(404, "instance_not_found", "Instance activation is unavailable.");
      }
      state.instances[instanceIndex] = {
        ...instance,
        activationRequestDigests: [...instance.activationRequestDigests.slice(-15), nonceDigest],
        status: "ready",
        statusReason: "healthy",
        lastSeenAt: refreshedAt,
        updatedAt: refreshedAt,
      };
      let activationToken: string | null = null;
      if (instance.planId !== "free") {
        let activation = [...state.activations]
          .filter((candidate) => candidate.instanceId === instance.id
            && candidate.accountId === instance.ownerAccountId
            && candidate.planId === instance.planId
            && candidate.catalogVersion === CATALOG_VERSION
            && candidate.keyId === this.signer.keyId
            && candidate.publicKeyThumbprint === instance.publicKeyThumbprint
            && Date.parse(candidate.notBefore) <= this.clock()
            && Date.parse(candidate.expiresAt) > this.clock() + LEASE_RENEWAL_WINDOW_MS)
          .sort((left, right) => Date.parse(right.issuedAt) - Date.parse(left.issuedAt))[0];
        if (!activation) {
          const issued = this.signer.issue({
            accountId: instance.ownerAccountId,
            instanceId: instance.id,
            publicKeyThumbprint: instance.publicKeyThumbprint,
            planId: instance.planId,
            catalogVersion: CATALOG_VERSION,
            capabilities: capabilitiesFor(instance.planId),
          });
          activation = {
            leaseId: issued.payload.lease_id,
            accountId: instance.ownerAccountId,
            instanceId: instance.id,
            planId: instance.planId,
            catalogVersion: CATALOG_VERSION,
            keyId: issued.payload.key_id,
            publicKeyThumbprint: instance.publicKeyThumbprint,
            token: issued.token,
            issuedAt: issued.payload.issued_at,
            notBefore: issued.payload.not_before,
            expiresAt: issued.payload.expires_at,
            offlineGraceUntil: issued.payload.offline_grace_until,
          };
          const referencedLeases = new Set(state.checkouts
            .map((checkout) => checkout.activationLeaseId)
            .filter((leaseId): leaseId is string => leaseId !== null));
          state.activations = [
            ...state.activations.filter((candidate) => (
              candidate.instanceId !== instance.id || referencedLeases.has(candidate.leaseId)
            )),
            activation,
          ];
        }
        state.instances[instanceIndex] = {
          ...state.instances[instanceIndex]!,
          activationStatus: "ready",
        };
        activationToken = activation.token;
      }
      return {
        schema: "contextoctopus.instance-activation/1",
        instance_id: instance.id,
        plan_id: instance.planId,
        catalog_version: CATALOG_VERSION,
        activation_token: activationToken,
        verification_keys: [{ key_id: this.signer.keyId, public_key_pem: this.signer.publicKeyPem }],
        refreshed_at: refreshedAt,
      };
    });
  }
}

export function verifyActivation(
  token: string,
  signingPublicKeyPem: string,
  expected: ActivationExpectation,
  now = Date.now(),
): VerifiedActivation {
  const parts = token.split(".");
  if (parts.length !== 3 || parts[0] !== "act1" || !parts[1] || !parts[2]) {
    throw new Error("invalid activation token format");
  }
  if (!/^[A-Za-z0-9_-]+$/.test(parts[2])
      || Buffer.from(parts[2], "base64url").toString("base64url") !== parts[2]) {
    throw new Error("activation signature encoding is invalid");
  }
  let publicKey: KeyObject;
  try {
    publicKey = createPublicKey(signingPublicKeyPem);
  } catch (error) {
    throw new Error("invalid activation verification key", { cause: error });
  }
  assertEd25519(publicKey, "activation verification key");
  if (!verify(null, Buffer.from(parts[1], "ascii"), publicKey, Buffer.from(parts[2], "base64url"))) {
    throw new Error("activation signature is invalid");
  }
  const payload = parsePayload(parts[1]);
  if (payload.issuer !== expected.issuer || payload.account_id !== expected.accountId
      || payload.instance_id !== expected.instanceId
      || payload.public_key_thumbprint !== expected.publicKeyThumbprint
      || payload.catalog_version !== expected.catalogVersion) {
    throw new Error("activation binding does not match this Instance");
  }
  if (payload.key_id !== createHash("sha256")
    .update(publicKey.export({ type: "spki", format: "der" })).digest("hex").slice(0, 24)) {
    throw new Error("activation key id does not match the verification key");
  }
  if (now < Date.parse(payload.not_before)) throw new Error("activation is not valid yet");
  if (now > Date.parse(payload.offline_grace_until)) throw new Error("activation has expired");
  return {
    payload,
    state: now > Date.parse(payload.expires_at) ? "offline_grace" : "active",
  };
}

