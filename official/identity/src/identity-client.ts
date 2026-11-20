/**
 * WorkOS AuthKit client for the official plane.
 *
 * Only the official session is established from a WorkOS sign-in. Instances
 * obtain identity exclusively through the signed identity handoff
 * (`home/handoff.ts`); no assertion is ever sent to an Instance from here.
 */

import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import { IdentityStageError, statusClassOf } from "./auth-log.js";

export interface WorkosIdentityConfig {
  readonly clientId: string;
  readonly apiKey: string;
  readonly redirectUri: string;
  readonly issuer: string;
  readonly authorizationEndpoint: string;
  readonly authenticationEndpoint: string;
  readonly logoutEndpoint: string;
  readonly logoutReturnUri: string;
  /** Upper bound of one code-exchange attempt. */
  readonly exchangeTimeoutMs?: number;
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

const FLOW_TTL_MS = 10 * 60 * 1_000;
const MAX_FLOWS = 1_024;
const IDENTITY_SESSION_COOKIE = "oc_identity_session";

function base64url(value: Buffer): string {
  return value.toString("base64url");
}

export function safeReturnTo(value: string | null | undefined): string {
  const candidate = String(value ?? "");
  if (!candidate.startsWith("/") || candidate.startsWith("//")
      || candidate.includes("\\") || candidate.length > 2_048) return "/account";
  try {
    const parsed = new URL(candidate, "https://official.invalid");
    if (parsed.origin !== "https://official.invalid") return "/account";
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return "/account";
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
  /**
   * Key for the tamper-evident WorkOS session hint cookie. Derived from the
   * WorkOS API key with a fixed label so the official plane needs no separate
   * shared secret; rotating the API key only degrades logout to the return URI.
   */
  private readonly hintKey: Buffer;

  constructor(
    readonly config: WorkosIdentityConfig,
    private readonly fetcher: typeof fetch = fetch,
    private readonly clock: () => number = Date.now,
  ) {
    this.hintKey = createHmac("sha256", config.apiKey)
      .update("contextoctopus.workos-session-hint/1").digest();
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
      throw new IdentityStageError("state_validation", "invalid_identity_flow");
    }
    const response = await this.exchange(JSON.stringify({
      client_id: this.config.clientId,
      client_secret: this.config.apiKey,
      grant_type: "authorization_code",
      code,
      code_verifier: flow.verifier,
      ...(context?.ipAddress ? { ip_address: context.ipAddress } : {}),
      ...(context?.userAgent ? { user_agent: context.userAgent } : {}),
    }));
    const upstream = statusClassOf(response.status);
    const value = await response.json().catch(() => ({})) as Record<string, unknown>;
    if (!response.ok) {
      throw new IdentityStageError("code_exchange_response", "identity_exchange_failed", upstream);
    }
    const user = value.user;
    if (!user || typeof user !== "object" || Array.isArray(user)) {
      throw new IdentityStageError("identity_validation", "identity_response_invalid", upstream);
    }
    const record = user as Record<string, unknown>;
    if (typeof record.id !== "string" || typeof record.email !== "string") {
      throw new IdentityStageError("identity_validation", "identity_response_invalid", upstream);
    }
    if (record.email_verified !== true) {
      throw new IdentityStageError("identity_validation", "identity_email_unverified", upstream);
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

  /**
   * Send the code exchange. A failure to *reach* the provider is retried once:
   * the code is single-use, so if the first attempt did arrive the retry is
   * simply refused and the sign-in fails exactly as it would have.
   */
  private async exchange(body: string): Promise<Response> {
    const timeoutMs = this.config.exchangeTimeoutMs ?? 12_000;
    let failure: IdentityStageError | null = null;
    for (let attempt = 0; attempt < 2; attempt += 1) {
      try {
        return await this.fetcher(this.config.authenticationEndpoint, {
          method: "POST",
          headers: { accept: "application/json", "content-type": "application/json" },
          body,
          signal: AbortSignal.timeout(timeoutMs),
        });
      } catch (error) {
        const timedOut = error instanceof Error && error.name === "TimeoutError";
        failure = new IdentityStageError(
          "code_exchange_network", "identity_exchange_unreachable", timedOut ? "timeout" : "network",
        );
      }
    }
    throw failure!;
  }

  identitySessionCookie(sessionId: string, secure: boolean, maxAge: number): string {
    const signature = createHmac("sha256", this.hintKey)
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
    const expected = createHmac("sha256", this.hintKey)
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
