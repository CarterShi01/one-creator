import { createHash, createHmac, randomBytes, timingSafeEqual } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import { HomeDomainError } from "./errors.js";
import type { HomeRepository, OfficialNativeGrantRecord } from "./repository.js";
import { HomeService } from "./service.js";
import { appendHomeSession, clearedHomeSessionCookie, HOME_SESSION_COOKIE, homeSessionCookie } from "./session.js";

export const NATIVE_CALLBACK_PATH = "/oc-account/callback";
const REQUEST_TTL_MS = 10 * 60_000;
const CODE_TTL_MS = 60_000;
const digest = (value: string) => createHash("sha256").update(value).digest("hex");
const opaque = (value: unknown, min = 43, max = 128): value is string =>
  typeof value === "string" && value.length >= min && value.length <= max && /^[A-Za-z0-9_-]+$/.test(value);
const failure = (status: number, code: string): never => { throw new HomeDomainError(status, code, code); };

export function nativeRedirect(value: unknown): string {
  if (typeof value !== "string"
      || !/^http:\/\/127\.0\.0\.1:[1-9][0-9]{0,4}\/oc-account\/callback$/.test(value)) {
    return failure(400, "invalid_redirect");
  }
  const port = Number(value.split(":")[2]?.split("/")[0]);
  if (port < 1 || port > 65535) return failure(400, "invalid_redirect");
  return value;
}

function csrf(token: string, id: string): string {
  return createHmac("sha256", token).update(`oc-native-approval:${id}`).digest("base64url");
}

/** Home-owned grants: 10-minute approval window, 60-second single-use code. */
export class NativeAuthService {
  private readonly home: HomeService;
  constructor(
    private readonly repository: HomeRepository,
    private readonly clock: () => number = Date.now,
    private readonly random: (size: number) => Buffer = randomBytes,
  ) { this.home = new HomeService(repository, clock, random); }

  start(input: Record<string, unknown>) {
    const redirectUri = nativeRedirect(input.redirect_uri);
    if (!opaque(input.state) || !opaque(input.code_challenge, 43, 43)
        || input.code_challenge_method !== "S256") return failure(400, "invalid_request");
    const id = this.random(32).toString("base64url");
    const cancelToken = this.random(32).toString("base64url");
    const now = this.clock();
    const record: OfficialNativeGrantRecord = {
      id, state: input.state, redirectUri, challenge: input.code_challenge,
      cancelDigest: digest(cancelToken), codeDigest: null, accountId: null,
      status: "pending", createdAt: new Date(now).toISOString(),
      expiresAt: new Date(now + REQUEST_TTL_MS).toISOString(), codeExpiresAt: null,
      sessionDigest: null,
    };
    this.repository.update((state) => {
      state.nativeGrants = state.nativeGrants.filter((grant) => Date.parse(grant.expiresAt) + 60_000 > now);
      if (state.nativeGrants.length >= 1024) return failure(429, "too_many_requests");
      state.nativeGrants.push(record);
    });
    return {
      request_id: id, cancel_token: cancelToken, expires_at: record.expiresAt,
      authorization_path: `/desktop-auth?request=${encodeURIComponent(id)}`,
    };
  }

  private pending(id: unknown): OfficialNativeGrantRecord {
    if (!opaque(id, 43, 43)) return failure(400, "invalid_request");
    const grant = this.repository.read().nativeGrants.find((row) => row.id === id);
    if (!grant) return failure(404, "request_not_found");
    if (Date.parse(grant.expiresAt) <= this.clock()) return failure(410, "request_expired");
    return grant;
  }

  request(id: unknown, token: string | null) {
    const grant = this.pending(id);
    if (grant.status !== "pending") return failure(409, "request_not_pending");
    const account = this.home.authenticate(token);
    return {
      request_id: grant.id, expires_at: grant.expiresAt, application_name: "OC desktop",
      account, csrf_token: account && token ? csrf(token, grant.id) : null,
      login_url: account ? null : `/api/auth/start?return_to=${encodeURIComponent(`/desktop-auth?request=${grant.id}`)}`,
    };
  }

  approve(input: Record<string, unknown>, token: string | null) {
    const account = this.home.authenticate(token);
    if (!account || !token) return failure(401, "official_session_required");
    const grant = this.pending(input.request_id);
    if (!opaque(input.csrf_token, 43, 43)
        || !timingSafeEqual(Buffer.from(input.csrf_token), Buffer.from(csrf(token, grant.id)))) {
      return failure(403, "invalid_csrf");
    }
    const code = this.random(32).toString("base64url");
    this.repository.update((state) => {
      const current = state.nativeGrants.find((row) => row.id === grant.id);
      if (current?.status !== "pending") return failure(409, "request_not_pending");
      const session = state.sessions.find((row) => row.digest === digest(token));
      if (!session || session.accountId !== account.id || Date.parse(session.expiresAt) <= this.clock()) {
        return failure(401, "official_session_required");
      }
      state.nativeGrants = state.nativeGrants.map((row) => row.id !== grant.id ? row : {
        ...row, accountId: account.id, status: "approved", codeDigest: digest(code),
        codeExpiresAt: new Date(Math.min(this.clock() + CODE_TTL_MS, Date.parse(row.expiresAt))).toISOString(),
      });
    });
    const target = new URL(grant.redirectUri);
    target.searchParams.set("code", code);
    target.searchParams.set("state", grant.state);
    return { redirect_url: target.toString() };
  }

  exchange(input: Record<string, unknown>, ttlSec: number) {
    const redirectUri = nativeRedirect(input.redirect_uri);
    if (!opaque(input.code) || !opaque(input.code_verifier) || !opaque(input.state)) {
      return failure(400, "invalid_grant");
    }
    const challenge = createHash("sha256").update(input.code_verifier).digest("base64url");
    return this.repository.update((state) => {
      const grant = state.nativeGrants.find((row) => row.codeDigest === digest(String(input.code)));
      if (!grant || grant.status !== "approved"
          || Date.parse(grant.expiresAt) <= this.clock()
          || !grant.codeExpiresAt || Date.parse(grant.codeExpiresAt) <= this.clock()
          || grant.redirectUri !== redirectUri || grant.state !== input.state
          || grant.challenge !== challenge || !grant.accountId) return failure(400, "invalid_grant");
      const account = state.accounts.find((row) => row.id === grant.accountId);
      if (!account) return failure(400, "invalid_grant");
      const token = appendHomeSession(state, account.id, ttlSec, this.clock, this.random);
      state.nativeGrants = state.nativeGrants.map((row) => row.id !== grant.id ? row : {
        ...row, status: "consumed", sessionDigest: digest(token),
      });
      return { token, account: { id: account.id, email: account.email, display_name: account.displayName } };
    });
  }

  cancel(input: Record<string, unknown>) {
    if (!opaque(input.request_id, 43, 43)) return failure(400, "invalid_request");
    const grant = this.repository.read().nativeGrants.find((row) => row.id === input.request_id);
    if (!grant) return failure(404, "request_not_found");
    if (!opaque(input.cancel_token) || digest(input.cancel_token) !== grant.cancelDigest) {
      return failure(403, "invalid_cancellation");
    }
    this.repository.update((state) => {
      state.nativeGrants = state.nativeGrants.map((row) => row.id !== grant.id ? row : {
        ...row, status: "cancelled",
      });
      if (grant.sessionDigest) state.sessions = state.sessions.filter((row) => row.digest !== grant.sessionDigest);
    });
    return { cancelled: true };
  }
}

function cookie(req: IncomingMessage): string | null {
  return String(req.headers.cookie ?? "").split(";").map((part) => part.trim())
    .find((part) => part.startsWith(`${HOME_SESSION_COOKIE}=`))?.slice(HOME_SESSION_COOKIE.length + 1) ?? null;
}

export async function handleNativeAuth(
  req: IncomingMessage, res: ServerResponse, url: URL,
  options: { service: NativeAuthService; home: HomeService; officialOrigin: string; ttlSec: number; secure: boolean },
): Promise<boolean> {
  if (!url.pathname.startsWith("/api/native-auth/")) return false;
  const send = (status: number, body: unknown, headers: Record<string, string> = {}) => {
    res.writeHead(status, { "content-type": "application/json", "cache-control": "no-store",
      "referrer-policy": "no-referrer", "x-content-type-options": "nosniff", ...headers });
    res.end(JSON.stringify(body));
  };
  try {
    const action = url.pathname.slice("/api/native-auth/".length);
    if (req.method === "GET" && action === "request") {
      if (req.headers.origin && req.headers.origin !== options.officialOrigin) return failure(403, "same_origin_required");
      send(200, options.service.request(url.searchParams.get("request"), cookie(req)));
      return true;
    }
    if (req.method !== "POST") { send(405, { error: "method_not_allowed" }); return true; }
    if (String(req.headers["content-type"] ?? "").split(";")[0]?.trim() !== "application/json") {
      return failure(415, "json_required");
    }
    if (action === "approve") {
      if (req.headers.origin !== options.officialOrigin || req.headers["sec-fetch-site"] !== "same-origin") {
        return failure(403, "same_origin_required");
      }
    } else if (req.headers.origin || req.headers["sec-fetch-site"]) {
      return failure(403, "native_request_required");
    }
    let body = "";
    for await (const chunk of req) {
      body += String(chunk);
      if (Buffer.byteLength(body) > 4096) return failure(413, "request_too_large");
    }
    const input: unknown = JSON.parse(body);
    if (!input || typeof input !== "object" || Array.isArray(input)) return failure(400, "invalid_request");
    const value = input as Record<string, unknown>;
    if (action === "start") send(201, options.service.start(value));
    else if (action === "approve") send(200, options.service.approve(value, cookie(req)));
    else if (action === "exchange") {
      const result = options.service.exchange(value, options.ttlSec);
      send(200, { account: result.account }, {
        "set-cookie": homeSessionCookie(result.token, options.ttlSec, options.secure),
      });
    } else if (action === "cancel") send(200, options.service.cancel(value));
    else if (action === "logout") {
      options.home.revoke(cookie(req));
      send(200, { signed_out: true }, { "set-cookie": clearedHomeSessionCookie(options.secure) });
    } else send(404, { error: "not_found" });
  } catch (error) {
    if (error instanceof HomeDomainError) send(error.status, { error: error.code });
    else if (error instanceof SyntaxError) send(400, { error: "invalid_json" });
    else throw error;
  }
  return true;
}
