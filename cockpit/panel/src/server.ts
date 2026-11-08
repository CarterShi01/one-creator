import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { randomBytes } from "node:crypto";
import { config, envStr } from "./config.js";
import { enrolledMachines, onboardingSetup, optionalAdapterCatalog, type ClientCredentialRow } from "./runtime-onboarding.js";
import { readAgentSetup } from "./agent-setup.js";
import { agentCenterPage } from "./agent-center.js";
import { readTeamTreeSnapshot } from "./team-tree.js";
import { TeamTreeActorMismatch } from "../../contract/team-tree.js";
import type { EnrolledMachine, RuntimeOnboarding } from "../../contract/runtime-onboarding.js";
import type { RuntimeCenterPage } from "../../contract/runtime-center.js";
import { createOidcProvider, type OidcHttpResponse } from "./oidc-provider.js";
import { resolve, tokenFrom } from "../../shared/admission.js";
import {
  SESSION_COOKIE,
  clearedCookie,
  cookieFrom,
  sessionCookie,
} from "./session.js";
import {
  principalOf,
  hasPermission,
  type AccountUser,
  type Principal,
} from "./principal.js";
import { fetchOcApp, postOcApp, tunnelOptions, TunnelRejected, TunnelUnreachable } from "./tunnel.js";
import {
  assembleAuthorityReadSet,
  spaceObjectResources,
  type ExperienceResource,
  type SpaceResourceKind,
} from "./experience/assemble.js";
import { accountApiOptions, accountRequest, AccountApiError, AccountApiUnreachable } from "./account-api.js";
import {
  IDENTITY_SESSION_COOKIE,
  publicIdentityFailure,
  WorkosIdentityClient,
} from "./identity-client.js";
import { HomeHandoffIdentityClient } from "./home-handoff-client.js";
import { homeCatalog } from "./home/catalog.js";
import { ActivationSigner, InstanceActivationExchange } from "./home/activation.js";
import { PreviewBillingService } from "./home/billing.js";
import { HomeDomainError } from "./home/errors.js";
import { InstanceClaimService } from "./home/claim.js";
import { FileHomeRepository } from "./home/file-store.js";
import { homeMutationRejection } from "./home/http.js";
import { handleNativeAuth, NativeAuthService } from "./home/native-auth.js";
import { existingHomeHandoffLogin, homeHandoffLoginPage } from "./home/handoff-login.js";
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
import { boundedText, resourcePath, MAX_RESOURCE_WRITE_BYTES,
  projectIntentReadRequest, projectResourceReadRequest } from "./authority.js";
import {
  acceptCronAction,
  buildCronJobDetail,
  buildCronRunDetail,
  buildCronRuns,
  cronActionRef,
  cronActionToolCall,
  isCronJobId,
  isCronRunFilename,
} from "./cron.js";
import { accept } from "./intents.js";
import {
  acceptRecordSource,
  intentRecord,
  persistRecord,
  verifyRecordRetry,
} from "./records.js";
import type { AuditStatus, RecordAppendRequest } from "../../contract/receipt.js";
import type { Intent } from "../../contract/intent.js";
import type { AuthorityReadSet } from "../../contract/authority-read.js";
import { actionFlowsFor } from "./actions/registry.js";
import { acceptCapture, captureToolCall } from "./actions/capture.js";
import { NAV_KEYS, type NavKey } from "../../contract/surface.js";
import {
  acceptTaskMutation,
  normalizeTask,
  projectTaskPage,
  taskBoardColumn,
  taskDag,
  taskRecordPage,
  taskMutationTarget,
} from "./project-tasks.js";
import { loadRoleMap, withServedRuntime } from "./role-map.js";
import {
  automationPageOf,
  createOptionsOf,
  notebookPageOf,
  overviewOf,
  resourcePageOf,
  spacePageOf,
  systemPageOf,
} from "./experience.js";
import { messagePage, messageView } from "./messages.js";
import { relayNotifications } from "./notifications.js";
import { notebookCaptureResult, notebookReadResult } from "./notebook.js";
import { mobileNextWorkPage } from "./mobile-next.js";
import {
  acceptResidentAutomationAction,
  residentActionCall,
  residentAutomation,
  residentAutomationPage,
  residentConnectionsPage,
  residentRunOutput,
  residentRunPage,
  validResidentRef,
} from "./resident.js";

/**
 * The cockpit panel service: one of two services, the other being `gateway/`, the
 * public hand-facing gateway — separate processes, never importing each other.
 * The split is by audience: this one serves the founder's browser, `gateway`
 * serves hands on any machine.
 *
 * API contract:
 *   GET  /api/{overview,work,space,...} → bounded resource projections
 *   Omnigent Agent/Session traffic is browser-direct through the Workbench;
 *   this service deliberately exposes no runtime relay.
 *   POST /api/intent   → { id, state:"applied", result }, taking effect
 *                        immediately through the tunnel; a failure fails
 *                        honestly, with no bus wait queue
 *   POST /api/records/retry → retries only this process's HMAC-bound
 *                        metadata-only receipts
 * Every successful answer/change/card write carries an audit status of
 * recorded|pending; an audit failure never rewrites a business result that
 * already happened.
 * Admission surface: GET /api/me and the WorkOS AuthKit redirect loop.
 *
 * Zero dependencies (node: built-ins only): this runs on a public machine, and
 * one fewer package is one less supply-chain attack surface.
 */

/** A process-level signing key for draft confirmations. A restart invalidates old
 * drafts rather than introducing a database or a second source of truth. */
const interactionSecret = randomBytes(32);

const TUNNEL = tunnelOptions();
const ACCOUNT_API = accountApiOptions();
const OIDC = createOidcProvider(config.oidc);
const IDENTITY = config.identity ? new WorkosIdentityClient(config.identity) : null;
const PRIVATE_IDENTITY = config.handoffIdentity
  ? new HomeHandoffIdentityClient(config.handoffIdentity) : null;
const HOME_REPOSITORY = config.home ? new FileHomeRepository(config.home.stateDir) : null;
const HOME = HOME_REPOSITORY ? new HomeService(HOME_REPOSITORY) : null;
const NATIVE_AUTH = HOME_REPOSITORY ? new NativeAuthService(HOME_REPOSITORY) : null;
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

function identityLoginUrl(returnTo?: string): string | null {
  if (!IDENTITY && !PRIVATE_IDENTITY) return null;
  return returnTo
    ? `/api/auth/start?return_to=${encodeURIComponent(returnTo)}`
    : "/api/auth/start";
}
function publicPrincipal(principal: Principal): {
  kind: Principal["kind"]; id: string; permissions: string[];
  identity: { email: string; display_name: string } | null;
  permission_revision: number; access_revision: number;
} {
  return {
    kind: principal.kind, id: principal.id,
    identity: principal.identity ? {
      email: principal.identity.email,
      display_name: principal.identity.displayName,
    } : null,
    permissions: principal.permissions,
    permission_revision: principal.permissionRevision,
    access_revision: principal.accessRevision,
  };
}

async function runtimeOnboardingPage(
  principal: Principal,
  tolerateProviderFailure = false,
): Promise<RuntimeOnboarding> {
  const ocUrl = envStr("OC_PANEL_PUBLIC_URL", "");
  const providerUrl = envStr("OC_OMNIGENT_WORKBENCH_URL", "");
  const adapters = await optionalAdapterCatalog(
    () => fetchOcApp("/v1/hands/agent-adapters", tunnelAs(principal)),
  );
  const setup = onboardingSetup(ocUrl, providerUrl, adapters);
  try {
    const observation = await fetchOcApp(
      "/v1/hands/onboarding",
      tunnelAs(principal),
    ) as Omit<RuntimeOnboarding, "setup" | "machines"> | null;
    if (!observation) throw new Error("runtime_onboarding_not_deployed");
    // Admission is Account truth and Hosts are Provider truth. Composing them
    // here keeps an admitted Machine listed while the Provider is unreadable.
    let machines: EnrolledMachine[] | null = null;
    try {
      const credentials = await accountRequest(
        "/v1/account/hands", "GET", ACCOUNT_API, undefined, principal.credential,
      );
      machines = enrolledMachines(
        (credentials?.hands ?? []) as ClientCredentialRow[],
        observation.hosts ?? [],
        observation.availability === "available" && !observation.error,
        ocUrl,
        providerUrl,
      );
    } catch { machines = null; }
    return { ...observation, machines, setup };
  } catch (error) {
    if (!tolerateProviderFailure) throw error;
    return {
      schema_version: "oc.runtime-onboarding/1",
      inventory_scope: "oc_configured_provider",
      availability: "unavailable",
      observed_at: null,
      owner_ref: `principal://${principal.id}`,
      error: {
        code: "runtime_onboarding_unavailable",
        message: error instanceof Error ? error.message : String(error),
      },
      hosts: [],
      machines: null,
      setup,
    };
  }
}

/**
 * A session backed by the private-side user table → a Principal.
 *
 * Two steps: verify the signature to extract the claim (a pure function), then
 * check the epoch is still current — this is where kicking a user out lands.
 * Every request is revalidated against Account and Authorization. This avoids
 * a browser-edge cache extending a suspension, role change, or project
 * revocation after the authority revision has advanced.
 */
/**
 * Which projects this user can see.
 *
 * The truth source is the project declaration layer's `members`, reverse-indexed
 * at read time. This replaces an env list that needed a restart to change and
 * was a second copy of the declaration layer's own truth.
 *
 * Unavailable fails closed rather than guessing: stale scope is a privilege
 * escalation, while a temporary authentication failure is recoverable.
 */
async function accountPrincipal(cookie: string | null): Promise<Principal | null> {
  if (!cookie?.startsWith("oc1.")) return null;
  try {
    const doc = await accountRequest("/v1/account/self", "GET", ACCOUNT_API, undefined, cookie);
    if (doc.ok !== true || doc.account == null || typeof doc.account !== "object") return null;
    const row = doc.account as Record<string, unknown>;
    if (typeof row.id !== "string" || (row.role !== "owner" && row.role !== "member")) return null;
    const identity = doc.identity != null && typeof doc.identity === "object"
      ? doc.identity as Record<string, unknown> : null;
    const user: AccountUser = {
      id: row.id,
      ...(identity && typeof identity.email === "string"
        ? { identity: {
            email: identity.email,
            displayName: typeof identity.display_name === "string" ? identity.display_name : "",
          } }
        : {}),
      role: row.role,
      session_epoch: typeof row.session_epoch === "number" ? row.session_epoch : 1,
      effective_permissions: Array.isArray(row.effective_permissions)
        ? row.effective_permissions.filter((value): value is string => typeof value === "string") : [],
      permission_revision: typeof row.permission_revision === "number" ? row.permission_revision : 1,
      access_revision: typeof row.access_revision === "number" ? row.access_revision : 0,
    };
    const projects = Array.isArray(doc.projects)
      ? doc.projects.filter((project): project is string => typeof project === "string")
      : [];
    return principalOf(user, projects, cookie);
  } catch (error) {
    // An unreachable Account authority is not evidence that a signed session
    // expired. Keep admission fail-closed, but preserve the operational truth
    // so the client can reconnect instead of erasing the user's session state.
    if (error instanceof AccountApiUnreachable) throw error;
    return null;
  }
}

/**
 * Which tunnel this request should use, carrying the caller's identity.
 *
 * Deliberately passed explicitly on every call rather than stashed in a
 * module-level constant: the panel is a concurrent server, and module-level
 * mutable state is a cross-tenant leak. The same discipline as the private
 * side's contextvar, expressed here as an explicit parameter.
 */
function tunnelAs(principal: Principal | null) {
  return { ...TUNNEL, bearer: principal?.credential ?? "" };
}

async function appendAudit(record: RecordAppendRequest, principal: Principal): Promise<AuditStatus> {
  const audit = await persistRecord(
    record,
    interactionSecret,
    (payload) => postOcApp("/v1/receipts", payload as unknown as Record<string, unknown>,
      tunnelAs(principal)),
  );
  return audit;
}

async function scheduleTool(operation: string, args: Record<string, unknown>, principal: Principal): Promise<Record<string, unknown>> {
  if (!hasPermission(principal, "schedule.manage")) return { ok: false, error: { code: "permission-required", message: "schedule.manage" } };
  try {
    const reads = new Set(["list", "get", "runs", "output"]);
    if (reads.has(operation)) {
      const query = new URLSearchParams(Object.entries(args).filter(([, value]) => value != null)
        .map(([key, value]): [string, string] => [key, String(value)]));
      return await fetchOcApp(`/v1/schedule/${operation}${query.size ? `?${query}` : ""}`,
        tunnelAs(principal)) as Record<string, unknown>;
    }
    return await postOcApp(`/v1/schedule/${operation}`, args, tunnelAs(principal)) as Record<string, unknown>;
  }
  catch (error) {
    if (error instanceof TunnelUnreachable) throw error;
    const status = (error as Error & { status?: number }).status;
    return { ok: false, error: { code: status === 404 ? "not-found" : "schedule-rejected", message: String((error as Error).message) } };
  }
}
/** Request-time composition for one browser resource. No cross-request data cache. */
async function readAuthorityResources(
  principal: Principal,
  resources: readonly ExperienceResource[],
): Promise<AuthorityReadSet> {
  if (!TUNNEL.appUrl) throw new TunnelUnreachable("OC_APP_BASE_URL 或 Cockpit Backend 未配置");
  return assembleAuthorityReadSet(
    tunnelAs(principal),
    new Set(principal.permissions),
    new Set(resources),
  );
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
    // the panel and this service deploy same-origin; cross-origin is not opened
    "x-content-type-options": "nosniff",
    ...extraHeaders,
  });
  res.end(payload);
}

function sendOidc(res: ServerResponse, response: OidcHttpResponse): void {
  if (response.body === undefined) {
    res.writeHead(response.status, response.headers ?? {});
    res.end();
    return;
  }
  send(res, response.status, response.body, response.headers);
}

async function readTextBody(req: IncomingMessage, limit = 64 * 1024): Promise<string> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > limit) throw new Error("请求体过大");
    chunks.push(chunk as Buffer);
  }
  return Buffer.concat(chunks).toString("utf8");
}

async function readBody(req: IncomingMessage, limit = 64 * 1024): Promise<unknown> {
  const text = await readTextBody(req, limit);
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

async function applyIntent(intent: Intent, principal: Principal): Promise<unknown> {
  // A deliberate Panel submission is the human confirmation boundary.  Every
  // Every declaration target below has a native OC App authority; the retired host
  // approval-binding shim is therefore not part of this path.
  if (intent.target === "resource") {
    return postOcApp("/v1/project-resources/append", {
      subject_ref: `project://${intent.slug}`,
      destination: intent.destination ?? "resources/notes.md",
      body: intent.content, title: intent.title,
    }, tunnelAs(principal));
  }
  if (intent.target === "project") {
    return postOcApp("/v1/projects", {
      slug: intent.slug, title: intent.title ?? intent.slug,
      description: intent.content, parent: intent.parent, tags: intent.tags ?? [],
    }, tunnelAs(principal));
  }
  if (intent.target === "team") {
    return postOcApp("/v1/team/drafts", {
      kind: intent.scope === "role" ? "role_candidate" : "scope_change",
      title: intent.title ?? `${intent.scope}:${intent.slug}`,
      reason: "cockpit 提交的 team 声明变更;按新架构先进入候选审批队列。",
      effect: "批准后经 team_upsert 写入 Team/Capability 声明源并运行 validate_roster。",
      name: intent.slug,
      target_scope: intent.scope,
      body: intent.content,
      project: "one-creator",
    }, tunnelAs(principal));
  }
  throw new Error(`unsupported native intent target: ${intent.target}`);
}

function evidenceFor(intent: Intent): { label: string; href: string }[] {
  const slug = intent.slug ?? "unknown";
  if (intent.target === "resource") return [{ label: `${slug} 项目资源`, href: `project://${slug}/context/${intent.destination ?? "resources/notes.md"}` }];
  if (intent.target === "project") return [{ label: `${slug} 项目`, href: `project://${slug}` }];
  const href = intent.scope === "role"
    ? "repo://one-creator/oc_app/capabilities/team/profiles"
    : "repo://one-creator/capability/core/catalog.yaml";
  return [{ label: `${slug} 团队声明`, href }];
}

async function applyCheckedIntent(intent: Intent, principal: Principal): Promise<unknown> {
  if (!TUNNEL.appUrl) throw new TunnelUnreachable("OC_APP_BASE_URL 未配置");
  const result = await applyIntent(intent, principal);
  // The declaration layer is shared, so a change by anyone should be visible to
  // everyone — the whole table invalidates, not just the caller's row. Unlike
  // owner-scoped business resources, deliberately.
  return result;
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const path = url.pathname;

  if (path === "/api/setup") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" }, { allow: "GET" });
    if (url.search) return send(res, 400, { error: "setup_query_not_allowed" });
    try {
      return send(res, 200, await readAgentSetup(TUNNEL.appUrl, envStr("OC_PANEL_PUBLIC_URL", "")));
    } catch {
      return send(res, 503, { error: "setup_unavailable",
        detail: "The selected OC installation contract is unavailable. Do not invent installer commands." });
    }
  }

  if (path === "/api/health") {
    return send(res, 200, {
      ok: true,
      // This endpoint is public. Report readiness without disclosing the
      // deployment-local OC App address (often a Tailnet or RFC1918 URL).
      facade: config.appBaseUrl ? "configured" : "missing",
      home: HOME ? "ready" : "disabled",
    });
  }

  if (req.method === "GET" && path === "/api/home/catalog") {
    return send(res, 200, homeCatalog());
  }

  if (OIDC && req.method === "GET"
    && path === `${new URL(OIDC.issuer).pathname}/.well-known/openid-configuration`) {
    return sendOidc(res, OIDC.discovery());
  }
  if (OIDC && req.method === "GET" && path === OIDC.jwksPath) {
    return sendOidc(res, OIDC.jwks());
  }
  if (OIDC && req.method === "POST" && path === OIDC.tokenPath) {
    const contentType = String(req.headers["content-type"] ?? "").split(";", 1)[0]?.trim();
    if (contentType !== "application/x-www-form-urlencoded") {
      return sendOidc(res, { status: 415, body: { error: "invalid_request" } });
    }
    return sendOidc(res, OIDC.token(new URLSearchParams(await readTextBody(req))));
  }

  if (NATIVE_AUTH && HOME && config.home && await handleNativeAuth(req, res, url, {
    service: NATIVE_AUTH, home: HOME, officialOrigin: new URL(config.home.handoff.issuer).origin,
    ttlSec: config.login.ttlSec, secure: config.login.cookieSecure,
  })) return;

  if (req.method === "GET" && path === "/api/auth/start") {
    if (HOME && HOME_IDENTITY_HANDOFF) {
      try {
        const resumed = existingHomeHandoffLogin(url.searchParams.get("return_to"),
          cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE), HOME, HOME_IDENTITY_HANDOFF);
        if (resumed) {
          res.writeHead(303, { location: resumed, "cache-control": "no-store", "referrer-policy": "no-referrer" });
          res.end();
          return;
        }
      } catch (error) { return sendHomeError(res, error); }
    }
    const target = IDENTITY?.begin(url.searchParams.get("return_to"))
      ?? PRIVATE_IDENTITY?.begin(url.searchParams.get("return_to"));
    if (!target) return send(res, 503, { error: "identity_provider_not_configured" });
    res.writeHead(302, { location: target, "cache-control": "no-store" });
    res.end();
    return;
  }

  if (req.method === "GET" && path === "/api/auth/callback") {
    if (PRIVATE_IDENTITY) {
      let returnTo = "/cockpit";
      try {
        if (url.searchParams.has("error")) throw new Error("identity_handoff_failed");
        const completed = PRIVATE_IDENTITY.complete(
          url.searchParams.get("handoff") ?? "",
          url.searchParams.get("state") ?? "",
        );
        returnTo = completed.returnTo;
        const admitted = await accountRequest(
          "/v1/account/identity-session", "POST", ACCOUNT_API,
          PRIVATE_IDENTITY.assertion(completed.identity), null,
        );
        if (typeof admitted.session_token !== "string") {
          throw new Error("account_session_missing");
        }
        res.writeHead(303, {
          location: returnTo,
          "cache-control": "no-store",
          "set-cookie": [sessionCookie(admitted.session_token, config.login)],
        });
        res.end();
        return;
      } catch (error) {
        const target = new URL(returnTo, "https://panel.invalid");
        target.searchParams.set(
          "auth_error",
          error instanceof AccountApiError && error.code === "identity_not_linked"
            ? "identity_not_linked" : "sign_in_failed",
        );
        res.writeHead(303, {
          location: `${target.pathname}${target.search}`,
          "cache-control": "no-store",
        });
        res.end();
        return;
      }
    }
    if (!IDENTITY) return send(res, 503, { error: "identity_provider_not_configured" });
    let returnTo = "/account";
    try {
      if (url.searchParams.has("error")) throw new Error("identity_authorization_failed");
      const completed = await IDENTITY.complete(
        url.searchParams.get("code") ?? "",
        url.searchParams.get("state") ?? "",
        {
          ipAddress: req.socket.remoteAddress,
          userAgent: String(req.headers["user-agent"] ?? "").slice(0, 1_000),
        },
      );
      returnTo = completed.returnTo;
      const official = HOME?.signIn({
        issuer: completed.identity.issuer,
        subject: completed.identity.subject,
        email: completed.identity.email,
        displayName: completed.identity.display_name,
      }, config.login.ttlSec) ?? null;
      const cookies: string[] = [];
      if (official) {
        cookies.push(homeSessionCookie(
          official.token,
          config.login.ttlSec,
          config.login.cookieSecure,
        ));
      }

      try {
        const admitted = await accountRequest(
          "/v1/account/identity-session", "POST", ACCOUNT_API,
          IDENTITY.assertion(completed.identity), null,
        );
        if (typeof admitted.session_token !== "string") {
          throw new Error("account_session_missing");
        }
        cookies.push(sessionCookie(admitted.session_token, config.login));
        if (official && config.home?.bootstrapInstance) {
          HOME?.ensureConfiguredInstance(official.account.id, config.home.bootstrapInstance);
        }
      } catch (error) {
        // Official Home is the product entry point. A user who is not yet a
        // member of this particular private Instance must still be able to
        // choose a placement and install or claim their own Instance.
        if (!official) throw error;
      }
      if (completed.identity.sessionId) {
        cookies.push(IDENTITY.identitySessionCookie(
          completed.identity.sessionId,
          config.login.cookieSecure,
          config.login.ttlSec,
        ));
      }
      res.writeHead(303, {
        location: returnTo,
        "cache-control": "no-store",
        "set-cookie": cookies,
      });
      res.end();
      return;
    } catch (error) {
      const target = new URL(returnTo, "https://panel.invalid");
      target.searchParams.set(
        "auth_error",
        error instanceof AccountApiError && error.code === "identity_not_linked"
          ? "identity_not_linked"
          : publicIdentityFailure(error, url.searchParams.get("error")),
      );
      res.writeHead(303, {
        location: `${target.pathname}${target.search}`,
        "cache-control": "no-store",
      });
      res.end();
      return;
    }
  }

  if (req.method === "GET" && path === "/api/auth/logout") {
    const homeToken = cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE);
    HOME?.revoke(homeToken);
    const identityCookie = cookieFrom(req.headers.cookie, IDENTITY_SESSION_COOKIE);
    const logout = IDENTITY?.logoutUrl(identityCookie)
      ?? PRIVATE_IDENTITY?.logoutUrl()
      ?? config.identity?.logoutReturnUri ?? "/";
    const cookies = [
      clearedCookie(config.login),
      clearedHomeSessionCookie(config.login.cookieSecure),
      ...(IDENTITY ? [IDENTITY.clearedIdentitySessionCookie(config.login.cookieSecure)] : []),
    ];
    res.writeHead(303, {
      location: logout,
      "cache-control": "no-store",
      "set-cookie": cookies,
    });
    res.end();
    return;
  }

  if (req.method === "GET" && path === "/api/home") {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) {
      return send(res, 401, {
        error: "official_session_required",
        login_url: IDENTITY ? identityLoginUrl("/account") : null,
      });
    }
    return send(res, 200, HOME.home(account.id, config.home.billingMode));
  }

  const cockpitOpen = path.match(/^\/api\/home\/cockpits\/([A-Za-z0-9._~-]+)\/open$/);
  if (req.method === "GET" && cockpitOpen) {
    if (!HOME || !config.home) return send(res, 404, { error: "home_not_enabled" });
    const account = HOME.authenticate(cookieFrom(req.headers.cookie, HOME_SESSION_COOKIE));
    if (!account) {
      const returnTo = `${path}${url.search}`;
      const login = IDENTITY?.begin(returnTo);
      if (!login) return send(res, 401, { error: "official_session_required" });
      res.writeHead(302, { location: login, "cache-control": "no-store" });
      res.end();
      return;
    }
    try {
      const launch = HOME.cockpitLaunch(account.id, cockpitOpen[1]);
      const destination = new URL(launch.cockpitPath, config.home.handoff.issuer);
      const sameOrigin = destination.origin === new URL(config.home.handoff.issuer).origin;
      if (!sameOrigin || !IDENTITY) {
        res.writeHead(303, { location: destination.toString(), "cache-control": "no-store" });
        res.end();
        return;
      }
      const admitted = await accountRequest(
        "/v1/account/identity-session", "POST", ACCOUNT_API,
        IDENTITY.assertion({
          issuer: launch.identity.issuer,
          subject: launch.identity.subject,
          email: launch.identity.email,
          display_name: launch.identity.displayName,
          sessionId: null,
        }), null,
      );
      if (typeof admitted.session_token !== "string") throw new Error("account_session_missing");
      res.writeHead(303, {
        location: `${destination.pathname}${destination.search}${destination.hash}`,
        "cache-control": "no-store",
        "set-cookie": [sessionCookie(admitted.session_token, config.login)],
      });
      res.end();
      return;
    } catch (error) {
      if (error instanceof HomeDomainError) return sendHomeError(res, error);
      const target = new URL("/cockpit", "https://panel.invalid");
      target.searchParams.set(
        "auth_error",
        error instanceof AccountApiError && error.code === "identity_not_linked"
          ? "identity_not_linked" : "sign_in_failed",
      );
      res.writeHead(303, {
        location: `${target.pathname}${target.search}`,
        "cache-control": "no-store",
      });
      res.end();
      return;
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
      res.writeHead(303, { location: target.toString(), "cache-control": "no-store" });
      res.end();
      return;
    } catch (error) {
      return sendHomeError(res, error);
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
        claimId: instanceClaimExchange[1],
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
        instanceId: instanceActivation[1],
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
        return send(res, 200, HOME_BILLING.get(account.id, checkoutRoute[1]));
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
          ? HOME_BILLING.complete(account.id, checkoutAction[1])
          : HOME_BILLING.cancel(account.id, checkoutAction[1]);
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
        return send(res, 200, HOME_BILLING.activation(account.id, activationRoute[1]));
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
          componentsRoute[1],
          row.expected_revision,
          row.enabled_components as ("core" | "projects" | "work" | "expert_teams")[],
        ));
      } catch (error) {
        return sendHomeError(res, error);
      }
    }
  }

  const wantsLogin = true;
  const cookie = cookieFrom(req.headers.cookie, SESSION_COOKIE);
  let principal: Principal | null;
  try {
    principal = await accountPrincipal(cookie);
    if (principal === null && config.loginBypass && config.bypassCredential) {
      // Test-only bypass still resolves through the live Account projection; the
      // Panel never carries a second copy of the permission catalog.
      principal = await accountPrincipal(config.bypassCredential);
    }
  } catch (error) {
    if (error instanceof AccountApiUnreachable) {
      return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
    }
    return send(res, 502, { error: "account_projection_unavailable" });
  }

  if (OIDC && req.method === "GET" && path === OIDC.authorizePath) {
    return sendOidc(res, OIDC.authorize(url.searchParams, principal));
  }
  if (OIDC && req.method === "GET" && path === `${new URL(OIDC.issuer).pathname}/resume`) {
    return sendOidc(res, OIDC.resume(
      cookieFrom(req.headers.cookie, OIDC.pendingCookieName),
      principal,
    ));
  }

  // The frontend asks on startup whether login is needed and whether it is
  // already logged in. Unguarded by design (otherwise the login page could never
  // be reached), and it leaks no credentials — only a few booleans and the
  // logged-in user's own name. `bypass` is surfaced here too, so a no-login
  // configuration stays visible on screen rather than being forgotten.
  if (req.method === "GET" && path === "/api/me") {
    return send(res, 200, {
      login_required: !config.loginBypass,
      authed: config.loginBypass || principal !== null,
      user: principal?.id ?? null,
      principal: principal
        ? publicPrincipal(principal)
        : null,
      bypass: config.loginBypass,
      login_url: identityLoginUrl(),
    });
  }

  // Application-layer admission, replacing network-layer admission: a person
  // uses a login session, a machine uses an admission token, either passing
  // lets the request through. Neither being configured means dev mode, handled
  // inside `verify`.
  const token = tokenFrom(req.headers);
  if (principal === null) {
    // machine surface: an admission token → identity. `resolve`, not `verify` —
    // passing still needs to know who
    const identity = await resolve(token, {
      admissionUrl: config.appBaseUrl,
      accessTokens: [],
      guardedElsewhere: true,
    });
    if (identity === null) {
      // the reason must match who is asking: a machine's rejected token needs "token
      // invalid" to be actionable, while "please log in" sends an operator down
      // the wrong path entirely
      return send(res, 401, {
        error: "unauthorized",
        detail: token ? "无效的准入 token" : wantsLogin ? "未登录或会话已过期" : "缺少准入 token",
        login_required: wantsLogin,
      });
    }
    if (identity.user) {
      // this token belongs to a user, so continue as that user
      principal = principalOf(
        {
          id: identity.user, role: "member", session_epoch: 1,
          effective_permissions: [], permission_revision: 0,
          access_revision: 0,
        },
        [],
        token ?? "",
      );
    } else {
      // The old fallback of defaulting unrecognized callers to the founder is
      // removed. It was a convenience for one user and a disaster for several: an
      // unattributed legacy token would gain founder identity outright, able to
      // read and write everything.
      //
      // Now: passing admission without a resolvable identity is rejected, with a
      // clear message on how to fix it. Fail-closed.
      return send(res, 403, {
        error: "unattributed_token",
        detail: "这把准入 token 没有归属用户。请用 `admission.py generate <label> --user <id>` 重新签发。",
      });
    }
  }

  // Browser half of the one-account machine-link flow. Only a logged-in OC
  // browser can inspect the request or mint its short-lived paste-back code.
  // The final machine credential never crosses this browser response.
  const deviceAuthorization = /^\/api\/device-authorizations\/([A-Z2-9]{4}-[A-Z2-9]{4})$/.exec(path);
  if (deviceAuthorization && (req.method === "GET" || req.method === "POST")) {
    try {
      const upstream = `/v1/account/device-authorizations/${deviceAuthorization[1]}`;
      const out = await accountRequest(
        upstream,
        req.method,
        ACCOUNT_API,
        req.method === "POST" ? {} : undefined,
        principal.credential,
      );
      return send(res, 200, out);
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError) return send(res, error.status, { error: error.code });
      return send(res, 502, { error: "device_authorization_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/my-permissions") {
    try {
      const access = await accountRequest(
        "/v1/account/access", "GET", ACCOUNT_API, undefined, principal.credential,
      );
      return send(res, 200, access);
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError) return send(res, error.status, { error: error.code });
      return send(res, 502, { error: "permission_catalog_unavailable" });
    }
  }

  const projectAccess = path.match(/^\/api\/project-access\/([a-z0-9][a-z0-9._-]{0,62})\/members$/);
  if (projectAccess) {
    try {
      const body = req.method === "GET" ? undefined : await readBody(req) as Record<string, unknown>;
      if (!new Set(["GET", "POST", "DELETE"]).has(req.method ?? "")) {
        return send(res, 405, { error: "method_not_allowed" });
      }
      const value = await accountRequest(
        `/v1/account/project-access/${projectAccess[1]}/members`,
        req.method as "GET" | "POST" | "DELETE", ACCOUNT_API, body,
        principal.credential,
      );
      return send(res, 200, value);
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError) return send(res, error.status, { error: error.code });
      return send(res, 502, { error: "project_access_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/workbench/auth/start") {
    if (!OIDC || !config.workbenchAuth) {
      return send(res, 404, { error: "workbench_sso_not_configured" });
    }
    if (!hasPermission(principal, "runtime.workbench")) {
      return send(res, 403, { error: "permission_required", permission: "runtime.workbench" });
    }
    const target = new URL("/auth/login", `${config.workbenchAuth.publicUrl}/`);
    target.searchParams.set("return_to", config.workbenchAuth.completionPath);
    res.writeHead(302, { location: target.toString(), "cache-control": "no-store" });
    res.end();
    return;
  }

  if (path.startsWith("/api/members")) {
    const bearer = principal.credential;
    try {
      if (req.method === "GET" && path === "/api/members") {
        const [accounts, catalog] = await Promise.all([
          accountRequest("/v1/account/accounts", "GET", ACCOUNT_API, undefined, bearer),
          accountRequest("/v1/account/permission-catalog", "GET", ACCOUNT_API, undefined, bearer),
        ]);
        return send(res, 200, {
          ok: true,
          tenant_id: typeof accounts.tenant_id === "string" ? accounts.tenant_id : null,
          users: Array.isArray(accounts.users) ? accounts.users : [],
          catalog: catalog.catalog ?? null,
        });
      }
      if (req.method === "GET" && path === "/api/members/credentials") {
        const userId = url.searchParams.get("user_id") ?? "";
        if (!/^[a-z0-9][a-z0-9-]{1,31}$/.test(userId)) {
          return send(res, 400, { error: "invalid_user_id" });
        }
        const value = await accountRequest(
          `/v1/account/accounts/credentials?user_id=${encodeURIComponent(userId)}`,
          "GET", ACCOUNT_API, undefined, bearer,
        );
        return send(res, 200, value);
      }
      if (req.method !== "POST") return send(res, 405, { error: "method_not_allowed" });
      const body = await readBody(req) as Record<string, unknown>;
      const upstream: Record<string, string> = {
        "/api/members/invite": "/v1/account/accounts/identity-invite",
        "/api/members/status": "/v1/account/accounts/status",
        "/api/members/revoke-sessions": "/v1/account/accounts/revoke-sessions",
        "/api/members/permissions": "/v1/account/accounts/permissions",
        "/api/members/role": "/v1/account/accounts/role",
        "/api/members/credentials/revoke": "/v1/account/accounts/credentials/revoke",
      };
      const target = upstream[path];
      if (!target) return send(res, 404, { error: "not_found" });
      const value = await accountRequest(target, "POST", ACCOUNT_API, body, bearer);
      return send(res, path === "/api/members/invite" ? 201 : 200, value);
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError) {
        return send(res, error.status, { error: error.code });
      }
      return send(res, 502, { error: "account_admin_unavailable" });
    }
  }

  // Native provider conversations belong to the separately deployed mock UI.
  // Product Panel never proxies provider sessions, SSE or assistant controls.
  if (await relayNotifications(req, res, url, principal, TUNNEL)) return;

  if (req.method === "GET" && path === "/api/space-index") {
    const kind = url.searchParams.get("kind") ?? "";
    const tag = url.searchParams.get("tag") ?? "";
    const query = (url.searchParams.get("q") ?? "").trim().toLocaleLowerCase();
    const cursor = url.searchParams.get("cursor") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "30");
    if (kind !== "projects"
        || tag.length > 64 || query.length > 200
        || cursor.length > 128 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
      return send(res, 400, { error: "invalid_space_index_query" });
    }
    try {
      const value = await readAuthorityResources(principal, ["projects"]);
      const page = spacePageOf(value);
      const sourceRows = page.projects.flatMap((group) => group.projects);
      const rows = sourceRows.filter((row) => {
        const values = row as unknown as Record<string, unknown>;
        return (!tag || row.tags.includes(tag))
          && (!query || `${values.title ?? ""} ${values.slug ?? ""} ${values.description ?? ""} ${row.tags.join(" ")}`.toLocaleLowerCase().includes(query));
      }).sort((left, right) => left.slug.localeCompare(right.slug));
      const remaining = cursor ? rows.filter((row) => row.slug > cursor) : rows;
      const items = remaining.slice(0, limit);
      const next = remaining.length > limit ? items.at(-1)?.slug ?? null : null;
      return send(res, 200, {
        kind: "projects", observed_at: page.observed_at, projects: items,
        count: items.length, total: rows.length, next_cursor: next,
        sources: page.sources,
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      return send(res, 502, { error: "space_index_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const resourceRead = /^\/api\/space\/(project|role|team-resource|infra)\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && resourceRead) {
    try {
      const projectResource = resourceRead[1] === "project";
      const identityOnly = projectResource && url.searchParams.get("scope") === "identity";
      const value = await readAuthorityResources(principal,
        spaceObjectResources(resourceRead[1] as SpaceResourceKind));
      const page = resourcePageOf(value, resourceRead[1], resourceRead[2]);
      if (projectResource && !identityOnly) {
        let graph: unknown = null;
        let taskCounts: { running: number; blocked: number; ready: number } | null = null;
        try {
          const encoded = encodeURIComponent(resourceRead[2]);
          const [intentValue, runningValue, blockedValue, readyValue, todoValue] = await Promise.all([
            fetchOcApp(`/v1/project-intent/graph?project=${encoded}`, tunnelAs(principal)),
            ...["running", "blocked", "ready", "todo"].map((status) => fetchOcApp(
              `/v1/work/board?project=${encoded}&status=${status}&limit=1`, tunnelAs(principal),
            ).catch((error) => ((error as Error & { status?: number }).status === 404
              ? null : Promise.reject(error)))),
          ]);
          graph = intentValue;
          const total = (value: unknown) => value != null && typeof value === "object"
            && !Array.isArray(value) ? Number((value as Record<string, unknown>).total) || 0 : 0;
          taskCounts = {
            running: total(runningValue),
            blocked: total(blockedValue),
            ready: total(readyValue) + total(todoValue),
          };
        } catch (error) {
          if ((error as Error & { status?: number }).status !== 404) throw error;
        }
        page.projects = page.projects.map((group) => ({
          ...group,
          projects: group.projects.map((project) => project.slug === resourceRead[2]
            ? { ...project, project_intent: graph as typeof project.project_intent,
                ...(taskCounts ?? {}) }
            : project),
        }));
      }
      return send(res, 200, page);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  // Public deployment metadata for an already authenticated OC user. This
  // must not wait on the automation Provider credential or its inventories.
  if (req.method === "GET" && path === "/api/runtime/connection-setup") {
    const adapters = await optionalAdapterCatalog(() => fetchOcApp("/v1/hands/agent-adapters", tunnelAs(principal)));
    return send(res, 200, {
      ...onboardingSetup(envStr("OC_PANEL_PUBLIC_URL", ""), envStr("OC_OMNIGENT_WORKBENCH_URL", ""), adapters),
      can_open_workbench: hasPermission(principal, "runtime.workbench"),
      sso_enabled: Boolean(OIDC && config.workbenchAuth),
    });
  }

  if (req.method === "GET" && path === "/api/runtime/onboarding") {
    try {
      return send(res, 200, await runtimeOnboardingPage(principal));
    } catch (error) {
      const status = error instanceof TunnelRejected ? error.status : 503;
      return send(res, status, { error: "runtime_onboarding_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/agent-center") {
    const cursor = url.searchParams.get("cursor") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "50");
    if (cursor.length > 256 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
      return send(res, 400, { error: "invalid_agent_center_cursor" });
    }
    try {
      const params = new URLSearchParams({ session_limit: String(limit) });
      if (cursor) params.set("session_cursor", cursor);
      const [runtime, connections] = await Promise.all([
        fetchOcApp(`/v1/runtime-center?${params.toString()}`, tunnelAs(principal)) as Promise<RuntimeCenterPage>,
        runtimeOnboardingPage(principal, true),
      ]);
      return send(res, 200, agentCenterPage(runtime, connections));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 502;
      return send(res, status, { error: "agent_center_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  // Agent Knowledge is a thin human adapter over the same Reconciliation
  // Application used by Contexture. The Panel never rebuilds plans, advances
  // Coverage, or writes Project/Team/Schedule owners itself.
  if (req.method === "GET" && path === "/api/agent-knowledge") {
    const agentRef = url.searchParams.get("agent_ref") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "100");
    if (agentRef.length > 256 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
      return send(res, 400, { error: "invalid_agent_knowledge_query" });
    }
    const query = new URLSearchParams({ limit: String(limit) });
    if (agentRef) query.set("agent_ref", agentRef);
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/reconciliation/overview?${query.toString()}`, tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, error instanceof TunnelRejected ? error.status : 502, {
        error: "agent_knowledge_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "GET" && path === "/api/agent-knowledge/bindings") {
    try {
      return send(res, 200, await fetchOcApp(
        "/v1/reconciliation/bindings", tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, error instanceof TunnelRejected ? error.status : 502, {
        error: "sync_bindings_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const knowledgeRun = /^\/api\/agent-knowledge\/runs\/(rrun_[a-f0-9]{32})$/.exec(path);
  if (req.method === "GET" && knowledgeRun) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/reconciliation/run?run_ref=${encodeURIComponent(knowledgeRun[1])}`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, error instanceof TunnelRejected ? error.status : 502, {
        error: "reconciliation_run_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const knowledgeDecision = /^\/api\/agent-knowledge\/runs\/(rrun_[a-f0-9]{32})\/(decision|resume)$/.exec(path);
  const knowledgeBinding = /^\/api\/agent-knowledge\/bindings\/(rbind_[a-f0-9]{32})\/(state|trigger)$/.exec(path);
  const knowledgeMutation = req.method === "POST" && (
    path === "/api/agent-knowledge/reconciliations"
    || path === "/api/agent-knowledge/bindings"
    || Boolean(knowledgeDecision)
    || Boolean(knowledgeBinding)
  );
  if (knowledgeMutation) {
    try {
      // The upload content itself is capped at 2 MiB by Reconciliation. Its
      // JSON envelope can be larger after control characters are escaped, so
      // keep the transport ceiling aligned with the OC App HTTP boundary.
      const body = await readBody(req, 12 * 1024 * 1024);
      if (body == null || typeof body !== "object" || Array.isArray(body)) {
        return send(res, 400, { error: "invalid_agent_knowledge_mutation" });
      }
      const row = body as Record<string, unknown>;
      let upstream = "/v1/reconciliation/request";
      let payload = row;
      let status = 201;
      if (path === "/api/agent-knowledge/bindings") {
        upstream = "/v1/reconciliation/binding";
        status = 200;
      } else if (knowledgeDecision) {
        upstream = knowledgeDecision[2] === "decision"
          ? "/v1/reconciliation/decision" : "/v1/reconciliation/resume";
        payload = { ...row, run_ref: knowledgeDecision[1] };
        status = 200;
      } else if (knowledgeBinding) {
        upstream = knowledgeBinding[2] === "state"
          ? "/v1/reconciliation/binding/state" : "/v1/reconciliation/binding/trigger";
        payload = { ...row, binding_ref: knowledgeBinding[1] };
        status = knowledgeBinding[2] === "trigger" ? 201 : 200;
      }
      return send(res, status, await postOcApp(upstream, payload, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof SyntaxError) {
        return send(res, 400, { error: "invalid_json" });
      }
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, error instanceof TunnelRejected ? error.status : 422, {
        error: "agent_knowledge_mutation_rejected",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "GET" && path === "/api/runtime-center") {
    const cursor = url.searchParams.get("cursor") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "50");
    if (cursor.length > 256 || !Number.isInteger(limit) || limit < 1 || limit > 100) {
      return send(res, 400, { error: "invalid_runtime_cursor" });
    }
    try {
      const params = new URLSearchParams({ session_limit: String(limit) });
      if (cursor) params.set("session_cursor", cursor);
      return send(res, 200, await fetchOcApp(`/v1/runtime-center?${params.toString()}`, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 502;
      return send(res, status, { error: "runtime_center_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/mobile-next/work-items") {
    try {
      const runtime = await fetchOcApp("/v1/runtime-center?session_limit=100", tunnelAs(principal));
      const page = await mobileNextWorkPage(runtime as import("../../contract/runtime-center.js").RuntimeCenterPage,
        async (project, taskId) => taskDag(project, await fetchOcApp(
          `/v1/work/dag?project=${encodeURIComponent(project)}&task_id=${encodeURIComponent(taskId)}&limit=100`,
          tunnelAs(principal),
        )));
      return send(res, 200, page);
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      return send(res, error instanceof TunnelRejected ? error.status : 502, {
        error: "mobile_next_work_unavailable", detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/runtime/project-sessions") {
    const body = await readBody(req);
    const row = body != null && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : {};
    const allowed = new Set([
      "project", "workspace_ref", "provider_agent_ref", "idempotency_key",
    ]);
    const project = String(row.project ?? "");
    const workspaceRef = String(row.workspace_ref ?? "");
    const agentRef = String(row.provider_agent_ref ?? "");
    const idempotencyKey = String(row.idempotency_key ?? "");
    if (Object.keys(row).some((key) => !allowed.has(key))
        || !/^[A-Za-z0-9._~-]{1,128}$/.test(project)
        || !workspaceRef || workspaceRef.length > 256
        || !agentRef || agentRef.length > 256
        || !idempotencyKey || idempotencyKey.length > 256) {
      return send(res, 400, { error: "invalid_project_session_start" });
    }
    try {
      return send(res, 201, await postOcApp("/v1/runtime-session/start", {
        project, workspace_ref: workspaceRef,
        provider_agent_ref: agentRef, idempotency_key: idempotencyKey,
      }, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 404 ? 404 : status === 409 ? 409 : 422, {
        error: "project_session_start_rejected",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const runtimeSessionArchive = /^\/api\/runtime\/sessions\/([A-Za-z0-9][A-Za-z0-9._~-]{0,255})\/archive$/.exec(path);
  if (req.method === "POST" && runtimeSessionArchive) {
    const body = await readBody(req) as Record<string, unknown>;
    if (typeof body.archived !== "boolean" || Object.keys(body).some((key) => key !== "archived")) {
      return send(res, 400, { error: "invalid_session_lifecycle_action" });
    }
    try {
      return send(res, 200, await postOcApp("/v1/runtime-session/archive", {
        session_ref: runtimeSessionArchive[1], archived: body.archived,
      }, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status, { error: "session_lifecycle_rejected",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const runtimeRunnerProbe = /^\/api\/runtime\/runners\/([A-Za-z0-9][A-Za-z0-9._~-]{0,127})\/probe$/.exec(path);
  if (req.method === "GET" && runtimeRunnerProbe) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/automation/runner/probe?runner_ref=${encodeURIComponent(runtimeRunnerProbe[1])}`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 502;
      return send(res, status, { error: "runner_probe_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const runtimeRunner = /^\/api\/runtime\/runners\/([A-Za-z0-9][A-Za-z0-9._~-]{0,127})$/.exec(path);
  if ((req.method === "POST" && path === "/api/runtime/runners")
      || (req.method === "PATCH" && runtimeRunner)) {
    const body = await readBody(req);
    const row = body != null && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : {};
    const allowed = new Set(req.method === "POST"
      ? ["action", "runner_ref", "name", "machine_ref", "hand", "profile", "agent_ref", "max_concurrency", "status"]
      : ["action", "runner_ref", "expected_revision", "name", "machine_ref", "hand", "profile", "agent_ref", "max_concurrency", "status"]);
    if (Object.keys(row).some((key) => !allowed.has(key))) {
      return send(res, 400, { error: "invalid_runner_mutation", detail: "unknown field" });
    }
    const runnerRef = String(runtimeRunner?.[1] ?? row.runner_ref ?? "");
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{0,127}$/.test(runnerRef)
        || (runtimeRunner && row.runner_ref != null && row.runner_ref !== runnerRef)) {
      return send(res, 400, { error: "invalid_runner_mutation", detail: "invalid runner_ref" });
    }
    const payload: Record<string, unknown> = { ...row, runner_ref: runnerRef };
    delete payload.action;
    try {
      return send(res, req.method === "POST" ? 201 : 200,
        await postOcApp(req.method === "POST" ? "/v1/automation/runners"
          : "/v1/automation/runners/update", payload, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 409 ? 409 : 422, { error: "runner_mutation_rejected",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const projectAutomationReadiness = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/automation-readiness$/.exec(path);
  if (req.method === "GET" && projectAutomationReadiness) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/automation/project/readiness?project=${encodeURIComponent(projectAutomationReadiness[1])}`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 502;
      return send(res, status, { error: "project_automation_readiness_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const projectAutomation = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/automation$/.exec(path);
  if (projectAutomation && (req.method === "GET" || req.method === "PUT")) {
    const project = projectAutomation[1];
    try {
      if (req.method === "GET") return send(res, 200, await fetchOcApp(
        `/v1/automation/project?project=${encodeURIComponent(project)}`, tunnelAs(principal)));
      const body = (await readBody(req)) as Record<string, unknown>;
      const row = body != null && typeof body === "object" && !Array.isArray(body)
        ? body as Record<string, unknown> : {};
      const allowed = new Set(["enabled", "max_concurrency", "default_runner_ref", "expected_revision"]);
      if (Object.keys(row).some((key) => !allowed.has(key))) {
        return send(res, 400, { error: "invalid_project_automation", detail: "unknown field" });
      }
      return send(res, 200, await postOcApp("/v1/automation/project",
        { project, ...row }, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 404 ? 404 : status === 409 ? 409 : 422,
        { error: "project_automation_rejected",
          detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/runtime/workspaces") {
    const project = url.searchParams.get("project") ?? "";
    const cursor = url.searchParams.get("cursor") ?? "";
    if (project && !/^[A-Za-z0-9._~-]{1,128}$/.test(project) || cursor.length > 256) {
      return send(res, 400, { error: "invalid_workspace_query" });
    }
    const params = new URLSearchParams({ limit: "50" });
    if (project) params.set("project", project); if (cursor) params.set("cursor", cursor);
    try {
      return send(res, 200, await fetchOcApp(`/v1/workspaces?${params.toString()}`, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      return send(res, error instanceof TunnelRejected ? error.status : 502,
        { error: "workspaces_unavailable", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/tasks/board") {
    const status = url.searchParams.get("status") ?? "";
    const project = url.searchParams.get("project") ?? "";
    const query = url.searchParams.get("q") ?? "";
    const cursor = url.searchParams.get("cursor") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "20");
    if (!new Set(["todo", "ready", "running", "blocked", "done"]).has(status)
        || project && !/^[A-Za-z0-9._~-]{1,128}$/.test(project)
        || query.length > 200 || cursor.length > 512
        || !Number.isInteger(limit) || limit < 1 || limit > 50) {
      return send(res, 400, { error: "invalid_task_board_query" });
    }
    const params = new URLSearchParams({ status, limit: String(limit), level: "root" });
    if (project) params.set("project", project);
    if (query) params.set("query", query);
    if (cursor) params.set("cursor", cursor);
    try {
      return send(res, 200, taskBoardColumn(await fetchOcApp(
        `/v1/work/board?${params.toString()}`, tunnelAs(principal),
      )));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const statusCode = error instanceof TunnelRejected ? error.status : 422;
      return send(res, statusCode, { error: "task_board_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/tasks/records") {
    const project = url.searchParams.get("project") ?? "";
    const query = url.searchParams.get("q") ?? "";
    const cursor = url.searchParams.get("cursor") ?? "";
    const limit = Number(url.searchParams.get("limit") ?? "30");
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(project) || query.length > 200
        || cursor.length > 512 || !Number.isInteger(limit) || limit < 1 || limit > 50) {
      return send(res, 400, { error: "invalid_task_records_query" });
    }
    const params = new URLSearchParams({ project, limit: String(limit) });
    if (query) params.set("query", query);
    if (cursor) params.set("cursor", cursor);
    try {
      return send(res, 200, taskRecordPage(project, await fetchOcApp(
        `/v1/work/records?${params.toString()}`, tunnelAs(principal),
      )));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const statusCode = error instanceof TunnelRejected ? error.status : 422;
      return send(res, statusCode, { error: "task_records_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/tasks/dag") {
    const project = url.searchParams.get("project") ?? "";
    const task = url.searchParams.get("task") ?? "";
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(project) || !/^[0-9]+$/.test(task)) {
      return send(res, 400, { error: "invalid_task_dag_query" });
    }
    try {
      const value = await fetchOcApp(
        `/v1/work/dag?project=${encodeURIComponent(project)}&task_id=${task}&limit=100`,
        tunnelAs(principal),
      );
      return send(res, 200, taskDag(project, value));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const statusCode = error instanceof TunnelRejected ? error.status : 422;
      return send(res, statusCode, { error: statusCode === 404 ? "not_found" : "task_dag_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const projectResources = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/resources\/(list|read|search|write|upload|append|mkdir|move|trash|restore|ingest-adr)$/.exec(path);
  if (projectResources) {
    const project = projectResources[1];
    const operation = projectResources[2];
    const subjectRef = `project://${project}`;
    try {
      if (new Set(["list", "read", "search"]).has(operation)) {
        if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
        if (operation === "list") {
          const relative = url.searchParams.get("path") ?? "";
          if (relative.length > 2048 || relative.split("/").some((part) => part === "..")) {
            return send(res, 400, { error: "invalid_project_resource_path" });
          }
          return send(res, 200, await fetchOcApp(
            `/v1/project-resources/list?subject_ref=${encodeURIComponent(subjectRef)}&path=${encodeURIComponent(relative)}&limit=200`,
            tunnelAs(principal),
          ));
        }
        if (operation === "read") {
          const checked = projectResourceReadRequest(url, project);
          if ("error" in checked) {
            return send(res, 400, { error: "invalid_project_resource_ref" });
          }
          return send(res, 200, await fetchOcApp(
            `/v1/project-resources/read?subject_ref=${encodeURIComponent(subjectRef)}&ref=${encodeURIComponent(checked.ref)}&byte_budget=262144`,
            tunnelAs(principal),
          ));
        }
        const query = (url.searchParams.get("query") ?? "").trim();
        if (!query || query.length > 2000 || /[\u0000-\u001f]/.test(query)) {
          return send(res, 400, { error: "invalid_project_resource_search" });
        }
        return send(res, 200, await fetchOcApp(
          `/v1/project-resources/search?query=${encodeURIComponent(query)}&project=${encodeURIComponent(project)}&limit=50`,
          tunnelAs(principal),
        ));
      }
      if (req.method !== "POST") return send(res, 405, { error: "method_not_allowed" });
      const body = await readBody(req, Math.ceil(MAX_RESOURCE_WRITE_BYTES * 4 / 3) + 8192);
      const row = body != null && typeof body === "object" && !Array.isArray(body)
        ? body as Record<string, unknown> : {};
      if (operation === "ingest-adr") {
        if (typeof row.markdown !== "string" || !row.markdown || row.markdown.length > 1_048_576
            || Object.keys(row).some((key) => key !== "markdown")) {
          return send(res, 400, { error: "invalid_project_resource_adr" });
        }
        return send(res, 201, await postOcApp(
          "/v1/project-resources/ingest-adr", { project, markdown: row.markdown },
          tunnelAs(principal),
        ));
      }
      if (operation === "upload") {
        const ref = String(row.ref ?? "");
        const content = row.content;
        const encoding = row.encoding ?? "base64";
        if (!ref.startsWith(`${subjectRef}/context/resources/`)
            || typeof content !== "string" || encoding !== "base64"
            || !/^(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?$/.test(content)
            || Buffer.from(content, "base64").length > MAX_RESOURCE_WRITE_BYTES
            || Object.keys(row).some((key) => !["ref", "content", "encoding", "expected_etag"].includes(key))) {
          return send(res, 400, { error: "invalid_project_resource_upload" });
        }
        return send(res, 200, await postOcApp(
          "/v1/project-resources/upload",
          { subject_ref: subjectRef, ref, content, encoding,
            ...(typeof row.expected_etag === "string" ? { expected_etag: row.expected_etag } : {}) },
          tunnelAs(principal),
        ));
      }
      if (operation === "mkdir") {
        const relative = resourcePath(row.path);
        if (!relative || !relative.startsWith("resources/")) {
          return send(res, 400, { error: "invalid_project_resource_path" });
        }
        return send(res, 201, await postOcApp(
          "/v1/project-resources/mkdir", { subject_ref: subjectRef, path: relative },
          tunnelAs(principal),
        ));
      }
      if (operation === "move") {
        const source = resourcePath(row.source);
        const target = resourcePath(row.target);
        if (!source || !target || !source.startsWith("resources/")
            || !target.startsWith("resources/") || typeof row.expected_etag !== "string"
            || !row.expected_etag) {
          return send(res, 400, { error: "invalid_project_resource_move" });
        }
        return send(res, 200, await postOcApp(
          "/v1/project-resources/move",
          { subject_ref: subjectRef, source, target, expected_etag: row.expected_etag },
          tunnelAs(principal),
        ));
      }
      if (operation === "trash") {
        const relative = resourcePath(row.path);
        if (!relative || !relative.startsWith("resources/")
            || typeof row.expected_etag !== "string" || !row.expected_etag) {
          return send(res, 400, { error: "invalid_project_resource_trash" });
        }
        return send(res, 200, await postOcApp(
          "/v1/project-resources/trash",
          { subject_ref: subjectRef, path: relative, expected_etag: row.expected_etag },
          tunnelAs(principal),
        ));
      }
      if (operation === "restore") {
        if (row.collection !== "resources" || typeof row.trash_id !== "string"
            || !/^[0-9a-f]{32}$/.test(row.trash_id)) {
          return send(res, 400, { error: "invalid_project_resource_restore" });
        }
        return send(res, 200, await postOcApp(
          "/v1/project-resources/restore",
          { subject_ref: subjectRef, collection: "resources", trash_id: row.trash_id },
          tunnelAs(principal),
        ));
      }
      const targetName = operation === "write" ? "ref" : "destination";
      const target = String(row[targetName] ?? "");
      const text = String(row.body ?? "");
      if (!target || target.length > 4096 || text.length > 1_048_576
          || (operation === "write" && !target.startsWith(`${subjectRef}/context/`))) {
        return send(res, 400, { error: "invalid_project_resource_write" });
      }
      const payload = {
        subject_ref: subjectRef, [targetName]: target, body: text,
        ...(typeof row.title === "string" ? { title: row.title } : {}),
        ...(typeof row.expected_etag === "string" ? { expected_etag: row.expected_etag } : {}),
      };
      return send(res, operation === "append" ? 201 : 200, await postOcApp(
        `/v1/project-resources/${operation}`, payload, tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const statusCode = error instanceof TunnelRejected ? error.status : 422;
      return send(res, statusCode, {
        error: statusCode === 409 ? "project_conflict" : "project_resources_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const projectDocuments = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/documents\/(policy|target|list|read)$/.exec(path);
  if (projectDocuments) {
    const project = projectDocuments[1];
    const operation = projectDocuments[2];
    try {
      if (operation === "policy") {
        if (req.method === "GET") {
          return send(res, 200, await fetchOcApp(
            `/v1/project-documents/policy?slug=${encodeURIComponent(project)}`,
            tunnelAs(principal),
          ));
        }
        if (req.method !== "POST") return send(res, 405, { error: "method_not_allowed" });
        const body = await readBody(req);
        const row = body != null && typeof body === "object" && !Array.isArray(body)
          ? body as Record<string, unknown> : {};
        if (!Number.isInteger(row.expected_revision) || row.document_policy == null
            || typeof row.document_policy !== "object" || Array.isArray(row.document_policy)) {
          return send(res, 400, { error: "invalid_project_document_policy" });
        }
        return send(res, 200, await postOcApp("/v1/project-documents/policy", {
          slug: project, expected_revision: row.expected_revision,
          document_policy: row.document_policy,
        }, tunnelAs(principal)));
      }
      if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
      if (operation === "target") {
        const genre = url.searchParams.get("genre") ?? "";
        const relative = url.searchParams.get("path") ?? "";
        if (!new Set(["product", "design", "adr", "research", "runbook", "reference"]).has(genre)
            || relative.length > 2048 || relative.split("/").some((part) => part === "..")) {
          return send(res, 400, { error: "invalid_project_document_target" });
        }
        return send(res, 200, await fetchOcApp(
          `/v1/project-documents/target?slug=${encodeURIComponent(project)}&genre=${encodeURIComponent(genre)}&path=${encodeURIComponent(relative)}`,
          tunnelAs(principal),
        ));
      }
      if (operation === "list") {
        const relative = url.searchParams.get("path") ?? "";
        if (relative.length > 2048 || relative.split("/").some((part) => part === "..")) {
          return send(res, 400, { error: "invalid_project_document_path" });
        }
        return send(res, 200, await fetchOcApp(
          `/v1/project-context/list?subject_ref=${encodeURIComponent(`project://${project}`)}&path=${encodeURIComponent(relative)}&limit=200`,
          tunnelAs(principal),
        ));
      }
      const ref = url.searchParams.get("ref") ?? "";
      if (!ref.startsWith(`project://${project}/context/`) || ref.length > 4096) {
        return send(res, 400, { error: "invalid_project_document_ref" });
      }
      return send(res, 200, await fetchOcApp(
        `/v1/project-context/read?subject_ref=${encodeURIComponent(`project://${project}`)}&ref=${encodeURIComponent(ref)}&byte_budget=262144`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const statusCode = error instanceof TunnelRejected ? error.status : 422;
      return send(res, statusCode, { error: statusCode === 409 ? "project_conflict" : "project_documents_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const projectPromotions = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/knowledge\/promotions(?:\/(kpr_[a-f0-9]{32})(?:\/(decision|receipt))?)?$/.exec(path);
  if (projectPromotions) {
    const project = projectPromotions[1];
    const promotionId = projectPromotions[2] ?? "";
    const action = projectPromotions[3] ?? "";
    try {
      if (req.method === "GET" && !promotionId) {
        const params = new URLSearchParams({ project, limit: url.searchParams.get("limit") ?? "50" });
        for (const name of ["state", "task_id", "cursor"] as const) {
          const value = url.searchParams.get(name); if (value) params.set(name, value);
        }
        return send(res, 200, await fetchOcApp(
          `/v1/project-knowledge/promotions?${params.toString()}`, tunnelAs(principal),
        ));
      }
      if (req.method === "GET" && promotionId && !action) {
        return send(res, 200, await fetchOcApp(
          `/v1/project-knowledge/promotion?promotion_id=${promotionId}&include_draft=true`,
          tunnelAs(principal),
        ));
      }
      if (req.method !== "POST") return send(res, 405, { error: "method_not_allowed" });
      const body = await readBody(req);
      const row = body != null && typeof body === "object" && !Array.isArray(body)
        ? body as Record<string, unknown> : {};
      if (!promotionId) {
        const allowed = new Set(["task_id", "genre", "path", "title", "body", "source_refs", "idempotency_key", "expected_target_etag"]);
        if (Object.keys(row).some((key) => !allowed.has(key))) {
          return send(res, 400, { error: "invalid_knowledge_promotion", detail: "unknown field" });
        }
        return send(res, 201, await postOcApp("/v1/project-knowledge/promotions", {
          project, ...row,
        }, tunnelAs(principal)));
      }
      if (!Number.isInteger(row.expected_revision)) {
        return send(res, 400, { error: "invalid_knowledge_promotion", detail: "expected_revision is required" });
      }
      if (action === "decision") {
        return send(res, 200, await postOcApp("/v1/project-knowledge/decision", {
          promotion_id: promotionId, decision: row.decision,
          expected_revision: row.expected_revision, note: row.note ?? "",
        }, tunnelAs(principal)));
      }
      if (action === "receipt") {
        return send(res, 200, await postOcApp("/v1/project-knowledge/receipt", {
          promotion_id: promotionId, receipt: row.receipt,
          expected_revision: row.expected_revision,
        }, tunnelAs(principal)));
      }
      return send(res, 400, { error: "invalid_knowledge_promotion_action" });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 403 ? 403 : status === 404 ? 404 : status === 409 ? 409 : 422,
        { error: "knowledge_promotion_rejected", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const projectTasks = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks$/.exec(path);
  if (projectTasks && (req.method === "GET" || req.method === "POST")) {
    const project = projectTasks[1];
    try {
      if (req.method === "GET") {
        const encoded = encodeURIComponent(project);
        const tasks = await fetchOcApp(
          `/v1/work/tasks?project=${encoded}&limit=100`, tunnelAs(principal),
        );
        return send(res, 200, projectTaskPage(project, tasks));
      }
      const checked = acceptTaskMutation(await readBody(req));
      if (!checked.ok) {
        return send(res, 400, { error: "invalid_task_mutation", detail: checked.reason });
      }
      const target = taskMutationTarget(project, checked.value);
      const result = await postOcApp(target.path, target.body, tunnelAs(principal));
      return send(res, checked.value.action === "create" ? 201 : 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status
        : (error as Error & { status?: number }).status;
      return send(res, status === 404 ? 404 : status === 409 ? 409 : 422, {
        error: status === 404 ? "not_found"
          : status === 409 ? "task_conflict" : "rejected_by_authority",
        detail: error instanceof TunnelRejected ? error.detail
          : error instanceof Error ? error.message : String(error),
      });
    }
  }

  const projectTask = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks\/([0-9]+)$/.exec(path);
  if (req.method === "GET" && projectTask) {
    try {
      const value = await fetchOcApp(
        `/v1/work/task?project=${encodeURIComponent(projectTask[1])}&task_id=${projectTask[2]}`,
        tunnelAs(principal),
      );
      const task = normalizeTask(value);
      return task ? send(res, 200, task) : send(res, 502, {
        error: "invalid_task_authority_response",
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 502;
      return send(res, status, { error: status === 404 ? "not_found" : "task_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const taskExecution = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks\/([0-9]+)\/execution$/.exec(path);
  if (req.method === "GET" && taskExecution) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/work/task-execution?project=${encodeURIComponent(taskExecution[1])}&task_id=${taskExecution[2]}&limit=100`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 404 ? 404 : 422, { error: "task_execution_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const taskContext = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks\/([0-9]+)\/context$/.exec(path);
  if (req.method === "GET" && taskContext) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/work/context?project=${encodeURIComponent(taskContext[1])}&task_id=${taskContext[2]}&limit=262144`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 404 ? 404 : 422, { error: "task_context_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const taskCandidates = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks\/([0-9]+)\/session-candidates$/.exec(path);
  if (req.method === "GET" && taskCandidates) {
    try {
      return send(res, 200, await fetchOcApp(
        `/v1/hands/task-session-candidates?project=${encodeURIComponent(taskCandidates[1])}&task_id=${taskCandidates[2]}&limit=100`,
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 403 ? 403 : 422, { error: "session_candidates_unavailable",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const taskSessions = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks\/([0-9]+)\/sessions(\/attach)?$/.exec(path);
  if (req.method === "POST" && taskSessions) {
    const body = await readBody(req);
    const row = body != null && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : {};
    const requestId = String(row.request_id ?? "");
    if (!/^[A-Za-z0-9][A-Za-z0-9._~-]{7,127}$/.test(requestId)) {
      return send(res, 400, { error: "invalid_session_request", detail: "request_id is required" });
    }
    const attaching = taskSessions[3] === "/attach";
    const allowed = new Set(attaching
      ? ["request_id", "provider_session_ref"]
      : ["request_id", "provider_agent_ref", "dispatch_initial", "initial_message", "model_override", "reasoning_effort"]);
    if (Object.keys(row).some((key) => !allowed.has(key))) {
      return send(res, 400, { error: "invalid_session_request", detail: "unknown field" });
    }
    const payload = attaching ? {
      project: taskSessions[1], task_id: taskSessions[2], idempotency_key: requestId,
      provider_session_ref: String(row.provider_session_ref ?? ""),
    } : {
      project: taskSessions[1], task_id: taskSessions[2], idempotency_key: requestId,
      provider_agent_ref: String(row.provider_agent_ref ?? ""),
      dispatch_initial: row.dispatch_initial === true,
      ...(typeof row.initial_message === "string" ? { initial_message: row.initial_message } : {}),
      ...(typeof row.model_override === "string" ? { model_override: row.model_override } : {}),
      ...(typeof row.reasoning_effort === "string" ? { reasoning_effort: row.reasoning_effort } : {}),
    };
    try {
      return send(res, 201, await postOcApp(attaching
        ? "/v1/hands/task-sessions/attach" : "/v1/hands/task-sessions/start",
        payload, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 403 ? 403 : status === 404 ? 404 : status === 409 ? 409 : 422,
        { error: "task_session_rejected", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const releaseBinding = /^\/api\/task-session-bindings\/(tsb_[a-f0-9]{32})(\/activate)?$/.exec(path);
  if ((req.method === "DELETE" || req.method === "POST") && releaseBinding) {
    const body = await readBody(req);
    const row = body != null && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : {};
    if (Object.keys(row).some((key) => key !== "expected_revision")) {
      return send(res, 400, { error: "invalid_release", detail: "unknown field" });
    }
    try {
      const activating = releaseBinding[2] === "/activate";
      if ((activating && req.method !== "POST") || (!activating && req.method !== "DELETE")) {
        return send(res, 405, { error: "method_not_allowed" });
      }
      return send(res, 200, await postOcApp(activating
        ? "/v1/hands/task-sessions/activate" : "/v1/hands/task-sessions/release", {
        binding_id: releaseBinding[1],
        ...(typeof row.expected_revision === "number" ? { expected_revision: row.expected_revision } : {}),
      }, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 403 ? 403 : status === 404 ? 404 : status === 409 ? 409 : 422,
        { error: releaseBinding[2] ? "activation_rejected" : "release_rejected", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const attemptControl = /^\/api\/attempts\/(pat_[a-f0-9]{32})\/(takeover|return)$/.exec(path);
  if (req.method === "POST" && attemptControl) {
    const body = await readBody(req);
    const row = body != null && typeof body === "object" && !Array.isArray(body)
      ? body as Record<string, unknown> : {};
    if (Object.keys(row).some((key) => key !== "expected_revision")
        || !Number.isInteger(row.expected_revision)) {
      return send(res, 400, { error: "invalid_attempt_control", detail: "expected_revision is required" });
    }
    try {
      return send(res, 200, await postOcApp(
        attemptControl[2] === "takeover" ? "/v1/work/attempts/takeover" : "/v1/work/attempts/return",
        { attempt_id: attemptControl[1], expected_revision: row.expected_revision },
        tunnelAs(principal),
      ));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      const status = error instanceof TunnelRejected ? error.status : 422;
      return send(res, status === 409 ? 409 : 422, { error: "attempt_control_rejected",
        detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/system/role-map") {
    try {
      // Managed OC App serves its active Runtime surface; static OC App has no
      // such route (404 -> null) and the reviewed offline map stays authoritative.
      let served: unknown = null;
      try {
        served = await fetchOcApp("/v1/graph/role-map-surface", tunnelAs(principal));
      } catch (error) {
        if (!(error instanceof TunnelUnreachable)) throw error;
      }
      const roleMap = served === null ? loadRoleMap() : withServedRuntime(loadRoleMap(), served);
      const etag = `"${roleMap.content_digest}"`;
      const headers = {
        "cache-control": served === null
          ? "private, max-age=300, stale-while-revalidate=600" : "private, no-store",
        etag,
        "x-oc-role-map-source": served === null ? "static" : "served",
      };
      if (req.headers["if-none-match"] === etag) {
        res.writeHead(304, { ...headers, "x-content-type-options": "nosniff" });
        res.end();
        return;
      }
      return send(res, 200, roleMap, headers);
    } catch (error) {
      return send(res, 503, {
        error: "role_map_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "GET" && path === "/api/team/tree") {
    try {
      const response = await readTeamTreeSnapshot(
        loadRoleMap, (path) => fetchOcApp(path, tunnelAs(principal)), principal.id,
        process.env.OC_TEAM_TREE_LEGACY_STATIC === "1",
      );
      const etag = `"${response.content_digest}"`;
      const headers = { "cache-control": "private, no-store", etag, vary: "Cookie, Authorization" };
      if (response.schema === "oc.team-tree/1" && req.headers["if-none-match"] === etag) {
        res.writeHead(304, { ...headers, "x-content-type-options": "nosniff" });
        res.end();
        return;
      }
      return send(res, 200, response, headers);
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TeamTreeActorMismatch) return send(res, 403, { error: "team_tree_rejected", detail: error.message }, { "cache-control": "no-store" });
      if (error instanceof TunnelRejected) return send(res, error.status, { error: "team_tree_rejected", detail: error.message }, { "cache-control": "no-store" });
      return send(res, 503, { error: "team_tree_unavailable", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "GET" && path === "/api/system/external-tools") {
    return send(res, 200, await fetchOcApp(
      "/v1/system/external-tools", tunnelAs(principal),
    ));
  }

  if (req.method === "GET" && path === "/api/overview") {
    try {
      const authority = await readAuthorityResources(principal, ["focus"]);
      const page = overviewOf(authority);
      return send(res, 200, page);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  if (req.method === "GET" && path === "/api/information") {
    return send(res, 200, await fetchOcApp(
      "/v1/information/events?limit=100", tunnelAs(principal),
    ));
  }

  if (req.method === "GET" && path === "/api/information/connections") {
    return send(res, 200, await fetchOcApp(
      "/v1/information/connections", tunnelAs(principal),
    ));
  }

  if (req.method === "GET" && path === "/api/resident/manifest") {
    return send(res, 200, await fetchOcApp(
      "/v1/resident/manifest", tunnelAs(principal),
    ));
  }

  if (req.method === "GET" && path === "/api/resident/automations") {
    try {
      const [providers, automations] = await Promise.all([
        fetchOcApp("/v1/resident/providers", tunnelAs(principal)),
        fetchOcApp("/v1/resident/automations?limit=500", tunnelAs(principal)),
      ]);
      return send(res, 200, residentAutomationPage(providers, automations));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "resident_automations_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/resident/automation") {
    const ref = url.searchParams.get("ref") ?? "";
    if (!validResidentRef(ref, "resident-automation")) return send(res, 400, { error: "invalid_automation_ref" });
    try {
      const raw = await fetchOcApp(
        `/v1/resident/automation?automation_ref=${encodeURIComponent(ref)}`,
        tunnelAs(principal),
      );
      const automation = residentAutomation(raw);
      return automation ? send(res, 200, automation) : send(res, 404, { error: "not_found" });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "resident_automation_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/resident/automation-runs") {
    const ref = url.searchParams.get("automation_ref") ?? "";
    if (!validResidentRef(ref, "resident-automation")) return send(res, 400, { error: "invalid_automation_ref" });
    try {
      const raw = await fetchOcApp(
        `/v1/resident/automation-runs?automation_ref=${encodeURIComponent(ref)}&limit=50`,
        tunnelAs(principal),
      );
      return send(res, 200, residentRunPage(raw, ref));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "resident_runs_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/resident/automation-run-output") {
    const ref = url.searchParams.get("run_ref") ?? "";
    const outputRef = url.searchParams.get("output_ref") ?? "primary";
    if (!validResidentRef(ref, "resident-run") || !outputRef || outputRef.length > 256) {
      return send(res, 400, { error: "invalid_run_output_ref" });
    }
    try {
      const raw = await fetchOcApp(
        `/v1/resident/automation-run-output?run_ref=${encodeURIComponent(ref)}&output_ref=${encodeURIComponent(outputRef)}&byte_budget=262144`,
        tunnelAs(principal),
      );
      const output = residentRunOutput(raw);
      return output ? send(res, 200, output) : send(res, 404, { error: "not_found" });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "resident_run_output_unavailable" });
    }
  }

  if (req.method === "GET" && path === "/api/resident/connections") {
    try {
      const [providers, connections] = await Promise.all([
        fetchOcApp("/v1/resident/providers", tunnelAs(principal)),
        fetchOcApp("/v1/resident/connections?limit=500", tunnelAs(principal)),
      ]);
      return send(res, 200, residentConnectionsPage(providers, connections));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "resident_connections_unavailable" });
    }
  }

  if (req.method === "POST" && path === "/api/information/process") {
    if (!hasPermission(principal, "information.manage")) {
      return send(res, 403, { error: "permission_required", permission: "information.manage" });
    }
    const body = (await readBody(req)) as Record<string, unknown>;
    return send(res, 201, await postOcApp(
      "/v1/information/process", { event_id: String(body.event_id ?? "") }, tunnelAs(principal),
    ));
  }

  if (req.method === "POST" && path === "/api/resident/automation/action") {
    const checked = acceptResidentAutomationAction(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_resident_automation_action", detail: checked.reason });
    const idempotencyKey = `cockpit-resident-${Date.now()}-${randomBytes(8).toString("hex")}`;
    const call = residentActionCall(checked.value, idempotencyKey);
    try {
      const raw = await postOcApp(call.path, call.body, tunnelAs(principal)) as Record<string, unknown>;
      if (raw.ok === false) {
        const detail = raw.error != null && typeof raw.error === "object" && !Array.isArray(raw.error)
          ? String((raw.error as Record<string, unknown>).message ?? (raw.error as Record<string, unknown>).code ?? "Resident Provider rejected the action")
          : "Resident Provider rejected the action";
        return send(res, 422, { error: "rejected_by_resident_provider", detail });
      }
      const projected = residentAutomation(raw);
      const automationRef = projected?.ref
        ?? (typeof raw.automation_ref === "string" ? raw.automation_ref : call.targetRef);
      if (!validResidentRef(automationRef, "resident-automation")) {
        return send(res, 502, { error: "resident_action_missing_automation_ref" });
      }
      const audit = await appendAudit({
        receipt_id: `resident:${checked.value.action}:${Date.now()}`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [automationRef],
        outcome: "applied",
        evidence_refs: ["oc-app://resident"],
      }, principal);
      return send(res, 200, {
        ok: true,
        state: typeof raw.state === "string" ? raw.state : null,
        automation_ref: automationRef,
        ...(projected ? { automation: projected } : {}),
        audit,
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 422, { error: "resident_action_failed", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const experienceRoute = req.method === "GET" ? {
    "/api/space": { project: spacePageOf, resources: ["projects", "team", "team_resources", "team_drafts", "team_ops", "infra"] },
    "/api/automation": { project: automationPageOf, resources: ["cron"] },
    "/api/notebook": { project: notebookPageOf, resources: ["notebook"] },
    "/api/system/status": { project: systemPageOf, resources: ["storage", "infra"] },
    "/api/create/options": { project: createOptionsOf, resources: ["projects", "team", "team_resources", "infra"] },
  }[path] : undefined;
  if (experienceRoute) {
    try {
      const value = await readAuthorityResources(principal, experienceRoute.resources as ExperienceResource[]);
      return send(res, 200, experienceRoute.project(value) as unknown);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  const messageRoute = /^\/api\/messages(?:\/(msg_[0-9a-f]{24})(?:\/(read|snooze|acknowledge))?)?$/.exec(path);
  if (messageRoute && (req.method === "GET" || req.method === "POST")) {
    try {
      if (req.method === "GET") {
        if (messageRoute[2]) return send(res, 405, { error: "method_not_allowed" });
        if (messageRoute[1]) {
          return send(res, 200, messageView(await fetchOcApp(
            `/v1/messages/${messageRoute[1]}`, tunnelAs(principal),
          )));
        }
        const allowed = new Set(["state", "kind", "priority", "cursor", "limit", "include_snoozed"]);
        if ([...url.searchParams.keys()].some((key) => !allowed.has(key))) {
          return send(res, 400, { error: "invalid_message_query" });
        }
        return send(res, 200, messagePage(await fetchOcApp(
          `/v1/messages${url.search}`, tunnelAs(principal),
        )));
      }
      if (!messageRoute[1] || !messageRoute[2]) {
        return send(res, 405, { error: "method_not_allowed" });
      }
      const body = (await readBody(req)) as Record<string, unknown>;
      const required = new Set(["expected_revision", "idempotency_key"]);
      const allowed = new Set([...required, ...(messageRoute[2] === "snooze" ? ["until"] : [])]);
      if ([...required].some((key) => !(key in body))
          || Object.keys(body).some((key) => !allowed.has(key))) {
        return send(res, 400, { error: "invalid_message_command" });
      }
      return send(res, 200, messageView(await postOcApp(
        `/v1/messages/${messageRoute[1]}/${messageRoute[2]}`, body,
        tunnelAs(principal),
      )));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, error.detail);
      return send(res, 502, { error: "message_unavailable" });
    }
  }

  // ── Scheduled jobs: list metadata is page-scoped; bodies are fetched only on open
  // only on open ──────────────────────────────────────────────────────────
  // All three routes share one precondition: job_id shape, then visibility 404,
  // then the native Schedule adapter and a constructive allowlist. Cron is invisible to
  // a partner already, so it naturally 404s here too — never add a second
  // partner rule, or the two copies will drift.
  const cronJobPath = /^\/api\/cron\/job\/([^/]{1,64})(?:\/(runs|run))?(?:\/([^/]{1,128}))?$/.exec(path);
  if (req.method === "GET" && cronJobPath) {
    const jobId = decodeURIComponent(cronJobPath[1]);
    const kind = cronJobPath[2];
    const filename = cronJobPath[3] ? decodeURIComponent(cronJobPath[3]) : "";
    if (!isCronJobId(jobId)) return send(res, 400, { error: "invalid_job_id" });
    if (kind === "run" && !isCronRunFilename(filename)) {
      return send(res, 400, { error: "invalid_filename" });
    }
    if (kind !== "run" && filename) return send(res, 404, { error: "not_found" });
    try {
      // Schedule capability policy is enforced by the native adapter. It applies
      // owner matching too, so no Panel-side visibility surrogate is needed
      // visibility authority.
      if (!hasPermission(principal, "schedule.manage")) return send(res, 403, { error: "permission_required", permission: "schedule.manage" });

      if (kind === "runs") {
        const offset = Number(url.searchParams.get("offset") ?? "0");
        const limit = Number(url.searchParams.get("limit") ?? "50");
        if (!Number.isFinite(offset) || !Number.isFinite(limit)) {
          return send(res, 400, { error: "invalid_paging" });
        }
        const raw = await scheduleTool("runs", {
          job_id: jobId,
          offset: Math.max(0, Math.trunc(offset)),
          limit: Math.min(500, Math.max(1, Math.trunc(limit))),
        }, principal);
        const page = buildCronRuns(raw);
        return page ? send(res, 200, page) : send(res, 404, { error: "not_found" });
      }
      if (kind === "run") {
        const raw = await scheduleTool("output", { job_id: jobId, filename }, principal);
        const detail = buildCronRunDetail(raw);
        return detail ? send(res, 200, detail) : send(res, 404, { error: "not_found" });
      }
      const raw = await scheduleTool("get", { job_id: jobId }, principal);
      const detail = buildCronJobDetail(raw);
      if (!detail || detail.id !== jobId) return send(res, 404, { error: "not_found" });
      return send(res, 200, detail);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 502, {
        error: "cron_read_failed",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  // ── "My hands" ─────────────────────────────────────────────────────────
  //
  // Legacy OC API credential management (not Host/Agent onboarding).
  // Host readiness lives at /api/runtime/onboarding; activity here is not a heartbeat.
  // never touching env and never restarting the service:
  //   GET    /api/hands            this user's machine ledger, no token material
  //   POST   /api/hands            issue a new machine, returning an install
  //                                command shown exactly once
  //   DELETE /api/hands/<label>    revoke, taking effect within 60s
  //
  // Ownership is pinned by the private side from the request identity; the
  // panel never passes a user, so it cannot name someone else's.
  if (path === "/api/hands" || path.startsWith("/api/hands/")) {
    const detail = /^\/api\/hands\/([A-Za-z0-9][A-Za-z0-9._-]{0,47})$/.exec(path);

    if (req.method === "GET" && path === "/api/hands") {
      try {
        const out = await accountRequest("/v1/account/hands", "GET", ACCOUNT_API, undefined, principal.credential);
        return send(res, 200, { hands: out.hands ?? [] });
      }
      catch { return send(res, 502, { error: "hands_unavailable" }); }
    }

    if (req.method === "POST" && path === "/api/hands") {
      const body = (await readBody(req)) as { label?: unknown; engine?: unknown };
      const out = await accountRequest("/v1/account/hands", "POST", ACCOUNT_API, {
        label: String(body.label ?? ""),
        engine: String(body.engine ?? "cc"),
      }, principal.credential);
      if (out?.ok !== true || typeof out.token !== "string") {
        return send(res, 400, { error: String(out?.error ?? "hand_issue_failed") });
      }
      // the panel assembles the install command, since it is the only party that
      // knows the public base address — the private side only sees the tailnet
      // address, and the requester must never decide what address gets baked in
      const base = envStr("OC_PANEL_PUBLIC_URL", "").replace(/\/+$/, "");
      return send(res, 201, {
        ok: true,
        label: out.label,
        engine: out.engine,
        // the plaintext token appears in this one response only and cannot be
        // reproduced afterward even by the private side; the user must copy it now
        install_command: base
          ? `curl -fsSL ${base}/oc | OC_TOKEN=${out.token} sh`
          : `OC_TOKEN=${out.token} sh -c 'curl -fsSL <你的座舱地址>/oc | sh'`,
        token_shown_once: true,
      });
    }

    if (req.method === "DELETE" && detail) {
      const out = await accountRequest(
        `/v1/account/hands/${detail[1]}`,
        "DELETE",
        ACCOUNT_API,
        undefined,
        principal.credential,
      );
      // revoking someone else's machine and "no such machine" collapse to the same
      // not_found on the private side, passed through unchanged
      return out?.ok === true
        ? send(res, 200, { ok: true, note: "已撤销;公网网关最多 60 秒后完全失效。" })
        : send(res, 404, { error: "not_found" });
    }

    return send(res, 404, { error: "not_found" });
  }

  // ── The action plane ───────────────────────────────────────────────────
  //
  // The active and passive planes are two directions of the same context
  // compiler: the passive plane compresses unbounded system state into a
  // one-glance exception for a person; the active plane amplifies one vague
  // sentence into the most salient structured context for an agent.
  //
  // The action directory is a build-time closed set: allowing runtime action
  // registration would be an arbitrary prompt-injection surface.
  if (req.method === "GET" && path === "/api/actions") {
    const viewParam = url.searchParams.get("view");
    const view = (NAV_KEYS as readonly string[]).includes(viewParam ?? "")
      ? (viewParam as NavKey)
      : null;
    return send(res, 200, {
      flows: actionFlowsFor(principal.kind, view),
    });
  }

  // Capturing a thought or surfacing a conclusion is placed before the read-only
  // gate deliberately. OC App performs the tenant policy check and preserves
  // author attribution.
  if (req.method === "POST" && path === "/api/notebook/capture") {
    const checked = acceptCapture(await readBody(req), principal);
    if (!checked.ok) return send(res, 400, { error: "invalid_capture", detail: checked.reason });
    try {
      const call = captureToolCall(checked.value);
      const raw = await postOcApp("/v1/notebook/captures", call.args, tunnelAs(principal));
      const result = notebookCaptureResult(raw);
      if (!result) {
        return send(res, 422, { error: "rejected_by_authority", detail: "笔记权威拒绝了这次写入" });
      }
      const ref = result.ref;
      // once persisted it must leave a trace: an audit failure never rewrites a
      // business result that already happened, but it must not pretend nothing
      // was written
      const audit = await appendAudit({
        receipt_id: `notebook:${checked.value.note_kind}:${Date.now()}`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [ref],
        outcome: "applied",
        evidence_refs: checked.value.source_ref ? [ref, checked.value.source_ref] : [ref],
      }, principal);
      return send(res, 201, {
        ok: true,
        note_kind: checked.value.note_kind,
        relpath: result.relpath,
        bytes: typeof result.bytes === "number" ? result.bytes : checked.value.body.length,
        ref,
        audit,
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_authority",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  /*
   * There is no general Partner write gate. Product capabilities and resource
   * membership are checked by OC App using live Authorization. The Panel never
   * infers authority from founder/partner presentation kind.
   */

  // ── Notebook bodies, read on demand ────────────────────────────────────
  //
  // The page query already returned the index; bodies never enter it, so this route
  // is hit only when a person explicitly opens one entry.
  //
  // Notes are tenant-scoped. Authentication is required by the outer route;
  // OC App performs live authorization and preserves capture attribution.
  if (path === "/api/notebook/read") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const rel = (url.searchParams.get("path") ?? "").trim();
    // a second layer of defence: notebook_tools.read() validates on its own
    // side too, and this route does not depend on it
    if (!rel || rel.startsWith("/") || rel.includes("..") || rel.includes("\0")) {
      return send(res, 400, { error: "invalid_path", detail: "path 必须是 notebook 内的相对路径" });
    }
    try {
      const raw = await fetchOcApp(
        `/v1/notebook/read?ref=${encodeURIComponent(rel)}&byte_budget=20000`, tunnelAs(principal));
      const result = notebookReadResult(raw);
      if (!result) return send(res, 404, { error: "not_found", detail: "读不到这一篇" });
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  // ── Project Intent node bodies, one at a time ──────────────────────────
  //
  // The project page carries only the graph index; prose lives here, fetched when
  // a person actually opens a node. Structurally identical to Resource reads,
  // including the "not_found" answer for an unauthorized project.
  if (path === "/api/project-intent/read") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const checked = projectIntentReadRequest(url, principal);
    if ("error" in checked) {
      return send(res, checked.error === "not_found" ? 404 : 400, { error: checked.error });
    }
    try {
      const node = await fetchOcApp(
        `/v1/project-intent/read?node_ref=${encodeURIComponent(checked.ref)}`, tunnelAs(principal)) as Record<string, unknown>;
      // a node with no body is a legitimate state (title-only), so an empty
      // string is a real answer here, not a failure
      return send(res, 200, { ref: checked.ref, ...boundedText(String(node?.body ?? ""), checked.byteBudget) });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 404, { error: "not_found" });
    }
  }

  if (req.method === "POST" && path === "/api/cron/action") {
    const checked = acceptCronAction(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_cron_action", detail: checked.reason });
    try {
      // Schedule itself enforces the live schedule.manage capability.
      if (!hasPermission(principal, "schedule.manage")) return send(res, 403, { error: "permission_required", permission: "schedule.manage" });
      const call = cronActionToolCall(checked.value);
      const actionToSchedule: Record<string, string> = { cron_create: "create", cron_update: "update", cron_delete: "delete", cron_pause: "pause", cron_resume: "resume", cron_run_now: "run" };
      const raw = await scheduleTool(actionToSchedule[call.tool], call.args, principal);
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      // the cache must be cleared: without it, a paused job's old value keeps
      // posing as current for up to a minute, exactly the silent-stale-data
      // failure this repo guards against
      if (response?.ok !== true) {
        const detail = (response?.error as Record<string, unknown> | undefined)?.message;
        return send(res, 422, {
          error: "rejected_by_authority",
          detail: typeof detail === "string" ? detail : "定时任务权威拒绝了这次动作",
        });
      }
      const ref = cronActionRef(checked.value);
      const audit = await appendAudit({
        receipt_id: `cron:${checked.value.action}:${ref.slice("cron://".length)}:${Date.now()}`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [ref],
        outcome: "applied",
        evidence_refs: [ref],
      }, principal);
      // run_now's response carries status:"running", which the frontend polls
      // on; other actions return the job itself
      return send(res, 200, {
        ok: true,
        status: typeof response.status === "string" ? response.status : null,
        job: response.job ?? null,
        audit,
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_authority",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  // Managed graph (C1/C5/C6): status, history, diff, node history, revert and
  // explicit Task Profile upgrade. Authority stays with OC App; this only forwards.
  const graphReads: Record<string, string> = {
    "/api/graph/status": "/v1/graph/status",
    "/api/graph/history": "/v1/graph/history",
    "/api/graph/diff": "/v1/graph/diff",
    "/api/graph/node-history": "/v1/graph/node-history",
  };
  if (req.method === "GET" && graphReads[path]) {
    try {
      const query = new URL(req.url ?? "/", "http://cockpit.local").search;
      return send(res, 200, await fetchOcApp(graphReads[path] + query, tunnelAs(principal)),
        { "cache-control": "private, no-store" });
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, { error: "graph_rejected", detail: error.message });
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }
  const graphWrites: Record<string, string> = {
    "/api/graph/revert": "/v1/graph/revert",
    "/api/work/tasks/upgrade-profiles": "/v1/work/tasks/upgrade-profiles",
  };
  if (req.method === "POST" && graphWrites[path]) {
    try {
      const body = (await readBody(req)) as Record<string, unknown>;
      return send(res, 200, await postOcApp(graphWrites[path], body, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      if (error instanceof TunnelRejected) return send(res, error.status, { error: "graph_rejected", detail: error.message });
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }

  const acquisitionReads: Record<string, string> = {
    "/api/team/ops/acquisition-sources": "/v1/team/ops/acquisition-sources",
    "/api/team/ops/acquisitions": "/v1/team/ops/acquisitions",
    "/api/team/ops/acquisition": "/v1/team/ops/acquisition",
  };
  if (req.method === "GET" && acquisitionReads[path]) {
    try {
      const taskId = new URL(req.url ?? "/", "http://cockpit.local").searchParams.get("task_id");
      const suffix = path.endsWith("/acquisition")
        ? `?task_id=${encodeURIComponent(taskId ?? "")}` : "";
      return send(res, 200, await fetchOcApp(acquisitionReads[path] + suffix, tunnelAs(principal)));
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }
  const teamOpsDirect: Record<string, string> = {
    "/api/team/ops/acquisitions": "/v1/team/ops/acquisitions",
    "/api/team/ops/acquisition/search": "/v1/team/ops/acquisition/search",
    "/api/team/ops/acquisition/import": "/v1/team/ops/acquisition/import",
    "/api/team/ops/acquisition/stage": "/v1/team/ops/acquisition/stage",
    "/api/team/ops/acquisition/check": "/v1/team/ops/acquisition/check",
    "/api/team/ops/acquisition/control": "/v1/team/ops/acquisition/control",
    "/api/team/ops/acquisition/refine": "/v1/team/ops/acquisition/refine",
    "/api/team/ops/acquisition/change": "/v1/team/ops/acquisition/change",
    "/api/team/ops/acquisition/target-validation": "/v1/team/ops/acquisition/target-validation",
    "/api/team/ops/acquisition/submit": "/v1/team/ops/acquisition/submit",
    "/api/team/ops/acquisition/close": "/v1/team/ops/acquisition/close",
    "/api/team/ops/acquisition/promote": "/v1/team/ops/acquisition/promote",
    "/api/team/ops/tasksets": "/v1/team/ops/tasksets",
    "/api/team/ops/runs": "/v1/team/ops/runs",
    "/api/team/ops/routines": "/v1/team/ops/routines",
  };
  if (req.method === "POST" && teamOpsDirect[path]) {
    try {
      const body = (await readBody(req)) as Record<string, unknown>;
      const result = await postOcApp(teamOpsDirect[path], body, tunnelAs(principal));
      const created = new Set([
        "/api/team/ops/runs", "/api/team/ops/routines",
        "/api/team/ops/acquisition/change",
        "/api/team/ops/acquisition/target-validation", "/api/team/ops/acquisition/submit",
      ]);
      return send(res, created.has(path) ? 201 : 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }

  const promoteTeamRun = path.match(/^\/api\/team\/ops\/runs\/([^/]+)\/promote$/);
  if (req.method === "POST" && promoteTeamRun) {
    const body = (await readBody(req)) as { reason?: unknown };
    try {
      const result = await postOcApp("/v1/team/ops/run/promote", {
        run_id: decodeURIComponent(promoteTeamRun[1]),
        reason: String(body.reason ?? "").slice(0, 2000),
      }, tunnelAs(principal));
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }

  const teamRoutineAction = path.match(/^\/api\/team\/ops\/routines\/([^/]+)\/(disable|restore|run)$/);
  if (req.method === "POST" && teamRoutineAction) {
    const body = (await readBody(req)) as { dry_run?: unknown };
    const operation = teamRoutineAction[2];
    const target = operation === "disable" ? "/v1/team/ops/routine/disable"
      : operation === "restore" ? "/v1/team/ops/routine/restore"
        : "/v1/team/ops/routine/run";
    try {
      const result = await postOcApp(target, {
        routine_id: decodeURIComponent(teamRoutineAction[1]),
        ...(operation === "run" ? { dry_run: body.dry_run === true } : {}),
      }, tunnelAs(principal));
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }

  const draftDecision = path.match(/^\/api\/team\/drafts\/([^/]+)\/decision$/);
  if (req.method === "POST" && draftDecision) {
    const draftId = decodeURIComponent(draftDecision[1]);
    const body = (await readBody(req)) as { decision?: unknown; note?: unknown };
    const decision = String(body.decision ?? "");
    if (decision !== "approve" && decision !== "dismiss" && decision !== "revise") {
      return send(res, 400, { error: "invalid_decision", detail: "decision 须是 approve | dismiss | revise" });
    }
    try {
      const result = await postOcApp("/v1/team/draft-decision", {
        draft_id: draftId,
        decision,
        note: body.note == null ? null : String(body.note).slice(0, 1000),
      }, tunnelAs(principal));
      return send(res, 200, { draft_id: draftId, decision, result });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_authority", detail: (error as Error).message });
    }
  }

  if (req.method === "POST" && path === "/api/intent") {
    const body = (await readBody(req)) as Record<string, unknown>;
    const checked = accept(body);
    if (!checked.ok) return send(res, 400, { error: "rejected", detail: checked.reason });
    if (checked.intent.target === "project") {
      return send(res, 409, {
        error: "agent_only_project_creation",
        detail: "Project 必须由 Agent 在目标机器确认并绑定目录后创建。",
      });
    }
    const source = acceptRecordSource(body.source_ref);
    if (!source.ok) return send(res, 400, { error: "bad_source_ref", detail: source.reason });
    if (source.ref && checked.intent.target !== "resource") {
      return send(res, 400, { error: "bad_source_ref", detail: "source_ref 只用于 Project Resource 候选" });
    }

    try {
      const out = await applyCheckedIntent(checked.intent, principal);
      const evidence = [
        ...evidenceFor(checked.intent),
        ...(source.ref ? [{ label: source.ref, href: source.ref }] : []),
      ];
      const audit = await appendAudit(intentRecord(checked.intent, evidence), principal);
      return send(res, 200, { id: checked.intent.id, state: checked.intent.target === "team" ? "submitted" : "applied", result: out, audit });
    } catch (e) {
      // a hidden failure is the worst kind: an unwritten change must say so, never
      // pretend it was accepted
      if (e instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: e.detail });
      }
      return send(res, 422, { error: "rejected_by_authority", detail: (e as Error).message });
    }
  }

  if (req.method === "POST" && path === "/api/records/retry") {
    const body = (await readBody(req)) as { record?: unknown; retry_token?: unknown };
    if (!verifyRecordRetry(interactionSecret, body.retry_token, body.record)) {
      return send(res, 409, {
        error: "record_retry_mismatch",
        detail: "审计重试内容已改变或服务已重启;不能代写任意记录",
      });
    }
    return send(res, 200, await appendAudit(body.record, principal));
  }

  return send(res, 404, { error: "not_found" });
}

const server = createServer((req, res) => {
  handle(req, res).catch((e) => {
    send(res, 500, { error: "internal", detail: e instanceof Error ? e.message : String(e) });
  });
});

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
  console.log(`oc-cockpit panel ${config.host}:${config.port} · OC App=${TUNNEL.appUrl || "(未配置)"} · Account 准入 · Workbench SSO=${OIDC ? "on" : "off"}`);
});
