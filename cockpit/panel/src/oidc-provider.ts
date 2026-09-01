/** Minimal first-party OIDC issuer for the single registered Omnigent client. */

import {
  createHash,
  createHmac,
  createPrivateKey,
  createPublicKey,
  randomBytes,
  sign,
  timingSafeEqual,
  type KeyObject,
} from "node:crypto";

export interface OidcProviderOptions {
  issuer: string;
  clientId: string;
  clientSecret: string;
  redirectUri: string;
  signingPrivateKeyBase64: string;
  identityDomain: string;
  cookieSecure: boolean;
}

export interface OidcPrincipal {
  id: string;
}

export interface OidcHttpResponse {
  status: number;
  body?: unknown;
  headers?: Record<string, string>;
}

interface AuthorizationCode {
  clientId: string;
  redirectUri: string;
  codeChallenge: string;
  principalId: string;
  nonce: string | null;
  expiresAt: number;
}

const AUTH_CODE_TTL_MS = 60_000;
const PENDING_TTL_MS = 5 * 60_000;
const ID_TOKEN_TTL_SECONDS = 5 * 60;
const MAX_CODES = 1024;
const URL_SAFE = /^[A-Za-z0-9._~-]+$/;

function base64url(value: Buffer | string): string {
  return Buffer.from(value).toString("base64url");
}

function digest(value: string): string {
  return createHash("sha256").update(value, "utf8").digest("base64url");
}

function safeEqual(left: string, right: string): boolean {
  const l = createHash("sha256").update(left, "utf8").digest();
  const r = createHash("sha256").update(right, "utf8").digest();
  return timingSafeEqual(l, r);
}

function json(status: number, body: unknown): OidcHttpResponse {
  return {
    status,
    body,
    headers: {
      "cache-control": "no-store",
      pragma: "no-cache",
      "x-content-type-options": "nosniff",
    },
  };
}

function redirect(location: string, headers: Record<string, string> = {}): OidcHttpResponse {
  return {
    status: 302,
    headers: { location, "cache-control": "no-store", ...headers },
  };
}

function validatedUrl(raw: string, label: string): URL {
  const value = new URL(raw);
  const local = ["127.0.0.1", "localhost", "::1"].includes(value.hostname);
  if ((!local && value.protocol !== "https:") || (local && !["http:", "https:"].includes(value.protocol))) {
    throw new Error(`${label} must use HTTPS outside loopback`);
  }
  if (value.username || value.password || value.search || value.hash) {
    throw new Error(`${label} must not contain credentials, query, or fragment`);
  }
  return value;
}

function oidcSubject(principalId: string): string {
  return `urn:one-creator:account:${principalId}`;
}

function oidcEmail(principalId: string, identityDomain: string): string {
  return `${principalId}@${identityDomain}`;
}

function bearerCookie(name: string, value: string, maxAge: number, secure: boolean): string {
  const parts = [`${name}=${value}`, "Path=/", "HttpOnly", "SameSite=Lax", `Max-Age=${maxAge}`];
  if (secure) parts.push("Secure");
  return parts.join("; ");
}

function clearedCookie(name: string, secure: boolean): string {
  const parts = [`${name}=`, "Path=/", "HttpOnly", "SameSite=Lax", "Max-Age=0"];
  if (secure) parts.push("Secure");
  return parts.join("; ");
}

export class OidcProvider {
  readonly issuer: string;
  readonly authorizePath: string;
  readonly tokenPath: string;
  readonly jwksPath: string;
  readonly pendingCookieName: string;

  private readonly options: OidcProviderOptions;
  private readonly privateKey: KeyObject;
  private readonly publicJwk: Record<string, unknown>;
  private readonly keyId: string;
  private readonly pendingSecret = randomBytes(32);
  private readonly codes = new Map<string, AuthorizationCode>();

  constructor(options: OidcProviderOptions) {
    const issuer = validatedUrl(options.issuer, "OC_OIDC_ISSUER");
    const redirectUri = validatedUrl(options.redirectUri, "OC_OMNIGENT_OIDC_REDIRECT_URI");
    if (redirectUri.pathname !== "/auth/callback") {
      throw new Error("OC_OMNIGENT_OIDC_REDIRECT_URI must end at /auth/callback");
    }
    if (!options.clientId || options.clientSecret.length < 32) {
      throw new Error("Omnigent OIDC client id and a 32+ character secret are required");
    }
    if (!/^[a-z0-9.-]+$/.test(options.identityDomain)) {
      throw new Error("OC_OIDC_IDENTITY_DOMAIN must be a lowercase DNS-like name");
    }

    let keyPem: Buffer;
    try {
      keyPem = Buffer.from(options.signingPrivateKeyBase64, "base64");
      this.privateKey = createPrivateKey(keyPem);
    } catch (error) {
      throw new Error("OC_OIDC_SIGNING_PRIVATE_KEY_B64 must contain a valid base64 PEM key", { cause: error });
    }
    if (this.privateKey.asymmetricKeyType !== "rsa") {
      throw new Error("OC OIDC signing key must be RSA");
    }
    const publicKey = createPublicKey(this.privateKey);
    this.keyId = createHash("sha256")
      .update(publicKey.export({ type: "spki", format: "der" }))
      .digest("base64url").slice(0, 20);
    this.publicJwk = {
      ...(publicKey.export({ format: "jwk" }) as Record<string, unknown>),
      kid: this.keyId,
      use: "sig",
      alg: "RS256",
    };

    this.options = options;
    this.issuer = issuer.toString().replace(/\/$/, "");
    this.authorizePath = new URL(this.issuer).pathname.replace(/\/$/, "") + "/authorize";
    this.tokenPath = new URL(this.issuer).pathname.replace(/\/$/, "") + "/token";
    this.jwksPath = new URL(this.issuer).pathname.replace(/\/$/, "") + "/jwks";
    this.pendingCookieName = options.cookieSecure ? "__Host-oc_oidc_pending" : "oc_oidc_pending";
  }

  discovery(): OidcHttpResponse {
    return json(200, {
      issuer: this.issuer,
      authorization_endpoint: `${this.issuer}/authorize`,
      token_endpoint: `${this.issuer}/token`,
      jwks_uri: `${this.issuer}/jwks`,
      response_types_supported: ["code"],
      subject_types_supported: ["public"],
      id_token_signing_alg_values_supported: ["RS256"],
      scopes_supported: ["openid", "email", "profile"],
      grant_types_supported: ["authorization_code"],
      code_challenge_methods_supported: ["S256"],
      token_endpoint_auth_methods_supported: ["client_secret_post"],
      claims_supported: ["sub", "email", "email_verified", "preferred_username", "name"],
    });
  }

  jwks(): OidcHttpResponse {
    return json(200, { keys: [this.publicJwk] });
  }

  authorize(params: URLSearchParams, principal: OidcPrincipal | null): OidcHttpResponse {
    const validated = this.validateAuthorization(params);
    if ("status" in validated) return validated;
    if (principal === null) {
      const pending = this.signPending(params.toString());
      return redirect("/?oidc_resume=1", {
        "set-cookie": bearerCookie(
          this.pendingCookieName,
          pending,
          Math.floor(PENDING_TTL_MS / 1000),
          this.options.cookieSecure,
        ),
      });
    }

    this.pruneCodes();
    const code = randomBytes(32).toString("base64url");
    this.codes.set(digest(code), {
      clientId: validated.clientId,
      redirectUri: validated.redirectUri,
      codeChallenge: validated.codeChallenge,
      principalId: principal.id,
      nonce: validated.nonce,
      expiresAt: Date.now() + AUTH_CODE_TTL_MS,
    });
    const target = new URL(validated.redirectUri);
    target.searchParams.set("code", code);
    target.searchParams.set("state", validated.state);
    return redirect(target.toString());
  }

  resume(pendingCookie: string | null, principal: OidcPrincipal | null): OidcHttpResponse {
    if (principal === null) return json(401, { error: "login_required" });
    const query = pendingCookie ? this.verifyPending(pendingCookie) : null;
    if (query === null) return json(400, { error: "invalid_or_expired_authorization" });
    return redirect(`${this.issuer}/authorize?${query}`, {
      "set-cookie": clearedCookie(this.pendingCookieName, this.options.cookieSecure),
    });
  }

  token(params: URLSearchParams): OidcHttpResponse {
    if (params.get("grant_type") !== "authorization_code") {
      return json(400, { error: "unsupported_grant_type" });
    }
    if (!safeEqual(params.get("client_id") ?? "", this.options.clientId)
      || !safeEqual(params.get("client_secret") ?? "", this.options.clientSecret)) {
      return json(401, { error: "invalid_client" });
    }

    const rawCode = params.get("code") ?? "";
    const record = this.codes.get(digest(rawCode));
    this.codes.delete(digest(rawCode));
    if (!record || record.expiresAt < Date.now()) return json(400, { error: "invalid_grant" });
    if (!safeEqual(params.get("redirect_uri") ?? "", record.redirectUri)
      || !safeEqual(params.get("client_id") ?? "", record.clientId)) {
      return json(400, { error: "invalid_grant" });
    }
    const verifier = params.get("code_verifier") ?? "";
    if (!URL_SAFE.test(verifier) || verifier.length < 43 || verifier.length > 128
      || !safeEqual(digest(verifier), record.codeChallenge)) {
      return json(400, { error: "invalid_grant" });
    }

    const now = Math.floor(Date.now() / 1000);
    const claims: Record<string, unknown> = {
      iss: this.issuer,
      sub: oidcSubject(record.principalId),
      aud: this.options.clientId,
      iat: now,
      exp: now + ID_TOKEN_TTL_SECONDS,
      auth_time: now,
      email: oidcEmail(record.principalId, this.options.identityDomain),
      email_verified: true,
      preferred_username: record.principalId,
      name: record.principalId,
    };
    if (record.nonce) claims.nonce = record.nonce;
    const idToken = this.signJwt(claims);
    return json(200, {
      access_token: randomBytes(32).toString("base64url"),
      token_type: "Bearer",
      expires_in: ID_TOKEN_TTL_SECONDS,
      id_token: idToken,
    });
  }

  private validateAuthorization(params: URLSearchParams): {
    clientId: string; redirectUri: string; codeChallenge: string; state: string; nonce: string | null;
  } | OidcHttpResponse {
    if (params.toString().length > 4096) return json(400, { error: "invalid_request" });
    const clientId = params.get("client_id") ?? "";
    const redirectUri = params.get("redirect_uri") ?? "";
    const state = params.get("state") ?? "";
    const challenge = params.get("code_challenge") ?? "";
    const nonce = params.get("nonce");
    const scopes = new Set((params.get("scope") ?? "").split(/\s+/).filter(Boolean));
    if (!safeEqual(clientId, this.options.clientId) || !safeEqual(redirectUri, this.options.redirectUri)) {
      return json(400, { error: "invalid_request" });
    }
    if (params.get("response_type") !== "code" || !scopes.has("openid")
      || !state || state.length > 1024 || (nonce !== null && nonce.length > 1024)
      || params.get("code_challenge_method") !== "S256"
      || challenge.length !== 43 || !URL_SAFE.test(challenge)) {
      return json(400, { error: "invalid_request" });
    }
    return {
      clientId,
      redirectUri,
      codeChallenge: challenge,
      state,
      nonce,
    };
  }

  private signJwt(claims: Record<string, unknown>): string {
    const header = base64url(JSON.stringify({ alg: "RS256", typ: "JWT", kid: this.keyId }));
    const payload = base64url(JSON.stringify(claims));
    const signingInput = `${header}.${payload}`;
    const signature = sign("RSA-SHA256", Buffer.from(signingInput, "ascii"), this.privateKey);
    return `${signingInput}.${signature.toString("base64url")}`;
  }

  private signPending(query: string): string {
    const payload = base64url(JSON.stringify({ query, expiresAt: Date.now() + PENDING_TTL_MS }));
    const signature = createHmac("sha256", this.pendingSecret).update(payload).digest("base64url");
    return `${payload}.${signature}`;
  }

  private verifyPending(value: string): string | null {
    const [payload, signature, extra] = value.split(".");
    if (!payload || !signature || extra) return null;
    const expected = createHmac("sha256", this.pendingSecret).update(payload).digest("base64url");
    if (!safeEqual(signature, expected)) return null;
    try {
      const parsed = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as {
        query?: unknown; expiresAt?: unknown;
      };
      return typeof parsed.query === "string" && typeof parsed.expiresAt === "number"
        && parsed.expiresAt >= Date.now() ? parsed.query : null;
    } catch {
      return null;
    }
  }

  private pruneCodes(): void {
    const now = Date.now();
    for (const [key, value] of this.codes) {
      if (value.expiresAt < now) this.codes.delete(key);
    }
    if (this.codes.size >= MAX_CODES) this.codes.clear();
  }
}

export function createOidcProvider(options: OidcProviderOptions | null): OidcProvider | null {
  return options ? new OidcProvider(options) : null;
}
