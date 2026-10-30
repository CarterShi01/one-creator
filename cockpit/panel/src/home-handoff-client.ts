/** Private Cockpit side of the official identity handoff. */

import { randomBytes } from "node:crypto";

import { verifyIdentityHandoff } from "./home/handoff.js";
import {
  safeReturnTo,
  signedIdentityAssertion,
  type VerifiedIdentity,
} from "./identity-client.js";

export interface HomeHandoffIdentityConfig {
  readonly officialOrigin: string;
  readonly publicOrigin: string;
  readonly instanceId: string;
  readonly instancePublicKeyThumbprint: string;
  readonly verificationPublicKeyBase64: string;
  readonly assertionSecret: string;
}

interface PendingHandoff {
  readonly nonce: string;
  readonly returnTo: string;
  readonly expiresAt: number;
}

const FLOW_TTL_MS = 10 * 60 * 1_000;
const MAX_FLOWS = 1_024;

function origin(value: string, allowLoopbackHttp = false): string {
  let url: URL;
  try {
    url = new URL(value);
  } catch (error) {
    throw new Error("identity handoff origin is invalid", { cause: error });
  }
  const loopback = url.hostname === "localhost" || url.hostname === "127.0.0.1"
    || url.hostname === "[::1]";
  if (!url.hostname || url.username || url.password || url.pathname !== "/" || url.search || url.hash
      || (url.protocol !== "https:" && !(allowLoopbackHttp && loopback && url.protocol === "http:"))) {
    throw new Error("identity handoff origin is invalid");
  }
  return url.origin;
}

export class HomeHandoffIdentityClient {
  private readonly flows = new Map<string, PendingHandoff>();
  private readonly officialOrigin: string;
  private readonly publicOrigin: string;
  private readonly verificationPublicKeyPem: string;

  constructor(
    readonly config: HomeHandoffIdentityConfig,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) {
    this.officialOrigin = origin(config.officialOrigin);
    this.publicOrigin = origin(config.publicOrigin, true);
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(config.instanceId)
        || !/^[a-f0-9]{64}$/.test(config.instancePublicKeyThumbprint)
        || config.assertionSecret.length < 32) {
      throw new Error("private identity handoff binding is invalid");
    }
    this.verificationPublicKeyPem = Buffer.from(
      config.verificationPublicKeyBase64,
      "base64",
    ).toString("utf8");
  }

  begin(returnTo?: string | null): string {
    const now = this.clock();
    for (const [key, flow] of this.flows) {
      if (flow.expiresAt <= now) this.flows.delete(key);
    }
    while (this.flows.size >= MAX_FLOWS) {
      const oldest = this.flows.keys().next().value;
      if (oldest === undefined) break;
      this.flows.delete(oldest);
    }
    const state = this.random(32).toString("base64url");
    const nonce = this.random(32).toString("base64url");
    this.flows.set(state, {
      nonce,
      returnTo: safeReturnTo(returnTo),
      expiresAt: now + FLOW_TTL_MS,
    });
    const target = new URL("/api/home/identity-handoff", this.officialOrigin);
    target.searchParams.set("instance_id", this.config.instanceId);
    target.searchParams.set("state", state);
    target.searchParams.set("nonce", nonce);
    return target.toString();
  }

  complete(token: string, state: string): { identity: VerifiedIdentity; returnTo: string } {
    const flow = this.flows.get(state);
    this.flows.delete(state);
    if (!flow || flow.expiresAt <= this.clock()) throw new Error("invalid_identity_handoff_flow");
    const identity = verifyIdentityHandoff(token, this.verificationPublicKeyPem, {
      issuer: this.officialOrigin,
      instanceId: this.config.instanceId,
      instancePublicKeyThumbprint: this.config.instancePublicKeyThumbprint,
      callbackOrigin: this.publicOrigin,
      nonce: flow.nonce,
    }, this.clock);
    return { identity, returnTo: flow.returnTo };
  }

  assertion(identity: VerifiedIdentity): Record<string, unknown> {
    return signedIdentityAssertion(identity, this.config.assertionSecret, this.clock, this.random);
  }

  logoutUrl(): string {
    return new URL("/api/auth/logout", this.officialOrigin).toString();
  }
}
