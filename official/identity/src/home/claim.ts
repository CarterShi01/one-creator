import {
  createHash,
  createHmac,
  createPublicKey,
  randomBytes,
  timingSafeEqual,
  verify as verifySignature,
} from "node:crypto";
import type { HomeClaimPreview, HomePlacement } from "../../contract/home.js";
import { DEFAULT_COMPONENTS } from "./catalog.js";
import { publicKeyThumbprint } from "./activation.js";
import { HomeDomainError } from "./errors.js";
import { normalizeCockpitLocation } from "./handoff.js";
import type { HomeRepository, OfficialClaimRecord } from "./repository.js";

const CHALLENGE_TTL_MS = 5 * 60 * 1_000;
const CLAIM_TTL_MS = 15 * 60 * 1_000;
const EXCHANGE_CLOCK_SKEW_MS = 5 * 60 * 1_000;
const CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ";

function sha256(value: string): string {
  return createHash("sha256").update(value, "utf8").digest("hex");
}

function sameDigest(left: string, right: string): boolean {
  const leftBytes = Buffer.from(left, "hex");
  const rightBytes = Buffer.from(right, "hex");
  return leftBytes.length === rightBytes.length && timingSafeEqual(leftBytes, rightBytes);
}

function timestamp(clock: () => number): string {
  return new Date(clock()).toISOString();
}

function validInstanceId(value: string): boolean {
  return /^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(value);
}

function normalizeHumanCode(value: string): string {
  const normalized = value.toUpperCase().replace(/[\s-]/g, "");
  if (normalized.length !== 8 || ![...normalized].every((item) => CODE_ALPHABET.includes(item))) {
    throw new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
  }
  return normalized;
}

function humanCode(random: (size: number) => Buffer): string {
  const bytes = random(8);
  const raw = [...bytes].map((byte) => CODE_ALPHABET[byte % CODE_ALPHABET.length]).join("");
  return `${raw.slice(0, 4)}-${raw.slice(4)}`;
}

function publicKey(publicKeyPem: string) {
  const key = createPublicKey(publicKeyPem);
  if (key.asymmetricKeyType !== "ed25519") throw new Error("Instance public key must be Ed25519");
  return key;
}

export function registrationProofMessage(input: {
  readonly challengeId: string;
  readonly nonce: string;
  readonly instanceId: string;
  readonly publicKeyThumbprint: string;
  readonly expiresAt: string;
  readonly instanceName: string;
  readonly placement: HomePlacement;
  readonly version: string | null;
  readonly cockpitLocation: string;
}): string {
  return [
    "contextoctopus.instance-registration/2",
    input.challengeId,
    input.nonce,
    input.instanceId,
    input.publicKeyThumbprint,
    input.expiresAt,
    input.instanceName,
    input.placement,
    input.version ?? "",
    input.cockpitLocation,
  ].join("\n");
}

export function exchangeProofMessage(input: {
  readonly claimId: string;
  readonly secretDigest: string;
  readonly requestNonce: string;
  readonly requestedAt: string;
}): string {
  return [
    "contextoctopus.instance-claim-exchange/1",
    input.claimId,
    input.secretDigest,
    input.requestNonce,
    input.requestedAt,
  ].join("\n");
}

export interface RegistrationChallengeView {
  readonly challenge_id: string;
  readonly nonce: string;
  readonly instance_id: string;
  readonly public_key_thumbprint: string;
  readonly expires_at: string;
}

export interface RegisteredClaimView {
  readonly claim_id: string;
  readonly claim_secret: string;
  readonly human_code: string;
  readonly claim_path: string;
  readonly expires_at: string;
}

export type ClaimExchangeView = {
  readonly state: "pending";
  readonly retry_after_seconds: number;
} | {
  readonly state: "claimed";
  readonly instance_id: string;
  readonly plan_id: "free";
  readonly account: {
    readonly owner_id: string;
    readonly email: string;
    readonly display_name: string;
    readonly issuer: string;
    readonly subject: string;
  };
};

export class InstanceClaimService {
  private readonly codeHashSecret: Buffer;

  constructor(
    private readonly repository: HomeRepository,
    codeHashSecretBase64: string,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {
    this.codeHashSecret = Buffer.from(codeHashSecretBase64, "base64");
    if (this.codeHashSecret.length < 32) {
      throw new Error("OC_HOME_CLAIM_HASH_SECRET_B64 must decode to at least 32 bytes");
    }
  }

  private codeDigest(code: string): string {
    return createHmac("sha256", this.codeHashSecret).update(code, "ascii").digest("hex");
  }

  challenge(instanceId: string, publicKeyPem: string): RegistrationChallengeView {
    if (!validInstanceId(instanceId) || publicKeyPem.length > 2_048) {
      throw new HomeDomainError(400, "invalid_instance_identity", "Instance identity is invalid.");
    }
    let thumbprint: string;
    try {
      thumbprint = publicKeyThumbprint(publicKeyPem);
    } catch {
      throw new HomeDomainError(400, "invalid_instance_key", "Instance public key must be Ed25519 PEM.");
    }
    const nonce = this.random(32).toString("base64url");
    const now = this.clock();
    const challenge = {
      id: `chl_${this.random(18).toString("base64url")}`,
      instanceId,
      publicKeyPem,
      publicKeyThumbprint: thumbprint,
      nonceDigest: sha256(nonce),
      createdAt: new Date(now).toISOString(),
      expiresAt: new Date(now + CHALLENGE_TTL_MS).toISOString(),
      consumedAt: null,
    };
    this.repository.update((state) => {
      if (state.instances.some((item) => item.id === instanceId)) {
        throw new HomeDomainError(409, "instance_already_claimed", "This Instance is already linked.");
      }
      state.claims = state.claims.filter((item) => (
        item.state === "accepted" || Date.parse(item.expiresAt) > now
      ));
      const referenced = new Set(state.claims.map((item) => item.challengeId));
      state.claimChallenges = state.claimChallenges.filter((item) => (
        Date.parse(item.expiresAt) > now || referenced.has(item.id)
      ));
      const activeForKey = state.claimChallenges.filter((item) => (
        item.publicKeyThumbprint === thumbprint && item.consumedAt === null && Date.parse(item.expiresAt) > now
      ));
      if (activeForKey.length >= 3 || state.claimChallenges.length >= 256) {
        throw new HomeDomainError(429, "claim_rate_limited", "Wait before requesting another claim.");
      }
      state.claimChallenges.push(challenge);
    });
    return {
      challenge_id: challenge.id,
      nonce,
      instance_id: instanceId,
      public_key_thumbprint: thumbprint,
      expires_at: challenge.expiresAt,
    };
  }

  register(input: {
    readonly challengeId: string;
    readonly nonce: string;
    readonly instanceId: string;
    readonly instanceName: string;
    readonly placement: HomePlacement;
    readonly version: string | null;
    readonly cockpitPath: string;
    readonly proof: string;
  }): RegisteredClaimView {
    const name = input.instanceName.trim();
    let cockpitLocation: string;
    try {
      cockpitLocation = normalizeCockpitLocation(input.cockpitPath);
    } catch {
      throw new HomeDomainError(400, "invalid_instance_metadata", "Instance metadata is invalid.");
    }
    if (!validInstanceId(input.instanceId) || !name || name.length > 80
        || !new Set<HomePlacement>(["local", "recommended_cloud", "existing_server"]).has(input.placement)
        || (input.version !== null && (!input.version || input.version.length > 64))
        || cockpitLocation.length > 512) {
      throw new HomeDomainError(400, "invalid_instance_metadata", "Instance metadata is invalid.");
    }
    const now = this.clock();
    const code = humanCode(this.random);
    const secret = `claim1.${this.random(32).toString("base64url")}`;
    const claim = this.repository.update((state): OfficialClaimRecord => {
      const challengeIndex = state.claimChallenges.findIndex((item) => item.id === input.challengeId);
      if (challengeIndex < 0) throw new HomeDomainError(404, "challenge_not_found", "Registration challenge is unavailable.");
      const challenge = state.claimChallenges[challengeIndex]!;
      if (challenge.consumedAt !== null || Date.parse(challenge.expiresAt) <= now
          || challenge.instanceId !== input.instanceId || !sameDigest(challenge.nonceDigest, sha256(input.nonce))) {
        throw new HomeDomainError(409, "challenge_invalid", "Registration challenge is expired or already used.");
      }
      const message = registrationProofMessage({
        challengeId: challenge.id,
        nonce: input.nonce,
        instanceId: challenge.instanceId,
        publicKeyThumbprint: challenge.publicKeyThumbprint,
        expiresAt: challenge.expiresAt,
        instanceName: name,
        placement: input.placement,
        version: input.version,
        cockpitLocation,
      });
      let validProof = false;
      try {
        validProof = verifySignature(
          null,
          Buffer.from(message, "utf8"),
          publicKey(challenge.publicKeyPem),
          Buffer.from(input.proof, "base64url"),
        );
      } catch {
        validProof = false;
      }
      if (!validProof) throw new HomeDomainError(403, "proof_invalid", "Instance proof of possession is invalid.");
      if (state.instances.some((item) => item.id === input.instanceId)) {
        throw new HomeDomainError(409, "instance_already_claimed", "This Instance is already linked.");
      }
      state.claimChallenges[challengeIndex] = { ...challenge, consumedAt: timestamp(this.clock) };
      state.claims = state.claims.map((item) => (
        item.instanceId === input.instanceId && item.state === "pending"
          ? { ...item, state: "expired" as const }
          : item
      ));
      const record: OfficialClaimRecord = {
        id: `clm_${this.random(18).toString("base64url")}`,
        challengeId: challenge.id,
        instanceId: input.instanceId,
        instanceName: name,
        placement: input.placement,
        version: input.version,
        cockpitPath: cockpitLocation,
        publicKeyPem: challenge.publicKeyPem,
        publicKeyThumbprint: challenge.publicKeyThumbprint,
        humanCodeDigest: this.codeDigest(normalizeHumanCode(code)),
        secretDigest: sha256(secret),
        state: "pending",
        ownerAccountId: null,
        attempts: 0,
        exchangeNonceDigests: [],
        createdAt: timestamp(this.clock),
        expiresAt: new Date(now + CLAIM_TTL_MS).toISOString(),
        acceptedAt: null,
        exchangedAt: null,
      };
      state.claims.push(record);
      return record;
    });
    return {
      claim_id: claim.id,
      claim_secret: secret,
      human_code: code,
      claim_path: `/account#claim=${encodeURIComponent(code)}`,
      expires_at: claim.expiresAt,
    };
  }

  preview(codeInput: string): HomeClaimPreview {
    const codeDigest = this.codeDigest(normalizeHumanCode(codeInput));
    const state = this.repository.read();
    const claim = state.claims.find((item) => item.humanCodeDigest === codeDigest);
    if (!claim || claim.state === "expired" || Date.parse(claim.expiresAt) <= this.clock()) {
      throw new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
    }
    return this.claimView(claim);
  }

  accept(accountId: string, codeInput: string): HomeClaimPreview {
    const codeDigest = this.codeDigest(normalizeHumanCode(codeInput));
    const now = this.clock();
    const result = this.repository.update((state): HomeClaimPreview | HomeDomainError => {
      const index = state.claims.findIndex((item) => item.humanCodeDigest === codeDigest);
      if (index < 0) return new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
      const claim = state.claims[index]!;
      if (claim.state === "expired" || Date.parse(claim.expiresAt) <= now || claim.attempts >= 20) {
        state.claims[index] = { ...claim, state: "expired", attempts: Math.min(20, claim.attempts + 1) };
        return new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
      }
      if (!state.accounts.some((item) => item.id === accountId)) {
        return new HomeDomainError(404, "account_not_found", "Official Account is unavailable.");
      }
      if (claim.state === "accepted") {
        return claim.ownerAccountId === accountId
          ? this.claimView(claim)
          : new HomeDomainError(409, "claim_already_used", "This claim is no longer available.");
      }
      const existing = state.instances.find((item) => item.id === claim.instanceId);
      if (existing) return new HomeDomainError(409, "instance_already_claimed", "This Instance is already linked.");
      const acceptedAt = timestamp(this.clock);
      const hasPrimary = state.instances.some((item) => item.ownerAccountId === accountId && item.primary);
      state.instances.push({
        id: claim.instanceId,
        ownerAccountId: accountId,
        name: claim.instanceName,
        placement: claim.placement,
        status: "ready",
        statusReason: "claimed",
        cockpitPath: claim.cockpitPath,
        version: claim.version,
        lastSeenAt: acceptedAt,
        planId: "free",
        activationStatus: "free",
        publicKeyPem: claim.publicKeyPem,
        publicKeyThumbprint: claim.publicKeyThumbprint,
        enabledComponents: DEFAULT_COMPONENTS,
        componentsRevision: 1,
        activationRequestDigests: [],
        primary: !hasPrimary,
        createdAt: acceptedAt,
        updatedAt: acceptedAt,
      });
      const accepted: OfficialClaimRecord = {
        ...claim,
        state: "accepted",
        ownerAccountId: accountId,
        attempts: claim.attempts + 1,
        acceptedAt,
      };
      state.claims[index] = accepted;
      return this.claimView(accepted);
    });
    if (result instanceof HomeDomainError) throw result;
    return result;
  }

  exchange(input: {
    readonly claimId: string;
    readonly claimSecret: string;
    readonly requestNonce: string;
    readonly requestedAt: string;
    readonly proof: string;
  }): ClaimExchangeView {
    if (!input.claimSecret.startsWith("claim1.") || input.claimSecret.length > 128
        || input.requestNonce.length < 16 || input.requestNonce.length > 128
        || !Number.isFinite(Date.parse(input.requestedAt))
        || Math.abs(this.clock() - Date.parse(input.requestedAt)) > EXCHANGE_CLOCK_SKEW_MS) {
      throw new HomeDomainError(400, "invalid_exchange", "Claim exchange request is invalid.");
    }
    const secretDigest = sha256(input.claimSecret);
    const nonceDigest = sha256(input.requestNonce);
    const message = exchangeProofMessage({
      claimId: input.claimId,
      secretDigest,
      requestNonce: input.requestNonce,
      requestedAt: input.requestedAt,
    });
    const result = this.repository.update((state): ClaimExchangeView | HomeDomainError => {
      const index = state.claims.findIndex((item) => item.id === input.claimId);
      if (index < 0) return new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
      const claim = state.claims[index]!;
      let validProof = false;
      try {
        validProof = sameDigest(claim.secretDigest, secretDigest) && verifySignature(
          null,
          Buffer.from(message, "utf8"),
          publicKey(claim.publicKeyPem),
          Buffer.from(input.proof, "base64url"),
        );
      } catch {
        validProof = false;
      }
      if (!validProof) return new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
      if (claim.exchangeNonceDigests.includes(nonceDigest)) {
        return new HomeDomainError(409, "exchange_replayed", "Claim exchange request was already used.");
      }
      if (claim.state === "expired" || Date.parse(claim.expiresAt) <= this.clock()) {
        state.claims[index] = { ...claim, state: "expired" };
        return new HomeDomainError(404, "claim_not_found", "Claim was not found or is no longer available.");
      }
      const exchangedAt = claim.state === "accepted" ? timestamp(this.clock) : claim.exchangedAt;
      state.claims[index] = {
        ...claim,
        exchangeNonceDigests: [...claim.exchangeNonceDigests.slice(-15), nonceDigest],
        exchangedAt,
      };
      if (claim.state === "pending") return { state: "pending", retry_after_seconds: 2 };
      const account = state.accounts.find((item) => item.id === claim.ownerAccountId);
      if (!account) return new HomeDomainError(404, "account_not_found", "Official Account is unavailable.");
      return {
        state: "claimed",
        instance_id: claim.instanceId,
        plan_id: "free",
        account: {
          owner_id: `owner-${sha256(account.id).slice(0, 12)}`,
          email: account.email,
          display_name: account.displayName,
          issuer: account.issuer,
          subject: account.subject,
        },
      };
    });
    if (result instanceof HomeDomainError) throw result;
    return result;
  }

  private claimView(claim: OfficialClaimRecord): HomeClaimPreview {
    return {
      claim_id: claim.id,
      instance_id: claim.instanceId,
      instance_name: claim.instanceName,
      placement: claim.placement,
      version: claim.version,
      // The address the Instance itself signed at registration; shown so the
      // person can recognise which OC they are about to own.
      cockpit_location: claim.cockpitPath,
      key_fingerprint: claim.publicKeyThumbprint,
      expires_at: claim.expiresAt,
      state: claim.state === "accepted" ? "claimed" : "pending",
    };
  }
}
