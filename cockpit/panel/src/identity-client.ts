/** WorkOS AuthKit client and the signed private handoff to OC App Account. */

import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";

export interface WorkosIdentityConfig {
  readonly clientId: string;
  readonly apiKey: string;
  readonly redirectUri: string;
  readonly issuer: string;
  readonly assertionSecret: string;
  readonly authorizationEndpoint: string;
  readonly authenticationEndpoint: string;
  readonly logoutEndpoint: string;
  readonly logoutReturnUri: string;
}

interface PendingFlow {
  readonly verifier: string;
  readonly returnTo: string;
  readonly expiresAt: number;
}

export interface VerifiedIdentity {
  readonly issuer: string;
  readonly subject: string;
  readonly email: string;
  readonly display_name: string;
  readonly sessionId: string | null;
}

export function signedIdentityAssertion(
  identity: VerifiedIdentity,
  assertionSecret: string,
  clock: () => number = Date.now,
  random: (size: number) => Buffer = randomBytes,
): Record<string, unknown> {
  const value = {
    issuer: identity.issuer,
    subject: identity.subject,
    email: identity.email,
    display_name: identity.display_name,
    issued_at: Math.floor(clock() / 1_000),
    nonce: base64url(random(32)),
  };
  const canonical = [
    "v1", value.issuer, value.subject, value.email.toLowerCase(),
    value.display_name, String(value.issued_at), value.nonce,
  ].join("\n");
  return {
    ...value,
    signature: createHmac("sha256", assertionSecret).update(canonical).digest("hex"),
  };
}

const FLOW_TTL_MS = 10 * 60 * 1_000;
const MAX_FLOWS = 1_024;
const IDENTITY_SESSION_COOKIE = "oc_identity_session";

function base64url(value: Buffer): string {
  return value.toString("base64url");
}

export function safeReturnTo(value: string | null | undefined): string {
  const candidate = String(value ?? "");
  if (!candidate.startsWith("/") || candidate.startsWith("//")
      || candidate.includes("\\") || candidate.length > 2_048) return "/console";
  try {
    const parsed = new URL(candidate, "https://panel.invalid");
    if (parsed.origin !== "https://panel.invalid") return "/console";
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return "/console";
  }
}

export type PublicIdentityFailure = "cancelled" | "sign_in_expired" | "sign_in_failed";

/**
 * Collapse provider and exchange failures into a small, non-sensitive browser
 * contract. Raw OAuth descriptions, authorization codes and provider details
 * must never be reflected into the return URL.
 */
export function publicIdentityFailure(
  error: unknown,
  authorizationError?: string | null,
): PublicIdentityFailure {
  if (authorizationError === "access_denied") return "cancelled";
  if (error instanceof Error && error.message === "invalid_identity_flow") {
    return "sign_in_expired";
  }
  return "sign_in_failed";
}

function displayNameOf(user: Record<string, unknown>): string {
  const name = [user.first_name, user.last_name]
    .filter((part): part is string => typeof part === "string" && Boolean(part.trim()))
    .join(" ").trim();
  return name.slice(0, 80);
}

function sessionIdOf(accessToken: unknown): string | null {
  if (typeof accessToken !== "string") return null;
  const payload = accessToken.split(".")[1];
  if (!payload) return null;
  try {
    const value = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as unknown;
    if (value && typeof value === "object" && "sid" in value
        && typeof (value as { sid?: unknown }).sid === "string") {
      return (value as { sid: string }).sid;
    }
  } catch {
    // A missing logout hint must never turn a successful authentication into a failure.
  }
  return null;
}

export class WorkosIdentityClient {
  private readonly flows = new Map<string, PendingFlow>();

  constructor(
    readonly config: WorkosIdentityConfig,
    private readonly fetcher: typeof fetch = fetch,
    private readonly clock: () => number = Date.now,
  ) {}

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
    const state = base64url(randomBytes(32));
    const verifier = base64url(randomBytes(48));
    const challenge = base64url(createHash("sha256").update(verifier).digest());
    this.flows.set(state, {
      verifier,
      returnTo: safeReturnTo(returnTo),
      expiresAt: now + FLOW_TTL_MS,
    });
    const url = new URL(this.config.authorizationEndpoint);
    url.searchParams.set("response_type", "code");
    url.searchParams.set("client_id", this.config.clientId);
    url.searchParams.set("redirect_uri", this.config.redirectUri);
    url.searchParams.set("provider", "authkit");
    url.searchParams.set("state", state);
    url.searchParams.set("code_challenge_method", "S256");
    url.searchParams.set("code_challenge", challenge);
    return url.toString();
  }

  async complete(code: string, state: string, context?: {
    readonly ipAddress?: string;
    readonly userAgent?: string;
  }): Promise<{ identity: VerifiedIdentity; returnTo: string }> {
    const flow = this.flows.get(state);
    this.flows.delete(state);
    if (!flow || flow.expiresAt <= this.clock() || !code) {
      throw new Error("invalid_identity_flow");
    }
    const response = await this.fetcher(this.config.authenticationEndpoint, {
      method: "POST",
      headers: { accept: "application/json", "content-type": "application/json" },
      body: JSON.stringify({
        client_id: this.config.clientId,
        client_secret: this.config.apiKey,
        grant_type: "authorization_code",
        code,
        code_verifier: flow.verifier,
        ...(context?.ipAddress ? { ip_address: context.ipAddress } : {}),
        ...(context?.userAgent ? { user_agent: context.userAgent } : {}),
      }),
    });
    const value = await response.json().catch(() => ({})) as Record<string, unknown>;
    if (!response.ok) throw new Error("identity_exchange_failed");
    const user = value.user;
    if (!user || typeof user !== "object" || Array.isArray(user)) {
      throw new Error("identity_response_invalid");
    }
    const record = user as Record<string, unknown>;
    if (typeof record.id !== "string" || typeof record.email !== "string"
        || record.email_verified !== true) {
      throw new Error("identity_response_invalid");
    }
    return {
      identity: {
        issuer: this.config.issuer.replace(/\/+$/, ""),
        subject: record.id,
        email: record.email.trim().toLowerCase(),
        display_name: displayNameOf(record),
        sessionId: sessionIdOf(value.access_token),
      },
      returnTo: flow.returnTo,
    };
  }

  assertion(identity: VerifiedIdentity): Record<string, unknown> {
    return signedIdentityAssertion(identity, this.config.assertionSecret, this.clock);
  }

  identitySessionCookie(sessionId: string, secure: boolean, maxAge: number): string {
    const signature = createHmac("sha256", this.config.assertionSecret)
      .update(sessionId).digest("hex");
    return [
      `${IDENTITY_SESSION_COOKIE}=${sessionId}.${signature}`,
      "Path=/", "HttpOnly", "SameSite=Strict", `Max-Age=${maxAge}`,
      ...(secure ? ["Secure"] : []),
    ].join("; ");
  }

  clearedIdentitySessionCookie(secure: boolean): string {
    return [
      `${IDENTITY_SESSION_COOKIE}=`, "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=0",
      ...(secure ? ["Secure"] : []),
    ].join("; ");
  }

  logoutUrl(cookieValue: string | null): string | null {
    if (!cookieValue) return null;
    const split = cookieValue.lastIndexOf(".");
    if (split <= 0) return null;
    const sessionId = cookieValue.slice(0, split);
    const signature = cookieValue.slice(split + 1);
    const expected = createHmac("sha256", this.config.assertionSecret)
      .update(sessionId).digest("hex");
    const left = Buffer.from(signature);
    const right = Buffer.from(expected);
    if (left.length !== right.length || !timingSafeEqual(left, right)) return null;
    const target = new URL(this.config.logoutEndpoint);
    target.searchParams.set("session_id", sessionId);
    target.searchParams.set("return_to", this.config.logoutReturnUri);
    return target.toString();
  }
}

export { IDENTITY_SESSION_COOKIE };
