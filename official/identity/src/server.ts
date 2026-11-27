import { randomUUID } from "node:crypto";
import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { setDefaultAutoSelectFamilyAttemptTimeout } from "node:net";
import {
  flowIdOf, IdentityStageError, stageEvent, stdoutAuthLog, type AuthStage, type UpstreamStatusClass,
} from "./auth-log.js";
import { config } from "./config.js";
import { cookieFrom } from "./session.js";
import {
  IDENTITY_SESSION_COOKIE,
  publicIdentityFailure,
  WorkosIdentityClient,
} from "./identity-client.js";
import { homeCatalog } from "./home/catalog.js";
import { ActivationSigner, InstanceActivationExchange } from "./home/activation.js";
import { PreviewBillingService } from "./home/billing.js";
import { HomeDomainError } from "./home/errors.js";
import { InstanceClaimService } from "./home/claim.js";
import { FileHomeRepository } from "./home/file-store.js";
import { homeMutationRejection } from "./home/http.js";
import { existingHomeHandoffLogin, homeHandoffLoginPage, homeHandoffRefusalPage } from "./home/handoff-login.js";
import { HomeService } from "./home/service.js";
import {
  IdentityHandoffSigner,
  OfficialIdentityHandoffService,
} from "./home/handoff.js";
import { homeInstallOptions } from "./home/install-options.js";
import {
  HOME_SESSION_COOKIE,
  clearedHomeSessionCookie,
  homeSessionCookie,
} from "./home/session.js";
import { cockpitStartUrl } from "./launch.js";
import { validShareId } from "../contract/share-links.js";
import { SharingError } from "./sharing/errors.js";
import { PREVIEW_ACCESS_COOKIE, PreviewAccessGate } from "./preview-access.js";
import { UpstreamMonitor } from "./upstream-monitor.js";
import { SharingInstanceAuthenticator } from "./sharing/auth.js";
import { FileSharingRepository } from "./sharing/file-store.js";
import { SharingHttp } from "./sharing/http.js";
import { SharingService } from "./sharing/service.js";

/**
 * ContextOctopus official identity service (official plane).
 *
 * Owns: WorkOS sign-in, the official session (`oc_home_session`), official
 * Accounts, Instance registration/claim, preview billing and activation, and
 * signing one-time identity handoffs for owned Instances.
 *
 * Hard boundary: this service never calls a user's OC App and never sets an
 * Instance cookie. An Instance signs its user in by starting
 * `/v1/auth/start` on its own origin, which asks this service for a signed
 * handoff (`/api/home/identity-handoff`) and verifies it at
 * `<instance origin>/v1/auth/callback`.
 *
 * Zero runtime dependencies (node: built-ins only).
 */

// Must precede the first outbound connection; see `config.network`.
setDefaultAutoSelectFamilyAttemptTimeout(config.network.autoSelectFamilyAttemptTimeoutMs);

const IDENTITY = config.identity ? new WorkosIdentityClient(config.identity) : null;
const IDENTITY_UPSTREAM = config.identity
  ? new UpstreamMonitor(config.identity.authenticationEndpoint, stdoutAuthLog) : null;
const HOME_REPOSITORY = config.home ? new FileHomeRepository(config.home.stateDir) : null;
const HOME = HOME_REPOSITORY ? new HomeService(HOME_REPOSITORY) : null;
const HOME_CLAIMS = HOME_REPOSITORY && config.home
  ? new InstanceClaimService(HOME_REPOSITORY, config.home.claimHashSecretBase64)
  : null;
const HOME_ACTIVATION = config.home?.activation ? new ActivationSigner(
  config.home.activation.signingPrivateKeyBase64,
  config.home.activation.issuer,
) : null;
const HOME_BILLING = HOME_REPOSITORY && HOME_ACTIVATION
  ? new PreviewBillingService(HOME_REPOSITORY, HOME_ACTIVATION)
  : null;
const HOME_MACHINE_ACTIVATION = HOME_REPOSITORY && HOME_ACTIVATION
  ? new InstanceActivationExchange(HOME_REPOSITORY, HOME_ACTIVATION)
  : null;
const HOME_IDENTITY_HANDOFF = HOME_REPOSITORY && config.home ? new OfficialIdentityHandoffService(
  HOME_REPOSITORY,
  new IdentityHandoffSigner(
    config.home.handoff.signingPrivateKeyBase64,
    config.home.handoff.issuer,
  ),
) : null;
const PREVIEW_ACCESS = config.previewAccess ? new PreviewAccessGate(config.previewAccess) : null;
const SHARING_REPOSITORY = config.sharing
  ? new FileSharingRepository(config.sharing.stateDir, config.sharing.masterKeyBase64, { budgets: config.sharing.budgets }) : null;
const SHARING = HOME_REPOSITORY && SHARING_REPOSITORY
  ? new SharingService(HOME_REPOSITORY, SHARING_REPOSITORY) : null;
const SHARING_INSTANCES = HOME_REPOSITORY && SHARING_REPOSITORY
  ? new SharingInstanceAuthenticator(HOME_REPOSITORY, SHARING_REPOSITORY) : null;
const SHARING_HTTP = new SharingHttp(
  HOME, SHARING, SHARING_INSTANCES, config.home?.handoff.issuer ?? null,
);

function identityLoginUrl(returnTo?: string): string | null {
  if (!IDENTITY) return null;
  return returnTo
    ? `/api/auth/start?return_to=${encodeURIComponent(returnTo)}`
    : "/api/auth/start";
}

function send(
  res: ServerResponse,
  status: number,
  body: unknown,
  extraHeaders?: Record<string, string | readonly string[]>,
): void {
  const payload = JSON.stringify(body);
  res.writeHead(status, {
    "content-type": "application/json; charset=utf-8",
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    ...extraHeaders,
  });
  res.end(payload);
}

function redirect(res: ServerResponse, status: 302 | 303, location: string,
  extraHeaders?: Record<string, string | readonly string[]>): void {
  res.writeHead(status, { location, "cache-control": "no-store", ...extraHeaders });
  res.end();
}

function empty(
  res: ServerResponse,
  status: number,
  extraHeaders?: Record<string, string | readonly string[]>,
): void {
  res.writeHead(status, {
    "cache-control": "no-store",
    "x-content-type-options": "nosniff",
    ...extraHeaders,
  });
  res.end();
}

async function readBody(req: IncomingMessage, limit = 64 * 1024): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > limit) throw new SyntaxError("request body too large");
    chunks.push(chunk as Buffer);
  }
  const text = Buffer.concat(chunks).toString("utf8");
  return text ? JSON.parse(text) : {};
}

function acceptHomeMutation(req: IncomingMessage, res: ServerResponse): boolean {
  const rejection = homeMutationRejection(req.headers);
  if (rejection) {
    send(res, rejection.status, { error: rejection.error, detail: rejection.detail });
    return false;
  }
  return true;
}

function acceptMachineJson(req: IncomingMessage, res: ServerResponse): boolean {
  const contentType = String(req.headers["content-type"] ?? "").split(";", 1)[0]?.trim().toLowerCase();
  if (contentType !== "application/json") {
    send(res, 415, { error: "json_required", detail: "Instance registration requires application/json." });
    return false;
  }
  return true;
}

/** A refused handoff is answered with a page: the person is looking at this response. */
function sendHandoffError(res: ServerResponse, error: unknown, email: string | null): void {
  if (email && error instanceof HomeDomainError && error.code === "instance_not_found") {
    const page = homeHandoffRefusalPage(email);
    res.writeHead(page.status, page.headers);
    res.end(page.body);
    return;
  }
  sendHomeError(res, error);
}

function sendHomeError(res: ServerResponse, error: unknown): void {
  if (error instanceof HomeDomainError) {
    send(res, error.status, { error: error.code, detail: error.message });
    return;
  }
  if (error instanceof SyntaxError) {
    send(res, 400, { error: "invalid_json", detail: "Request body is not valid JSON." });
    return;
  }
  throw error;
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const path = url.pathname;

  if (await SHARING_HTTP.handle(req, res, url)) return;

  if (path === "/api/health") {
    // `ok` is liveness of this process only. Whether a new sign-in can
    // complete also depends on the provider, reported separately.
    return send(res, 200, {
      ok: true,
      identity: IDENTITY ? "workos" : "disabled",
      home: HOME ? "ready" : "disabled",
      ...(IDENTITY_UPSTREAM ? { identity_upstream: IDENTITY_UPSTREAM.health } : {}),
    });
  }

  if (req.method === "GET" && path === "/api/preview/session") {
    if (!PREVIEW_ACCESS) return empty(res, 503);
    const allowed = PREVIEW_ACCESS.accepts(cookieFrom(req.headers.cookie, PREVIEW_ACCESS_COOKIE));
    return empty(res, allowed ? 204 : 401);
  }

  if (req.method === "POST" && path === "/api/preview/access") {
    if (!PREVIEW_ACCESS) return send(res, 503, { error: "preview_access_not_configured" });
    if (!acceptMachineJson(req, res)) return;
    try {
      const body = await readBody(req, 2 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)
          || Object.keys(body as Record<string, unknown>).some((key) => key !== "code")
          || typeof (body as Record<string, unknown>).code !== "string") {
        return send(res, 400, { error: "invalid_preview_access_request" });
      }
      const forwarded = String(req.headers["x-real-ip"] ?? req.socket.remoteAddress ?? "unknown");
      const result = PREVIEW_ACCESS.authorize((body as { code: string }).code, forwarded);
      if (!result.allowed) {
        return send(res, result.retryAfterSec ? 429 : 401, {
          error: result.retryAfterSec ? "preview_access_rate_limited" : "invalid_preview_access_code",
        }, result.retryAfterSec ? { "retry-after": String(result.retryAfterSec) } : undefined);
      }
      return empty(res, 204, { "set-cookie": PREVIEW_ACCESS.sessionCookie() });
    } catch (error) {
      if (error instanceof SyntaxError) {
        return send(res, 400, { error: "invalid_preview_access_request" });
      }
      throw error;
    }
  }

  if (req.method === "GET" && path === "/api/home/catalog") {
    return send(res, 200, homeCatalog());
  }

  if (req.method === "GET" && path === "/api/auth/start") {
    if (HOME && HOME_IDENTITY_HANDOFF) {
      try {
        // An Instance asked for a handoff while the official session is
        // already live: resume it directly instead of a second WorkOS round trip.
        const resumed = existingHomeHandoffLogin(url.searchParams.get("return_to"),
          cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE), HOME, HOME_IDENTITY_HANDOFF);
        if (resumed) return redirect(res, 303, resumed, { "referrer-policy": "no-referrer" });
      } catch (error) {
        return sendHandoffError(res, error,
          HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE))?.email ?? null);
      }
    }
    const target = IDENTITY?.begin(url.searchParams.get("return_to"));
    if (!target) return send(res, 503, { error: "identity_provider_not_configured" });
    stdoutAuthLog(stageEvent({
      event: "official_sign_in", stage: "begin", result: "ok", durationMs: 0,
      flowId: flowIdOf(new URL(target).searchParams.get("state")), requestId: randomUUID(),
    }));
    return redirect(res, 302, target);
  }

  if (req.method === "GET" && path === "/api/auth/callback") {
    if (!IDENTITY) return send(res, 503, { error: "identity_provider_not_configured" });
    if (!HOME) return send(res, 503, { error: "home_not_enabled" });
    let returnTo = "/account";
    const started = Date.now();
    const flowId = flowIdOf(url.searchParams.get("state"));
    const requestId = randomUUID();
    // The stage a failure is attributed to when the failing call does not name one.
    let stage: AuthStage = "provider_authorization";
    const record = (result: "ok" | "failed", publicErrorCode: string | null = null,
      upstreamStatusClass: UpstreamStatusClass = null): void => {
      stdoutAuthLog(stageEvent({
        event: "official_sign_in", stage, result, publicErrorCode, upstreamStatusClass,
        flowId, requestId, durationMs: Date.now() - started,
      }));
    };
    try {
      if (url.searchParams.has("error")) {
        throw new IdentityStageError("provider_authorization", "identity_authorization_failed");
      }
      stage = "state_validation";
      const completed = await IDENTITY.complete(
        url.searchParams.get("code") ?? "",
        url.searchParams.get("state") ?? "",
        {
          ipAddress: req.socket.remoteAddress,
          userAgent: String(req.headers["user-agent"] ?? "").slice(0, 1_000),
        },
      );
      returnTo = completed.returnTo;
      // Only the official session is established here. Instances never see
      // this sign-in directly; they obtain identity through the signed handoff.
      stage = "home_account_persist";
      const official = HOME.signIn({
        issuer: completed.identity.issuer,
        subject: completed.identity.subject,
        email: completed.identity.email,
        displayName: completed.identity.display_name,
      }, config.login.ttlSec);
      stage = "cookie_issue";
      const cookies = [homeSessionCookie(official.token, config.login.ttlSec, config.login.cookieSecure)];
      if (completed.identity.sessionId) {
        cookies.push(IDENTITY.identitySessionCookie(
          completed.identity.sessionId,
          config.login.cookieSecure,
          config.login.ttlSec,
        ));
      }
      stage = "redirect_complete";
      redirect(res, 303, returnTo, { "set-cookie": cookies });
      record("ok");
      return;
    } catch (error) {
      const publicCode = publicIdentityFailure(error, url.searchParams.get("error"));
      if (error instanceof IdentityStageError) {
        stage = error.stage;
        record("failed", publicCode, error.upstreamStatusClass);
      } else {
        record("failed", publicCode);
      }
      const target = new URL(returnTo, "https://official.invalid");
      target.searchParams.set("auth_error", publicCode);
      return redirect(res, 303, `${target.pathname}${target.search}`);
    }
  }

  if (req.method === "GET" && path === "/api/auth/logout") {
    HOME?.revoke(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    const logout = IDENTITY?.logoutUrl(cookieFrom(req.headers.cookie, IDENTITY_SESSION_COOKIE))
      ?? config.identity?.logoutReturnUri ?? "/";
    return redirect(res, 303, logout, {
      "set-cookie": [
        clearedHomeSessionCookie(config.login.cookieSecure),
        ...(IDENTITY ? [IDENTITY.clearedIdentitySessionCookie(config.login.cookieSecure)] : []),
      ],
    });
  }

  if (req.method === "GET" && path === "/api/home") {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) {
      return send(res, 401, {
        error: "official_session_required",
        login_url: identityLoginUrl("/account"),
        // Lets the sign-in page say "new sign-ins are unavailable right now,
        // an OC you already use is not affected" instead of failing silently.
        ...(IDENTITY_UPSTREAM ? { identity_upstream: IDENTITY_UPSTREAM.health.state } : {}),
      });
    }
    return send(res, 200, HOME.home(account.id, config.home.billingMode));
  }

  const cockpitOpen = path.match(/^\/api\/home\/cockpits\/([A-Za-z0-9._~-]+)\/open$/);
  if (req.method === "GET" && cockpitOpen) {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) {
      const login = IDENTITY?.begin(`${path}${url.search}`);
      if (!login) return send(res, 401, { error: "official_session_required" });
      return redirect(res, 302, login);
    }
    try {
      const launch = HOME.cockpitLaunch(account.id, cockpitOpen[1]!);
      const shareId = url.searchParams.get("share_id");
      if (shareId !== null) {
        if (!validShareId(shareId) || [...url.searchParams.keys()].some((key) => key !== "share_id")
            || url.searchParams.getAll("share_id").length !== 1) {
          throw new SharingError(400, "invalid_sharing_query", "A share import requires one valid share ID.");
        }
        if (!SHARING) throw new SharingError(503, "sharing_disabled", "Official sharing is not configured.");
        SHARING.package({ account, instanceId: null }, shareId);
        if (!/^https?:\/\//.test(launch.cockpitPath)) {
          throw new SharingError(409, "share_target_address_unavailable", "This OC has no browser address. Open its client on the computer where it is installed.");
        }
      }
      // Ownership is checked here; the session is the Instance's own business.
      return redirect(res, 303, cockpitStartUrl(launch.cockpitPath, config.home.handoff.issuer, shareId ?? undefined, cockpitOpen[1]!));
    } catch (error) {
      if (error instanceof SharingError) return send(res, error.status, { error: error.code, detail: error.message });
      return sendHomeError(res, error);
    }
  }

  if (req.method === "GET" && path === "/api/home/identity-handoff/keys") {
    if (!HOME_IDENTITY_HANDOFF) return send(res, 404, { error: "home_not_enabled" });
    return send(res, 200, {
      schema: "contextoctopus.identity-handoff-keys/1",
      issuer: HOME_IDENTITY_HANDOFF.signer.issuer,
      keys: [{
        key_id: HOME_IDENTITY_HANDOFF.signer.keyId,
        public_key_pem: HOME_IDENTITY_HANDOFF.signer.publicKeyPem,
      }],
    });
  }

  if (req.method === "GET" && path === "/api/home/identity-handoff") {
    if (!HOME_IDENTITY_HANDOFF || !HOME) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) {
      if (!IDENTITY) return send(res, 503, { error: "identity_provider_not_configured" });
      try {
        const page = homeHandoffLoginPage(`${url.pathname}${url.search}`);
        res.writeHead(200, page.headers);
        res.end(page.body);
      } catch (error) { return sendHomeError(res, error); }
      return;
    }
    const instanceId = url.searchParams.get("instance_id") ?? "";
    const state = url.searchParams.get("state") ?? "";
    const nonce = url.searchParams.get("nonce") ?? "";
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{2,95}$/.test(instanceId)
        || !/^[A-Za-z0-9_-]{32,128}$/.test(state)
        || !/^[A-Za-z0-9_-]{32,128}$/.test(nonce)) {
      return send(res, 400, { error: "invalid_identity_handoff" });
    }
    try {
      const issued = HOME_IDENTITY_HANDOFF.issue(account.id, instanceId, nonce);
      const target = new URL(issued.callbackUrl);
      target.searchParams.set("handoff", issued.token);
      target.searchParams.set("state", state);
      return redirect(res, 303, target.toString(), { "referrer-policy": "no-referrer" });
    } catch (error) {
      return sendHandoffError(res, error, account.email);
    }
  }

  if (req.method === "GET" && path === "/api/home/install-options") {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) return send(res, 401, { error: "official_session_required" });
    return send(res, 200, homeInstallOptions(config.home.installerPublication));
  }

  if (req.method === "POST" && path === "/api/instances/registration-challenges") {
    if (!HOME_CLAIMS) return send(res, 404, { error: "home_not_enabled" });
    if (!acceptMachineJson(req, res)) return;
    try {
      const body = await readBody(req, 8 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)) {
        return send(res, 400, { error: "invalid_registration_challenge" });
      }
      const row = body as Record<string, unknown>;
      if (typeof row.instance_id !== "string" || typeof row.public_key_pem !== "string") {
        return send(res, 400, { error: "invalid_registration_challenge" });
      }
      return send(res, 201, HOME_CLAIMS.challenge(row.instance_id, row.public_key_pem));
    } catch (error) {
      return sendHomeError(res, error);
    }
  }

  if (req.method === "POST" && path === "/api/instances/claims") {
    if (!HOME_CLAIMS) return send(res, 404, { error: "home_not_enabled" });
    if (!acceptMachineJson(req, res)) return;
    try {
      const body = await readBody(req, 12 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)) {
        return send(res, 400, { error: "invalid_instance_registration" });
      }
      const row = body as Record<string, unknown>;
      if (typeof row.challenge_id !== "string" || typeof row.nonce !== "string"
          || typeof row.instance_id !== "string" || typeof row.instance_name !== "string"
          || typeof row.placement !== "string" || typeof row.cockpit_path !== "string"
          || (row.version !== null && typeof row.version !== "string") || typeof row.proof !== "string") {
        return send(res, 400, { error: "invalid_instance_registration" });
      }
      return send(res, 201, HOME_CLAIMS.register({
        challengeId: row.challenge_id,
        nonce: row.nonce,
        instanceId: row.instance_id,
        instanceName: row.instance_name,
        placement: row.placement as "local" | "recommended_cloud" | "existing_server",
        version: row.version,
        cockpitPath: row.cockpit_path,
        proof: row.proof,
      }));
    } catch (error) {
      return sendHomeError(res, error);
    }
  }

  const instanceClaimExchange = path.match(/^\/api\/instances\/claims\/([A-Za-z0-9_-]+)\/exchange$/);
  if (req.method === "POST" && instanceClaimExchange) {
    if (!HOME_CLAIMS) return send(res, 404, { error: "home_not_enabled" });
    if (!acceptMachineJson(req, res)) return;
    try {
      const body = await readBody(req, 8 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)) {
        return send(res, 400, { error: "invalid_claim_exchange" });
      }
      const row = body as Record<string, unknown>;
      if (typeof row.claim_secret !== "string" || typeof row.request_nonce !== "string"
          || typeof row.requested_at !== "string" || typeof row.proof !== "string") {
        return send(res, 400, { error: "invalid_claim_exchange" });
      }
      return send(res, 200, HOME_CLAIMS.exchange({
        claimId: instanceClaimExchange[1]!,
        claimSecret: row.claim_secret,
        requestNonce: row.request_nonce,
        requestedAt: row.requested_at,
        proof: row.proof,
      }));
    } catch (error) {
      return sendHomeError(res, error);
    }
  }

  const instanceActivation = path.match(/^\/api\/instances\/([A-Za-z0-9._~-]+)\/activation$/);
  if (req.method === "POST" && instanceActivation) {
    if (!HOME_MACHINE_ACTIVATION) return send(res, 404, { error: "activation_not_enabled" });
    if (!acceptMachineJson(req, res)) return;
    try {
      const body = await readBody(req, 8 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)) {
        return send(res, 400, { error: "invalid_activation_request" });
      }
      const row = body as Record<string, unknown>;
      if (Object.keys(row).some((key) => !["request_nonce", "requested_at", "proof"].includes(key))
          || typeof row.request_nonce !== "string" || typeof row.requested_at !== "string"
          || typeof row.proof !== "string") {
        return send(res, 400, { error: "invalid_activation_request" });
      }
      return send(res, 200, HOME_MACHINE_ACTIVATION.refresh({
        instanceId: instanceActivation[1]!,
        requestNonce: row.request_nonce,
        requestedAt: row.requested_at,
        proof: row.proof,
      }));
    } catch (error) {
      return sendHomeError(res, error);
    }
  }

  if (path.startsWith("/api/home/checkouts") || path.startsWith("/api/home/instances/")
      || path.startsWith("/api/home/claims/")) {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) return send(res, 401, { error: "official_session_required" });

    if (req.method === "POST" && (path === "/api/home/claims/preview" || path === "/api/home/claims/accept")) {
      if (!HOME_CLAIMS) return send(res, 404, { error: "home_not_enabled" });
      if (!acceptHomeMutation(req, res)) return;
      try {
        const body = await readBody(req, 1_024);
        if (body == null || typeof body !== "object" || Array.isArray(body)
            || typeof (body as Record<string, unknown>).code !== "string") {
          return send(res, 400, { error: "invalid_claim_code" });
        }
        const code = (body as Record<string, unknown>).code as string;
        return send(res, 200, path.endsWith("/accept")
          ? HOME_CLAIMS.accept(account.id, code)
          : HOME_CLAIMS.preview(code));
      } catch (error) {
        return sendHomeError(res, error);
      }
    }

    if (req.method === "POST" && path === "/api/home/checkouts") {
      if (!HOME_BILLING) return send(res, 404, { error: "preview_billing_not_enabled" });
      if (!acceptHomeMutation(req, res)) return;
      try {
        const body = await readBody(req, 8 * 1024);
        if (body == null || typeof body !== "object" || Array.isArray(body)) {
          return send(res, 400, { error: "invalid_checkout", detail: "Checkout body must be an object." });
        }
        const row = body as Record<string, unknown>;
        if (typeof row.instance_id !== "string" || typeof row.target_plan_id !== "string"
            || typeof row.catalog_version !== "number" || typeof row.idempotency_key !== "string"
            || typeof row.return_to !== "string"
            || (row.simulation !== undefined && typeof row.simulation !== "string")) {
          return send(res, 400, { error: "invalid_checkout", detail: "Checkout fields are incomplete." });
        }
        const checkout = HOME_BILLING.create(account.id, {
          instanceId: row.instance_id,
          targetPlanId: row.target_plan_id as "free" | "personal_pro" | "enterprise",
          catalogVersion: row.catalog_version,
          idempotencyKey: row.idempotency_key,
          returnTo: row.return_to,
          simulation: row.simulation as "success" | "failure" | "delayed" | undefined,
        });
        return send(res, 201, checkout);
      } catch (error) {
        return sendHomeError(res, error);
      }
    }

    const checkoutRoute = path.match(/^\/api\/home\/checkouts\/([A-Za-z0-9_-]+)$/);
    if (req.method === "GET" && checkoutRoute) {
      if (!HOME_BILLING) return send(res, 404, { error: "preview_billing_not_enabled" });
      try {
        return send(res, 200, HOME_BILLING.get(account.id, checkoutRoute[1]!));
      } catch (error) {
        return sendHomeError(res, error);
      }
    }

    const checkoutAction = path.match(
      /^\/api\/home\/checkouts\/([A-Za-z0-9_-]+)\/(complete-preview|cancel)$/,
    );
    if (req.method === "POST" && checkoutAction) {
      if (!HOME_BILLING) return send(res, 404, { error: "preview_billing_not_enabled" });
      if (!acceptHomeMutation(req, res)) return;
      try {
        const body = await readBody(req, 1_024);
        if (body == null || typeof body !== "object" || Array.isArray(body)
            || Object.keys(body as Record<string, unknown>).length !== 0) {
          return send(res, 400, { error: "empty_body_required" });
        }
        const checkout = checkoutAction[2] === "complete-preview"
          ? HOME_BILLING.complete(account.id, checkoutAction[1]!)
          : HOME_BILLING.cancel(account.id, checkoutAction[1]!);
        return send(res, 200, checkout);
      } catch (error) {
        return sendHomeError(res, error);
      }
    }

    const activationRoute = path.match(
      /^\/api\/home\/instances\/([A-Za-z0-9._~-]+)\/activation$/,
    );
    if (req.method === "GET" && activationRoute) {
      if (!HOME_BILLING) return send(res, 404, { error: "preview_billing_not_enabled" });
      try {
        return send(res, 200, HOME_BILLING.activation(account.id, activationRoute[1]!));
      } catch (error) {
        return sendHomeError(res, error);
      }
    }

    const componentsRoute = path.match(
      /^\/api\/home\/instances\/([A-Za-z0-9._~-]+)\/components$/,
    );
    if (req.method === "POST" && componentsRoute) {
      if (!acceptHomeMutation(req, res)) return;
      try {
        const body = await readBody(req, 2 * 1024);
        if (body == null || typeof body !== "object" || Array.isArray(body)) {
          return send(res, 400, { error: "invalid_components", detail: "Component settings must be an object." });
        }
        const row = body as Record<string, unknown>;
        if (Object.keys(row).some((key) => !["expected_revision", "enabled_components"].includes(key))
            || typeof row.expected_revision !== "number" || !Array.isArray(row.enabled_components)
            || !row.enabled_components.every((component) => typeof component === "string")) {
          return send(res, 400, { error: "invalid_components", detail: "Component settings are incomplete." });
        }
        return send(res, 200, HOME.updateComponents(
          account.id,
          componentsRoute[1]!,
          row.expected_revision,
          row.enabled_components as ("core" | "projects" | "work" | "expert_teams")[],
        ));
      } catch (error) {
        return sendHomeError(res, error);
      }
    }
  }

  return send(res, 404, { error: "not_found" });
}

const server = createServer((req, res) => {
  handle(req, res).catch(() => {
    if (!res.headersSent) send(res, 500, { error: "internal" });
    else res.end();
  });
});

// Stop cleanly within Docker's grace period: idle keep-alive connections must
// not hold the process past `stop_grace_period` and turn a stop into SIGKILL.
let shuttingDown = false;
function shutdown(): void {
  if (shuttingDown) return;
  shuttingDown = true;
  server.close((error) => process.exit(error ? 1 : 0));
  const closeIdle = setTimeout(() => server.closeIdleConnections(), 2_000);
  closeIdle.unref();
  const forceClose = setTimeout(() => {
    server.closeAllConnections();
    process.exit(1);
  }, 25_000);
  forceClose.unref();
}

process.once("SIGTERM", shutdown);
process.once("SIGINT", shutdown);

server.listen(config.port, config.host, () => {
  IDENTITY_UPSTREAM?.start(config.network.upstreamProbeIntervalMs);
  console.log(`contextoctopus official identity ${config.host}:${config.port} · WorkOS=${IDENTITY ? "on" : "off"} · Home=${HOME ? "on" : "off"}`);
});
