/**
 * One-time official Home -> private Instance identity handoff.
 *
 * The official plane signs; the Instance's OC App verifies the token at
 * `<cockpit origin>/v1/auth/callback` and establishes its own session.
 */

import {
  createHash,
  createPrivateKey,
  createPublicKey,
  sign,
  verify,
  type KeyObject,
} from "node:crypto";

import type { VerifiedIdentity } from "../identity-client.js";
import { HomeDomainError } from "./errors.js";
import type { HomeRepository, OfficialAccountRecord } from "./repository.js";

const HANDOFF_SCHEMA = "contextoctopus.identity-handoff/1";
const HANDOFF_AUDIENCE = "contextoctopus.instance.identity-handoff";
const HANDOFF_TTL_MS = 90_000;

export interface IdentityHandoffPayload {
  readonly schema: typeof HANDOFF_SCHEMA;
  readonly audience: typeof HANDOFF_AUDIENCE;
  readonly issuer: string;
  readonly key_id: string;
  readonly account_id: string;
  readonly identity_issuer: string;
  readonly identity_subject: string;
  readonly email: string;
  readonly display_name: string;
  readonly instance_id: string;
  readonly instance_public_key_thumbprint: string;
  readonly callback_origin: string;
  readonly nonce: string;
  readonly issued_at: string;
  readonly expires_at: string;
}

export interface IdentityHandoffExpectation {
  readonly issuer: string;
  readonly instanceId: string;
  readonly instancePublicKeyThumbprint: string;
  readonly callbackOrigin: string;
  readonly nonce: string;
}

function canonical(value: unknown): string {
  if (value === null || typeof value !== "object") return JSON.stringify(value);
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  const entries = Object.entries(value as Record<string, unknown>)
    .sort(([left], [right]) => left.localeCompare(right));
  return `{${entries.map(([key, item]) => `${JSON.stringify(key)}:${canonical(item)}`).join(",")}}`;
}

function assertEd25519(key: KeyObject, label: string): void {
  if (key.asymmetricKeyType !== "ed25519") throw new Error(`${label} must be an Ed25519 key`);
}

function officialOrigin(value: string): string {
  let url: URL;
  try {
    url = new URL(value);
  } catch (error) {
    throw new Error("identity handoff issuer must be an HTTPS origin", { cause: error });
  }
  if (url.protocol !== "https:" || !url.hostname || url.username || url.password
      || url.pathname !== "/" || url.search || url.hash) {
    throw new Error("identity handoff issuer must be an HTTPS origin");
  }
  return url.origin;
}

function isLoopback(hostname: string): boolean {
  return hostname === "localhost" || hostname === "127.0.0.1" || hostname === "[::1]";
}

/**
 * A claim may retain the legacy same-origin `/cockpit` path or a complete
 * user-controlled Cockpit URL. Remote URLs are HTTPS; loopback may use HTTP.
 */
export function normalizeCockpitLocation(value: string): string {
  if (value.startsWith("/") && !value.startsWith("//") && !value.includes("\\")) {
    const relative = new URL(value, "https://official.invalid");
    if (relative.search || relative.hash || relative.pathname !== value) {
      throw new Error("Cockpit location must be a path without query or fragment");
    }
    return relative.pathname.replace(/\/$/, "") || "/";
  }
  let url: URL;
  try {
    url = new URL(value);
  } catch (error) {
    throw new Error("Cockpit location must be a path or URL", { cause: error });
  }
  const allowedProtocol = url.protocol === "https:"
    || (url.protocol === "http:" && isLoopback(url.hostname));
  if (!allowedProtocol || !url.hostname || url.username || url.password || url.search || url.hash) {
    throw new Error("Cockpit URL must be credential-free HTTPS or loopback HTTP");
  }
  const path = url.pathname.replace(/\/$/, "") || "/";
  return `${url.origin}${path}`;
}

export function cockpitCallback(location: string, issuer: string): string {
  const normalized = normalizeCockpitLocation(location);
  const base = new URL(normalized, `${officialOrigin(issuer)}/`);
  return new URL("/v1/auth/callback", base.origin).toString();
}

function parsePayload(encoded: string): IdentityHandoffPayload {
  let parsed: unknown;
  try {
    parsed = JSON.parse(Buffer.from(encoded, "base64url").toString("utf8"));
  } catch (error) {
    throw new Error("identity handoff payload is invalid", { cause: error });
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    throw new Error("identity handoff payload must be an object");
  }
  const row = parsed as Record<string, unknown>;
  const expected = [
    "account_id", "audience", "callback_origin", "display_name", "email",
    "expires_at", "identity_issuer", "identity_subject", "instance_id",
    "instance_public_key_thumbprint", "issued_at", "issuer", "key_id", "nonce", "schema",
  ];
  if (JSON.stringify(Object.keys(row).sort()) !== JSON.stringify(expected)
      || row.schema !== HANDOFF_SCHEMA || row.audience !== HANDOFF_AUDIENCE
      || typeof row.issuer !== "string" || typeof row.key_id !== "string"
      || typeof row.account_id !== "string" || typeof row.identity_issuer !== "string"
      || typeof row.identity_subject !== "string" || typeof row.email !== "string"
      || typeof row.display_name !== "string" || typeof row.instance_id !== "string"
      || typeof row.instance_public_key_thumbprint !== "string"
      || typeof row.callback_origin !== "string" || typeof row.nonce !== "string"
      || typeof row.issued_at !== "string" || typeof row.expires_at !== "string"
      || !/^[a-f0-9]{16,64}$/.test(row.key_id)
      || !/^[a-f0-9]{64}$/.test(row.instance_public_key_thumbprint)
      || !/^[A-Za-z0-9_-]{32,128}$/.test(row.nonce)
      || !Number.isFinite(Date.parse(row.issued_at))
      || !Number.isFinite(Date.parse(row.expires_at))) {
    throw new Error("identity handoff payload has invalid fields");
  }
  if (Buffer.from(canonical(parsed), "utf8").toString("base64url") !== encoded) {
    throw new Error("identity handoff payload is not canonical");
  }
  return parsed as IdentityHandoffPayload;
}

function identityOf(account: OfficialAccountRecord): VerifiedIdentity {
  return {
    issuer: account.issuer,
    subject: account.subject,
    email: account.email,
    display_name: account.displayName,
    sessionId: null,
  };
}

export class IdentityHandoffSigner {
  private readonly privateKey: KeyObject;
  readonly publicKeyPem: string;
  readonly keyId: string;
  readonly issuer: string;

  constructor(
    privateKeyBase64: string,
    issuer: string,
    private readonly clock: () => number = Date.now,
  ) {
    this.issuer = officialOrigin(issuer);
    try {
      this.privateKey = createPrivateKey(Buffer.from(privateKeyBase64, "base64").toString("utf8"));
    } catch (error) {
      throw new Error("identity handoff key must be a base64 PEM key", { cause: error });
    }
    assertEd25519(this.privateKey, "identity handoff signing key");
    const publicKey = createPublicKey(this.privateKey);
    this.publicKeyPem = publicKey.export({ type: "spki", format: "pem" }).toString();
    this.keyId = createHash("sha256")
      .update(publicKey.export({ type: "spki", format: "der" }))
      .digest("hex").slice(0, 24);
  }

  issue(input: {
    readonly account: OfficialAccountRecord;
    readonly instanceId: string;
    readonly instancePublicKeyThumbprint: string;
    readonly cockpitLocation: string;
    readonly nonce: string;
  }): { readonly token: string; readonly callbackUrl: string; readonly expiresAt: string } {
    if (!/^[A-Za-z0-9_-]{32,128}$/.test(input.nonce)
        || !/^[a-f0-9]{64}$/.test(input.instancePublicKeyThumbprint)) {
      throw new HomeDomainError(400, "invalid_identity_handoff", "Identity handoff is invalid.");
    }
    const callback = new URL(cockpitCallback(input.cockpitLocation, this.issuer));
    const now = this.clock();
    const payload: IdentityHandoffPayload = {
      schema: HANDOFF_SCHEMA,
      audience: HANDOFF_AUDIENCE,
      issuer: this.issuer,
      key_id: this.keyId,
      account_id: input.account.id,
      identity_issuer: input.account.issuer,
      identity_subject: input.account.subject,
      email: input.account.email,
      display_name: input.account.displayName,
      instance_id: input.instanceId,
      instance_public_key_thumbprint: input.instancePublicKeyThumbprint,
      callback_origin: callback.origin,
      nonce: input.nonce,
      issued_at: new Date(now).toISOString(),
      expires_at: new Date(now + HANDOFF_TTL_MS).toISOString(),
    };
    const encoded = Buffer.from(canonical(payload), "utf8").toString("base64url");
    const signature = sign(null, Buffer.from(encoded, "ascii"), this.privateKey).toString("base64url");
    return { token: `ih1.${encoded}.${signature}`, callbackUrl: callback.toString(), expiresAt: payload.expires_at };
  }
}

export class OfficialIdentityHandoffService {
  constructor(
    private readonly repository: HomeRepository,
    readonly signer: IdentityHandoffSigner,
  ) {}

  issue(accountId: string, instanceId: string, nonce: string) {
    const state = this.repository.read();
    const account = state.accounts.find((candidate) => candidate.id === accountId);
    const instance = state.instances.find((candidate) => (
      candidate.id === instanceId && candidate.ownerAccountId === accountId
    ));
    if (!account || !instance?.publicKeyThumbprint) {
      throw new HomeDomainError(404, "instance_not_found", "This Instance is not linked to your Account.");
    }
    return this.signer.issue({
      account,
      instanceId: instance.id,
      instancePublicKeyThumbprint: instance.publicKeyThumbprint,
      cockpitLocation: instance.cockpitPath,
      nonce,
    });
  }
}

export function verifyIdentityHandoff(
  token: string,
  publicKeyPem: string,
  expected: IdentityHandoffExpectation,
  clock: () => number = Date.now,
): VerifiedIdentity {
  const parts = token.split(".");
  if (parts.length !== 3 || parts[0] !== "ih1") throw new Error("identity handoff token is invalid");
  const payload = parsePayload(parts[1]!);
  let publicKey: KeyObject;
  try {
    publicKey = createPublicKey(publicKeyPem);
  } catch (error) {
    throw new Error("identity handoff verification key is invalid", { cause: error });
  }
  assertEd25519(publicKey, "identity handoff verification key");
  const keyId = createHash("sha256")
    .update(publicKey.export({ type: "spki", format: "der" }))
    .digest("hex").slice(0, 24);
  if (payload.key_id !== keyId
      || !verify(null, Buffer.from(parts[1]!, "ascii"), publicKey, Buffer.from(parts[2]!, "base64url"))) {
    throw new Error("identity handoff signature is invalid");
  }
  const now = clock();
  if (payload.issuer !== officialOrigin(expected.issuer)
      || payload.instance_id !== expected.instanceId
      || payload.instance_public_key_thumbprint !== expected.instancePublicKeyThumbprint
      || payload.callback_origin !== new URL(expected.callbackOrigin).origin
      || payload.nonce !== expected.nonce
      || Date.parse(payload.issued_at) > now + 30_000
      || Date.parse(payload.expires_at) <= now
      || Date.parse(payload.expires_at) - Date.parse(payload.issued_at) !== HANDOFF_TTL_MS) {
    throw new Error("identity handoff binding is invalid");
  }
  return identityOf({
    id: payload.account_id,
    issuer: payload.identity_issuer,
    subject: payload.identity_subject,
    email: payload.email,
    displayName: payload.display_name,
    createdAt: payload.issued_at,
    updatedAt: payload.issued_at,
  });
}

export { HANDOFF_AUDIENCE, HANDOFF_SCHEMA };
