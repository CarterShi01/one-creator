import { createHash, createPublicKey, verify } from "node:crypto";
import type { IncomingHttpHeaders } from "node:http";
import type { HomeAccountView } from "../../contract/home.js";
import { SHARING_LIMITS, SHARING_REQUEST_SCHEMA } from "../../contract/sharing.js";
import type { HomeRepository } from "../home/repository.js";
import { SharingError } from "./errors.js";
import { SHARING_NONCES_MAX, type SharingRepository } from "./repository.js";

export interface SharingPrincipal {
  readonly account: HomeAccountView;
  readonly instanceId: string | null;
}

const SIGNED_HEADERS = [
  "x-oc-instance-id", "x-oc-timestamp", "x-oc-nonce", "x-oc-signature",
] as const;

function invalidSignature(): SharingError {
  return new SharingError(
    401, "invalid_instance_signature", "A valid, active owned Instance signature is required.",
  );
}

function header(headers: IncomingHttpHeaders, name: string): string {
  const value = headers[name];
  if (typeof value !== "string") throw invalidSignature();
  return value;
}

function base64url(value: string, min: number, max: number): Buffer {
  if (value.length > Math.ceil(max * 4 / 3) || !/^[A-Za-z0-9_-]+$/.test(value)) {
    throw invalidSignature();
  }
  const bytes = Buffer.from(value, "base64url");
  if (bytes.length < min || bytes.length > max || bytes.toString("base64url") !== value) {
    throw invalidSignature();
  }
  return bytes;
}

export function hasSharingSignature(headers: IncomingHttpHeaders): boolean {
  return SIGNED_HEADERS.some((name) => headers[name] !== undefined);
}

export function sharingRequestMessage(
  method: string,
  pathnameAndSearch: string,
  timestamp: string,
  nonce: string,
  rawBody: Buffer,
): Buffer {
  return Buffer.from([
    SHARING_REQUEST_SCHEMA,
    method,
    pathnameAndSearch,
    timestamp,
    nonce,
    createHash("sha256").update(rawBody).digest("hex"),
  ].join("\n"), "utf8");
}

export class SharingInstanceAuthenticator {
  constructor(
    private readonly home: HomeRepository,
    private readonly sharing: SharingRepository,
    private readonly clock: () => number = Date.now,
  ) {}

  authenticate(
    headers: IncomingHttpHeaders,
    method: string,
    pathnameAndSearch: string,
    rawBody: Buffer,
  ): SharingPrincipal {
    const instanceId = header(headers, "x-oc-instance-id");
    const timestamp = header(headers, "x-oc-timestamp");
    const nonce = header(headers, "x-oc-nonce");
    const signature = base64url(header(headers, "x-oc-signature"), 64, 64);
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(instanceId)
        || !/^(?:0|[1-9][0-9]{0,10})$/.test(timestamp)) throw invalidSignature();
    base64url(nonce, 16, 64);
    const now = this.clock();
    const seconds = Number(timestamp);
    if (!Number.isSafeInteger(seconds)
        || Math.abs(Math.floor(now / 1000) - seconds) > SHARING_LIMITS.signature_window_seconds) {
      throw new SharingError(401, "sharing_signature_expired", "Instance request timestamp is outside the 300-second window.");
    }
    const home = this.home.read();
    const instance = home.instances.find((candidate) => (
      candidate.id === instanceId && candidate.status === "ready" && candidate.publicKeyPem !== null
    ));
    const account = instance && home.accounts.find((candidate) => candidate.id === instance.ownerAccountId);
    if (!instance?.publicKeyPem || !account) throw invalidSignature();
    let verified = false;
    try {
      const key = createPublicKey(instance.publicKeyPem);
      verified = key.asymmetricKeyType === "ed25519"
        && verify(null, sharingRequestMessage(method, pathnameAndSearch, timestamp, nonce, rawBody), key, signature);
    } catch { throw invalidSignature(); }
    if (!verified) throw invalidSignature();
    const nonceDigest = createHash("sha256")
      .update(JSON.stringify([instanceId, nonce]), "utf8").digest("hex");
    this.sharing.update((state) => {
      state.nonces = state.nonces.filter((entry) => entry.expires_at > now);
      if (state.nonces.some((entry) => entry.digest === nonceDigest)) {
        throw new SharingError(409, "sharing_nonce_replayed", "This Instance request nonce was already used; retry with a new nonce.");
      }
      if (state.nonces.length >= SHARING_NONCES_MAX) {
        throw new SharingError(503, "sharing_nonce_capacity", "Sharing replay protection is at capacity; retry later.");
      }
      state.nonces.push({
        digest: nonceDigest,
        expires_at: (seconds + SHARING_LIMITS.signature_window_seconds + 1) * 1000,
      });
    });
    return {
      account: { id: account.id, email: account.email, display_name: account.displayName },
      instanceId: instance.id,
    };
  }
}
