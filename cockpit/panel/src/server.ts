import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { randomBytes } from "node:crypto";
import { config, envStr, isDev } from "./config.js";
import { resolve, tokenFrom } from "../../shared/admission.js";
import {
  SESSION_COOKIE,
  clearedCookie,
  cookieFrom,
  createLoginThrottle,
  loginEnabled,
  sessionCookie,
} from "./session.js";
import {
  authenticatePrincipal,
  brainPrincipalFromSession,
  issueBrainSession,
  issuePrincipalSession,
  principalFromSession,
  principalLoginEnabled,
  principalOf,
  scopeCockpit,
  type BrainUser,
  type Principal,
} from "./principal.js";
import { callTool, fetchCockpitBackend, fetchSnapshot, postCockpitBackend, readResource, tunnelEnabled, tunnelOptions, TunnelUnreachable } from "./tunnel.js";
import { accountApiOptions, accountRequest, AccountApiUnreachable } from "./account-api.js";
import { distributionApiOptions, distributionRequest } from "./distribution-api.js";
import { conversationApiOptions, conversationRequest, ConversationApiUnreachable } from "./conversation-api.js";
import { scheduleApiOptions, scheduleRequest, ScheduleApiUnreachable } from "./schedule-api.js";
import { deskApiOptions, deskRequest, DeskApiUnreachable } from "./desk-api.js";
import { notebookApiOptions, notebookRead, NotebookApiUnreachable } from "./notebook-api.js";
import { projectIntentApiOptions, projectIntentRead } from "./project-intent-api.js";
import { dismissActivity } from "./activity-api.js";
import { controlAgentRun, getAgentRun, observeAgentRun, runnerRelayOptions,
  startAgentRun, RunnerRelayUnreachable } from "./runner-relay.js";
import { boundedText, deskMutationRequest, deskReadRequest, MAX_DESK_WRITE_BYTES,
  memoryReadRequest, projectIntentReadRequest } from "./authority.js";
import {
  acceptAgentStart,
  acceptApproval,
  acceptClarify,
  acceptMessage,
  buildAgentObservation,
  buildAgentRun,
  isAgentId,
  isTerminalStatus,
} from "./agent.js";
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
import { project } from "./project.js";
import { accept } from "./intents.js";
import { intentToolCall } from "./intent-tool.js";
import { acceptWorkItemCreate, workItemResult, workItemToolCall } from "./work-items.js";
import { acceptProjectCreate } from "./project-create.js";
import {
  acceptRecordSource,
  intentRecord,
  persistRecord,
  verifyRecordRetry,
} from "./records.js";
import type {
  ApprovalBindingPrepareRequest,
  ApprovalBindingPrepareResponse,
  ApprovalPrepareRequest,
  ApprovalPrepareResponse,
  AuditStatus,
  RecordAppendRequest,
} from "../../contract/receipt.js";
import type { Intent } from "../../contract/intent.js";
import type { CockpitSnapshot } from "../../contract/cockpit.js";
import { loadSemanticCatalog } from "./semantic/catalog.js";
import {
  acceptBoardAction,
  boardActionToolCall,
  boardCardVisible,
  buildBoardCardDetail,
} from "./board.js";
import { actionFlowsFor } from "./actions/registry.js";
import { acceptCapture, captureToolCall } from "./actions/capture.js";
import { notebookRef } from "../../contract/notebook.js";
import { NAV_KEYS, type NavKey } from "../../contract/surface.js";
import type { ApprovalArgs } from "./approval.js";

/**
 * The cockpit panel service: one of two services, the other being `gateway/`, the
 * public hand-facing gateway — separate processes, never importing each other.
 * The split is by audience: this one serves the founder's browser, `gateway`
 * serves hands on any machine.
 *
 * API contract:
 *   GET  /api/cockpit  → CockpitSnapshot (read-only for the frontend)
 *   POST /api/agent/*  → the agent relay, the only ask/execute entry point,
 *                        through the Runner-owned relay to background Hermes
 *   POST /api/intent   → { id, state:"applied", result }, taking effect
 *                        immediately through the tunnel; a failure fails
 *                        honestly, with no bus wait queue
 *   POST /api/records/retry → retries only this process's HMAC-bound
 *                        metadata-only receipts
 * Every successful answer/change/card write carries an audit status of
 * recorded|pending; an audit failure never rewrites a business result that
 * already happened.
 * Admission surface (session.ts): GET /api/me, POST /api/login, POST /api/logout.
 *
 * Zero dependencies (node: built-ins only): this runs on a public machine, and
 * one fewer package is one less supply-chain attack surface.
 */

/**
 * The snapshot cache, keyed by principal.
 *
 * A single unkeyed cache variable is correct for one user but a silent
 * cross-tenant leak for several: A's request fills the cache, and B's request
 * inside the 60s TTL gets A's snapshot back — no error, just someone else's data
 * handed over. The same bug shape exists on the private side and must be fixed
 * there too; fixing only one side leaves the whole chain leaking.
 */
const snapshotCache = new Map<string, { snap: CockpitSnapshot; at: number }>();
const SNAPSHOT_TTL_MS = 60_000;
/** Cache entry cap: the bucketing dimension itself must not become a memory amplifier. */
const MAX_CACHED_PRINCIPALS = 64;

function invalidateSnapshot(principalId?: string): void {
  if (principalId === undefined) snapshotCache.clear();
  else snapshotCache.delete(principalId);
}

/** A process-level signing key for draft confirmations. A restart invalidates old
 * drafts rather than introducing a database or a second source of truth. */
const interactionSecret = randomBytes(32);

/** Login failure throttling. A password is brute-forceable in a way a token is
 * not, so it needs its own gate. */
const loginThrottle = createLoginThrottle();

// Model quota bucketing retired along with quota.ts: the cockpit no longer makes
// model calls itself, so it needs no model quota. Rate limiting for the relay
// path lives on background Hermes.

const TUNNEL = tunnelOptions();
const RUNNER_RELAY = runnerRelayOptions();
const ACCOUNT_API = accountApiOptions();
const DISTRIBUTION_API = distributionApiOptions();
const CONVERSATION_API = conversationApiOptions();
const SCHEDULE_API = scheduleApiOptions();
const DESK_API = deskApiOptions();
const NOTEBOOK_API = notebookApiOptions();
const PROJECT_INTENT_API = projectIntentApiOptions();
const RECORD_TIMEOUT_MS = 3_000;

function publicPrincipal(principal: Principal): { kind: Principal["kind"]; id: string } {
  return { kind: principal.kind, id: principal.id };
}

/**
 * A session backed by the private-side user table → a Principal.
 *
 * Two steps: verify the signature to extract the claim (a pure function), then
 * check the epoch is still current — this is where kicking a user out lands.
 * The epoch query is cached for 60s, the same SLA as admission revocation.
 * Without caching, every request tunnels through; without checking it at all, a
 * kicked-out user stays logged in until the session TTL expires.
 */
const epochCache = new Map<string, { epoch: number; at: number }>();
const EPOCH_CACHE_MS = 60_000;

async function currentEpoch(userId: string): Promise<number | null> {
  const hit = epochCache.get(userId);
  if (hit && Date.now() - hit.at < EPOCH_CACHE_MS) return hit.epoch;
  try {
    const doc = await accountRequest(`/v1/account/session-epoch?user_id=${encodeURIComponent(userId)}`, "GET", ACCOUNT_API);
    if (doc.ok !== true || typeof doc.epoch !== "number") return null;
    if (epochCache.size >= 256) epochCache.clear();
    epochCache.set(userId, { epoch: doc.epoch, at: Date.now() });
    return doc.epoch;
  } catch {
    // Unreachable is not the same as invalid. A broken tunnel should surface as a
    // downstream 503, not kick everyone out.
    return hit ? hit.epoch : null;
  }
}

/** Ask the native Account adapter to verify a password once; unreachable returns null, leaving the
 * env fallback or an honest failure. */
async function authenticateAgainstAccount(user: string, password: string): Promise<BrainUser | null> {
  try {
    const doc = await accountRequest("/v1/account/authenticate", "POST", ACCOUNT_API, { user_id: user, password });
    if (doc.ok !== true || doc.account == null || typeof doc.account !== "object") return null;
    const u = doc.account as Record<string, unknown>;
    if (typeof u.id !== "string" || (u.role !== "owner" && u.role !== "member")) return null;
    return {
      id: u.id,
      role: u.role,
      session_epoch: typeof u.session_epoch === "number" ? u.session_epoch : 1,
    };
  } catch {
    return null;
  }
}

/**
 * Which projects this user can see.
 *
 * The truth source is the project declaration layer's `members`, reverse-indexed
 * at read time. This replaces an env list that needed a restart to change and
 * was a second copy of the declaration layer's own truth.
 *
 * Cached for 60s. Unavailable returns empty rather than guessing: guessing too
 * much is a privilege escalation, guessing too little is only a temporarily
 * empty page plus a downstream 503, which is recoverable.
 */
const projectsCache = new Map<string, { projects: string[]; at: number }>();

async function authorizedProjects(userId: string): Promise<string[]> {
  const hit = projectsCache.get(userId);
  if (hit && Date.now() - hit.at < EPOCH_CACHE_MS) return hit.projects;
  try {
    const doc = await accountRequest("/v1/account/projects", "GET", { ...ACCOUNT_API, principal: userId });
    if (doc.ok !== true || !Array.isArray(doc.projects)) return hit?.projects ?? [];
    const projects = doc.projects.filter((p): p is string => typeof p === "string");
    if (projectsCache.size >= 256) projectsCache.clear();
    projectsCache.set(userId, { projects, at: Date.now() });
    return projects;
  } catch {
    return hit?.projects ?? [];
  }
}

async function brainPrincipal(cookie: string | null): Promise<Principal | null> {
  // Extract identity from the verified signature first, then use it to query
  // authorized projects — the order cannot reverse, since the query itself needs
  // a principal, and a principal can only come from an already-verified session.
  const shell = brainPrincipalFromSession(cookie, config.login, () => []);
  if (!shell) return null;
  const live = await currentEpoch(shell.principal.id);
  // live === null means the brain is unreachable: let it through so downstream
  // reports 503, rather than misreading it as kicked out.
  if (live !== null && live !== shell.epoch) return null;
  if (shell.principal.kind === "founder") return shell.principal;
  // authorized projects come from the declaration layer's members, never from the
  // session — putting them in the session would mean a members change needs a re-login
  return { ...shell.principal, projects: await authorizedProjects(shell.principal.id) };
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
  return principal ? { ...TUNNEL, principal: principal.id } : TUNNEL;
}

function relayAs(principal: Principal | null) {
  return principal ? { ...RUNNER_RELAY, principal: principal.id } : RUNNER_RELAY;
}

async function appendAudit(record: RecordAppendRequest, principal: Principal): Promise<AuditStatus> {
  const audit = await persistRecord(
    record,
    interactionSecret,
    (payload) => postCockpitBackend("/v1/receipts", payload as unknown as Record<string, unknown>,
      tunnelAs(principal)),
  );
  if (audit.state === "recorded") invalidateSnapshot(principal.id);
  return audit;
}

function preparedApproval(raw: unknown, expectedSource: string): ApprovalArgs {
  const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Partial<ApprovalPrepareResponse>
    : null;
  if (
    result?.ok !== true ||
    typeof result.approval_ref !== "string" ||
    result.approval_choice !== "once" ||
    typeof result.approval_source !== "string" ||
    result.approval_source !== expectedSource
  ) {
    throw new Error("approval_prepare 未返回可透传的确认三元组");
  }
  return {
    approval_ref: result.approval_ref,
    approval_choice: "once",
    approval_source: result.approval_source,
  };
}

function preparedApprovalBinding(raw: unknown, expectedSource: string): ApprovalArgs {
  const approval = preparedApproval(raw, expectedSource);
  const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Partial<ApprovalBindingPrepareResponse>
    : null;
  if (typeof result?.approval_binding !== "string" || !result.approval_binding.startsWith("approval-binding:")) {
    throw new Error("approval_binding_prepare 未返回一次性确认绑定");
  }
  return { ...approval, approval_binding: result.approval_binding };
}

async function prepareApproval(args: ApprovalPrepareRequest, principal: Principal): Promise<ApprovalArgs> {
  const raw = await callTool("approval_prepare", args as unknown as Record<string, unknown>,
    tunnelAs(principal), RECORD_TIMEOUT_MS);
  return preparedApproval(raw, args.source);
}

async function prepareApprovalBinding(args: ApprovalBindingPrepareRequest, principal: Principal): Promise<ApprovalArgs> {
  const raw = await callTool("approval_binding_prepare", args as unknown as Record<string, unknown>,
    tunnelAs(principal), RECORD_TIMEOUT_MS);
  return preparedApprovalBinding(raw, args.source);
}

/**
 * L2 sessions: the panel only proxies the native OC App Conversation domain.
 *
 * Not stored on the panel because it runs on a publicly exposed machine with no
 * persistent state by design, and the split criterion is that anything needing
 * to be *remembered* belongs to the private side. Storing it here would add the
 * public surface's first file on disk, lost on any machine change and leaked on
 * any compromise.
 *
 * The private side stores only the index and each turn's question text, never
 * the answer body — the answer lives in the background Hermes run.
 */
/**
 * Forwarding for the L2 session tools.
 *
 * `owner` is no longer passed as a parameter: the private side reads it from the
 * request identity. It used to be caller-supplied and unvalidated, so anyone
 * reaching these tools could pass someone else's owner string and read or delete
 * their session. Leaving the parameter in place would keep the backdoor open, so
 * it is removed rather than validated.
 */
async function sessionTool(
  tool: string,
  args: Record<string, unknown>,
  principal: Principal,
): Promise<Record<string, unknown>> {
  const id = typeof args.session_id === "string" ? args.session_id : "";
  try {
    if (tool === "session_list") return await conversationRequest("/v1/conversations", "GET", CONVERSATION_API, principal.id);
    if (tool === "session_create") return await conversationRequest("/v1/conversations", "POST", CONVERSATION_API, principal.id, args);
    if (tool === "session_get") return await conversationRequest(`/v1/conversations/${encodeURIComponent(id)}`, "GET", CONVERSATION_API, principal.id);
    if (tool === "session_delete") return await conversationRequest(`/v1/conversations/${encodeURIComponent(id)}`, "DELETE", CONVERSATION_API, principal.id);
    if (tool === "session_append_turn") return await conversationRequest(`/v1/conversations/${encodeURIComponent(id)}/turns`, "POST", CONVERSATION_API, principal.id, args);
    return { ok: false, error: "unknown_session_operation" };
  } catch (error) {
    if (error instanceof ConversationApiUnreachable) return { ok: false, error: "session_store_unavailable" };
    const status = (error as Error & { status?: number }).status;
    return { ok: false, error: status === 404 ? "not_found" : String((error as Error).message || "session_store_unavailable") };
  }
}

async function scheduleTool(operation: string, args: Record<string, unknown>, principal: Principal): Promise<Record<string, unknown>> {
  if (principal.kind !== "founder") return { ok: false, error: { code: "not-found", message: "schedule job not found" } };
  try { return await scheduleRequest(operation, args, SCHEDULE_API, principal.id); }
  catch (error) {
    if (error instanceof ScheduleApiUnreachable) throw new TunnelUnreachable(error.detail);
    const status = (error as Error & { status?: number }).status;
    return { ok: false, error: { code: status === 404 ? "not-found" : "schedule-rejected", message: String((error as Error).message) } };
  }
}
async function deskTool(operation: string, args: Record<string, unknown>, principal: Principal): Promise<Record<string, unknown>> {
  try { return await deskRequest(operation, args, DESK_API, principal.id); }
  catch (error) { if (error instanceof DeskApiUnreachable) throw new TunnelUnreachable(error.detail); throw error; }
}

async function loadCockpit(principal: Principal, force = false): Promise<CockpitSnapshot> {
  const key = principal.id;
  const hit = snapshotCache.get(key);
  if (!force && hit && Date.now() - hit.at < SNAPSHOT_TTL_MS) return hit.snap;

  // The tunnel is the only path; the public side holds no copy of private data.
  // There is no bus fallback — a fallback looks kind but actually lets the panel
  // silently show stale data under a hidden failure: it looks normal while no
  // longer reflecting reality. An error is preferred.
  if (!tunnelEnabled(TUNNEL)) {
    throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  }
  const raw = await fetchSnapshot(tunnelAs(principal));
  const snap = project(raw, []);   // there is no pending-intent replay queue on the tunnel path
  if (snapshotCache.size >= MAX_CACHED_PRINCIPALS) snapshotCache.clear();
  snapshotCache.set(key, { snap, at: Date.now() });
  return snap;
}

function semanticHealth(): { ok: boolean; revision?: string } {
  try {
    const founder = loadSemanticCatalog("founder");
    loadSemanticCatalog("partner");
    return { ok: true, revision: founder.revision.slice(0, 12) };
  } catch {
    return { ok: false };
  }
}

function send(res: ServerResponse, status: number, body: unknown, extraHeaders?: Record<string, string>): void {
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

async function readBody(req: IncomingMessage, limit = 64 * 1024): Promise<unknown> {
  const chunks: Buffer[] = [];
  let size = 0;
  for await (const chunk of req) {
    size += (chunk as Buffer).length;
    if (size > limit) throw new Error("请求体过大");
    chunks.push(chunk as Buffer);
  }
  if (!chunks.length) return {};
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

function intentTargetRef(intent: Intent): string {
  const slug = intent.slug ?? "unknown";
  // Memory's public command names a project but its durable target is that
  // project's Memory authority; the write boundary deliberately binds the
  // project reference after host resolution.
  if (intent.target === "memory") return `project://${slug}`;
  return `${intent.target}://${slug}`;
}

async function intentApproval(
  intent: Intent,
  draftPayload: Record<string, unknown>,
  principal: Principal,
): Promise<ApprovalArgs | undefined> {
  if (intent.target === "team") return undefined;
  const call = intentToolCall(intent);
  return prepareApprovalBinding({
    mutation: call.tool,
    command: draftPayload,
    source: "cockpit:intent",
    target_refs: [intentTargetRef(intent)],
  }, principal);
}

async function applyIntent(intent: Intent, principal: Principal): Promise<unknown> {
  // Goal and Area have native OC controllers.  A deliberate Panel submission
  // is the human confirmation, so these declarations do not need a legacy
  // Brain approval-binding shim.  Keep every other intent on its current path
  // until its own native authority exists.
  if (intent.target === "goal" || intent.target === "area") {
    const call = intentToolCall(intent);
    return postCockpitBackend("/v1/attention", { target: intent.target, ...call.args }, tunnelAs(principal));
  }
  if (intent.target === "team") {
    return callTool("team_draft_create", {
      kind: intent.scope === "role" ? "role_candidate" : "scope_change",
      title: intent.title ?? `${intent.scope}:${intent.slug}`,
      reason: "cockpit 提交的 team 声明变更;按新架构先进入候选审批队列。",
      effect: "批准后经 team_upsert 写入 Team/Capability 声明源并运行 validate_roster。",
      name: intent.slug,
      target_scope: intent.scope,
      body: intent.content,
      source: "cockpit",
      created_by: principal.id,
      project: "one-creator",
    }, tunnelAs(principal));
  }
  const baseCall = intentToolCall(intent);
  const approval = await intentApproval(intent, baseCall.args, principal);
  const call = approval ? intentToolCall(intent, approval) : baseCall;
  return callTool(call.tool, call.args, tunnelAs(principal));
}

function evidenceFor(intent: Intent): { label: string; href: string }[] {
  const slug = intent.slug ?? "unknown";
  if (intent.target === "memory") return [{ label: `${slug} 项目记忆`, href: `brain-mcp://memory/${slug}` }];
  if (intent.target === "project") return [{ label: `${slug} 项目声明`, href: `repo://one-creator/oc_app/domains/project/infrastructure/declaration_data/${slug}.yaml` }];
  if (intent.target === "goal") return [{ label: `${slug} 目标声明`, href: "repo://one-creator/oc_app/domains/goal/infrastructure/declaration_data/goals.yaml" }];
  if (intent.target === "area") return [{ label: `${slug} 领域声明`, href: "repo://one-creator/oc_app/domains/goal/infrastructure/declaration_data/areas.yaml" }];
  const href = intent.scope === "role"
    ? "repo://one-creator/team/core/roster.yaml"
    : "repo://one-creator/capability/core/catalog.yaml";
  return [{ label: `${slug} 团队声明`, href }];
}

async function applyCheckedIntent(intent: Intent, principal: Principal): Promise<unknown> {
  if (!tunnelEnabled(TUNNEL)) throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  const result = await applyIntent(intent, principal);
  // The declaration layer is shared, so a change by anyone should be visible to
  // everyone — the whole table invalidates, not just the caller's row. Unlike
  // owner-scoped business resources, deliberately.
  invalidateSnapshot();
  return result;
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const path = url.pathname;

  if (path === "/api/health") {
    return send(res, 200, {
      ok: true,
      dev: isDev(),
      login_bypass: config.login.bypass,
      semantic: semanticHealth(),
    });
  }

  const wantsLogin = principalLoginEnabled(config.login, config.partners);
  const cookie = cookieFrom(req.headers.cookie, SESSION_COOKIE);
  // Two parallel session legs: the private-side user-table-backed session, the
  // new primary path, and an env-backed session, the bootstrap and rollback path
  // retired after one release cycle. The primary is tried first, as the
  // authority; the fallback covers only what it does not recognize.
  let principal = await brainPrincipal(cookie);
  if (principal === null && wantsLogin) {
    principal = principalFromSession(cookie, config.login, config.partners);
  }

  // The frontend asks on startup whether login is needed and whether it is
  // already logged in. Unguarded by design (otherwise the login page could never
  // be reached), and it leaks no credentials — only a few booleans and the
  // logged-in user's own name. `bypass` is surfaced here too, so a no-login
  // configuration stays visible on screen rather than being forgotten.
  if (req.method === "GET" && path === "/api/me") {
    return send(res, 200, {
      login_required: wantsLogin,
      authed: !wantsLogin || principal !== null,
      user: principal?.id ?? null,
      principal: principal
        ? publicPrincipal(principal)
        : (!wantsLogin ? { kind: "founder", id: config.login.user || "founder" } : null),
      bypass: config.login.bypass,
    });
  }

  if (req.method === "POST" && path === "/api/login") {
    if (!wantsLogin) return send(res, 200, { ok: true, user: null, login_required: false });

    const who = req.socket.remoteAddress ?? "unknown";
    const wait = loginThrottle.blockedFor(who);
    if (wait > 0) {
      return send(
        res,
        429,
        { error: "too_many_attempts", detail: `尝试过于频繁,请 ${wait} 秒后再试`, retry_after_sec: wait },
        { "retry-after": String(wait) },
      );
    }

    const body = (await readBody(req)) as { user?: unknown; password?: unknown };
    const who_ = String(body.user ?? "");
    const pass_ = String(body.password ?? "");

    // ── Leg 1: OC App Account authority ─────────────────────────────────────
    const brainUser = await authenticateAgainstAccount(who_, pass_);
    if (brainUser) {
      loginThrottle.reset(who);
      const principal = principalOf(brainUser, []);
      return send(
        res,
        200,
        { ok: true, user: principal.id, principal: publicPrincipal(principal), login_required: true },
        { "set-cookie": sessionCookie(issueBrainSession(brainUser, config.login), config.login) },
      );
    }

    // ── Leg 2: env, the bootstrap/rollback path, retired after one release cycle ──
    const matched = authenticatePrincipal(who_, pass_, config.login, config.partners);
    if (!matched) {
      loginThrottle.fail(who);
      // never distinguish a wrong username from a wrong password: doing so hands
      // out a username-enumeration oracle
      return send(res, 401, { error: "bad_credentials", detail: "用户名或密码不对" });
    }

    loginThrottle.reset(who);
    return send(
      res,
      200,
      { ok: true, user: matched.principal.id, principal: publicPrincipal(matched.principal), login_required: true },
      { "set-cookie": sessionCookie(issuePrincipalSession(matched), matched.session) },
    );
  }

  // Setting a password from an invite code deliberately requires no identity: a
  // valid invite holder by definition has none yet. The invite code itself is
  // the defence — one-time, time-limited, and stored only as a hash. Placed
  // before the admission gate, or a new user could never get in.
  if (req.method === "POST" && path === "/api/activate") {
    const who2 = req.socket.remoteAddress ?? "unknown";
    const wait2 = loginThrottle.blockedFor(who2);
    if (wait2 > 0) {
      return send(res, 429, { error: "too_many_attempts", retry_after_sec: wait2 },
        { "retry-after": String(wait2) });
    }
    const body = (await readBody(req)) as { code?: unknown; password?: unknown };
    try {
      const doc = await accountRequest("/v1/account/activate", "POST", ACCOUNT_API, {
        code: String(body.code ?? ""),
        password: String(body.password ?? ""),
      });
      if (doc.ok !== true) {
        loginThrottle.fail(who2);
        // a wrong, expired, or already-used code all collapse to one invalid_invite on the private side, and it is passed through unchanged
        return send(res, 400, { error: String(doc.error ?? "invalid_invite") });
      }
      loginThrottle.reset(who2);
      const user = doc.user as BrainUser;
      const principal = principalOf(user, []);
      return send(res, 200,
        { ok: true, user: principal.id, principal: publicPrincipal(principal) },
        { "set-cookie": sessionCookie(issueBrainSession(user, config.login), config.login) });
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      return send(res, 502, { error: "activate_failed" });
    }
  }

  if (req.method === "POST" && path === "/api/logout") {
    return send(res, 200, { ok: true }, { "set-cookie": clearedCookie(config.login) });
  }

  // Application-layer admission, replacing network-layer admission: a person
  // uses a login session, a machine uses an admission token, either passing
  // lets the request through. Neither being configured means dev mode, handled
  // inside `verify`.
  const token = tokenFrom(req.headers);
  if (principal === null) {
    // machine surface: an admission token → identity. `resolve`, not `verify` —
    // passing still needs to know who
    const identity = await resolve(token, { ...config, brainUrl: TUNNEL.brainUrl });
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
      principal = principalOf({ id: identity.user, role: "member", session_epoch: 1 }, []);
    } else if (isDev()) {
      // neither lock configured means local development: an explicitly named dev
      // identity is used rather than impersonating the founder, so audit rows and
      // owner fields show at a glance this is an unguarded environment
      principal = { kind: "founder", id: "dev" };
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

  if (req.method === "GET" && path === "/api/cockpit") {
    /*
     * This route was once the only one missing the TunnelUnreachable → 503
     * mapping applied everywhere else, and it happens to be the panel's primary
     * data route.
     *
     * The consequence was not leaking or serving stale data — that invariant
     * held — but a wrong failure narrative: the frontend read a generic 500 as
     * "unknown error" instead of the correct "brain unreachable", showing the
     * user a half-technical, half-garbled message.
     *
     * Caught and pinned by e2e's unreachable-shape check.
     */
    try {
      const snap = await loadCockpit(principal, url.searchParams.get("refresh") === "1");
      return send(res, 200, scopeCockpit(snap, principal));
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  const boardCardPath = /^\/api\/board\/card\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && boardCardPath) {
    const cardId = boardCardPath[1];
    const board = url.searchParams.get("board") ?? "";
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(board)) {
      return send(res, 400, { error: "invalid_board" });
    }
    try {
      const scoped = scopeCockpit(await loadCockpit(principal), principal);
      // Same 404 for invisible and nonexistent Cards:Partner must not get an existence oracle.
      if (!boardCardVisible(scoped, board, cardId)) {
        return send(res, 404, { error: "not_found" });
      }
      const raw = await fetchCockpitBackend(`/v1/board/card/${encodeURIComponent(cardId)}?board=${encodeURIComponent(board)}`,
        tunnelAs(principal));
      const detail = buildBoardCardDetail(raw);
      if (!detail || detail.id !== cardId) return send(res, 404, { error: "not_found" });
      return send(res, 200, detail);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 502, {
        error: "board_read_failed",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  // ── Scheduled jobs, read on demand: bodies never enter the snapshot, fetched
  // only on open ──────────────────────────────────────────────────────────
  // All three routes share one precondition: job_id shape, then visibility 404,
  // then callTool, then a constructive allowlist. cron is entirely invisible to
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
      // Schedule is founder-only by domain policy.  The native adapter applies
      // owner matching too, so no Cockpit snapshot is needed as a surrogate
      // visibility authority.
      if (principal.kind !== "founder") return send(res, 404, { error: "not_found" });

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
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 502, {
        error: "cron_read_failed",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  // ── Retired entirely ────────────────────────────────────────────────────
  //
  // The panel once held its own function-calling loop with its own LLM key,
  // quota, and run store. Now there is exactly one path for asking OC a
  // question or having it do work: the agent relay to background Hermes. The
  // cockpit side makes no model calls at all, and no compatibility route is
  // kept, so nobody mistakes this as still reachable.

  // ── 存量入口的处置 ─────────────────────────────────────────────────────
  //
  //   POST /api/activity/dismiss   记下「这个目录不会变成项目」
  //
  // 只有这一条写路由,而且它只做减法:撤下一条建议。反向的那一步(把候选变成
  // Project)不在这里 —— 那要建对象、要人确认、area 必填,走 project 自己的写口。
  // 观测面永不创建业务对象,这条边界在这里同样成立。
  if (path === "/api/activity/dismiss" && req.method === "POST") {
    const body = (await readBody(req)) as {
      machine?: unknown; repo_root?: unknown; reason?: unknown;
    };
    const machine = String(body.machine ?? "").trim();
    const repoRoot = String(body.repo_root ?? "").trim();
    if (!machine || !repoRoot) return send(res, 400, { error: "machine_and_repo_root_required" });
    const out = await dismissActivity({
      machine,
      entries: [{ repo_root: repoRoot, reason: String(body.reason ?? "").slice(0, 400) }],
    }) as Record<string, unknown>;
    return out?.ok === true
      ? send(res, 200, { ok: true })
      : send(res, 502, { error: String(out?.error ?? "dismiss_failed") });
  }

  // ── "My hands" ─────────────────────────────────────────────────────────
  //
  // The complete flow for onboarding a machine lives on these three routes,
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
      try { return send(res, 200, { hands: (await distributionRequest("/v1/hands", "POST", { ...DISTRIBUTION_API, principal: principal.id }, { list: true })).hands ?? [] }); }
      catch { return send(res, 502, { error: "hands_unavailable" }); }
    }

    if (req.method === "POST" && path === "/api/hands") {
      const body = (await readBody(req)) as { label?: unknown; engine?: unknown };
      const out = await distributionRequest("/v1/hands", "POST", { ...DISTRIBUTION_API, principal: principal.id }, {
        label: String(body.label ?? ""),
        engine: String(body.engine ?? "cc"),
      }) as Record<string, unknown>;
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
      const out = await distributionRequest(`/v1/hands/${detail[1]}`, "DELETE", { ...DISTRIBUTION_API, principal: principal.id }) as Record<string, unknown>;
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
      // the frontend decides from this whether to show a "this may take a while"
      // hint — when uncertain, ask rather than gamble
      hermes_runtime_available: false,
    });
  }

  // ── L2 sessions ────────────────────────────────────────────────────────
  //
  // The panel only forwards; storage is on the private side, since a session is
  // something to remember. The private side stores only the index and each
  // turn's question text, never the answer body; owner isolation and anchor
  // validation live there too — validation belongs at the authority, not the
  // forwarder, since a forwarder's validation can be bypassed and the
  // authority's cannot.
  if (req.method === "GET" && path === "/api/sessions") {
    const out = await sessionTool("session_list", {}, principal);
    return out.ok === true
      ? send(res, 200, { groups: out.groups ?? [] })
      : send(res, 502, { error: "session_store_unavailable", detail: String(out.error ?? "") });
  }

  if (req.method === "POST" && path === "/api/sessions") {
    const body = await readBody(req);
    const source = body != null && typeof body === "object" && !Array.isArray(body)
      ? (body as Record<string, unknown>)
      : {};
    const out = await sessionTool("session_create", {
      runtime: "panel",
      ...(source.anchor === undefined ? {} : { anchor: source.anchor }),
    }, principal);
    // an anchor outside the closed set is a user input error (400), not the
    // authority being down (502)
    if (out.ok !== true) {
      const detail = String(out.error ?? "");
      return send(res, detail.includes("anchor") ? 400 : 502, {
        error: detail.includes("anchor") ? "invalid_anchor" : "session_store_unavailable",
        detail,
      });
    }
    return send(res, 201, { session: out.session });
  }

  const sessionDetail = /^\/api\/sessions\/([A-Za-z0-9-]{1,80})$/.exec(path);
  if (sessionDetail && req.method === "GET") {
    const out = await sessionTool("session_get", {
      session_id: sessionDetail[1],
    }, principal);
    // non-existent and not-yours collapse to the same not_found on the private
    // side, passed through unchanged
    return out.ok === true ? send(res, 200, { session: out.session }) : send(res, 404, { error: "not_found" });
  }

  if (sessionDetail && req.method === "DELETE") {
    const out = await sessionTool("session_delete", {
      session_id: sessionDetail[1],
    }, principal);
    return out.ok === true ? send(res, 200, { ok: true }) : send(res, 404, { error: "not_found" });
  }

  const sessionTurns = /^\/api\/sessions\/([A-Za-z0-9-]{1,80})\/turns$/.exec(path);
  if (sessionTurns && req.method === "POST") {
    const body = await readBody(req);
    const source = body != null && typeof body === "object" && !Array.isArray(body)
      ? (body as Record<string, unknown>)
      : {};
    const out = await sessionTool("session_append_turn", {
      session_id: sessionTurns[1],
      question: typeof source.question === "string" ? source.question : "",
      run_id: typeof source.run_id === "string" ? source.run_id : "",
      ...(typeof source.flow_id === "string" ? { flow_id: source.flow_id } : {}),
    }, principal);
    if (out.ok === true) return send(res, 200, { session: out.session });
    const detail = String(out.error ?? "");
    return detail === "not_found"
      ? send(res, 404, { error: "not_found" })
      : send(res, 400, { error: "invalid_turn", detail });
  }

  // Capturing a thought or surfacing a conclusion is placed before the read-only
  // gate deliberately: open write, scoped read is asymmetric on purpose — a
  // collaborator dropping a thought is high value and low risk, isolated by
  // directory, forced attribution, and write-only.
  if (req.method === "POST" && path === "/api/notebook/capture") {
    const checked = acceptCapture(await readBody(req), principal);
    if (!checked.ok) return send(res, 400, { error: "invalid_capture", detail: checked.reason });
    try {
      const call = captureToolCall(checked.value);
      const raw = await postCockpitBackend("/v1/notebook/captures", call.args, tunnelAs(principal));
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (result?.ok !== true || typeof result.relpath !== "string") {
        return send(res, 422, { error: "rejected_by_brain", detail: "笔记权威拒绝了这次写入" });
      }
      const ref = notebookRef(result.relpath);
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
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_brain",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  /*
   * The general partner write gate is removed.
   *
   * Authentication is the only authorization boundary: passing it means full
   * capability, and authenticated users no longer differ in capability from
   * each other. Isolation between users is carried by data instead — the
   * private side scopes snapshots and filters rows by ownership rather than
   * this layer rejecting a whole class of method by kind.
   *
   * This gate only ever blocked POST, so it never blocked GET either; two
   * routes had their own separate founder-only gates for that reason, removed
   * in the same change for the same reason.
   */

  // ── Notebook bodies, read on demand ────────────────────────────────────
  //
  // The index is already in the snapshot; bodies never enter it, so this route
  // is hit only when a person explicitly opens one entry.
  //
  // founder-only, with a partner denied even GET. The write side stays open,
  // scoped read stays closed — deliberately asymmetric: capture sits before the
  // gate (isolated directory, forced attribution, write-only), reading must sit
  // after it. Notes are the founder's private asset, not a collaboration
  // surface, and this is rejected server-side rather than by hiding the entry
  // point in the UI, since a hidden UI element is not a boundary.
  if (path === "/api/notebook/read") {
    // founder-only is removed here: notes are a shared knowledge base and are
    // not partitioned by user, now that there is no restricted identity
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const rel = (url.searchParams.get("path") ?? "").trim();
    // a second layer of defence: notebook_tools.read() validates on its own
    // side too, and this route does not depend on it
    if (!rel || rel.startsWith("/") || rel.includes("..") || rel.includes("\0")) {
      return send(res, 400, { error: "invalid_path", detail: "path 必须是 notebook 内的相对路径" });
    }
    try {
      const raw = await notebookRead(rel, NOTEBOOK_API);
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (!result || typeof result.error === "string") {
        return send(res, 404, { error: "not_found", detail: String(result?.error ?? "读不到这一篇") });
      }
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof NotebookApiUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  // ── Memory body, read on demand through the owner Resource ─────────────
  if (path === "/api/memory/read") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const checked = memoryReadRequest(url, principal);
    if ("error" in checked) {
      return send(res, checked.error === "not_found" ? 404 : 400, { error: checked.error });
    }
    try {
      const text = await readResource(checked.ref, tunnelAs(principal));
      return send(res, 200, { ref: checked.ref, ...boundedText(text, checked.byteBudget) });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 404, { error: "not_found" });
    }
  }

  // ── Project Intent node bodies, one at a time ──────────────────────────
  //
  // The snapshot carries only the graph index; prose lives here, fetched when
  // a person actually opens a node. Structurally identical to memory reads,
  // including the "not_found" answer for an unauthorized project.
  if (path === "/api/project-intent/read") {
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const checked = projectIntentReadRequest(url, principal);
    if ("error" in checked) {
      return send(res, checked.error === "not_found" ? 404 : 400, { error: checked.error });
    }
    try {
      const node = await projectIntentRead(checked.ref, PROJECT_INTENT_API, principal.id);
      // a node with no body is a legitimate state (title-only), so an empty
      // string is a real answer here, not a failure
      return send(res, 200, { ref: checked.ref, ...boundedText(String(node?.body ?? ""), checked.byteBudget) });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 404, { error: "not_found" });
    }
  }

  // ── Principal-scoped Central Desk ──────────────────────────────────────
  const deskRoute = /^\/api\/desk\/(list|stat|read|write|mkdir|move|trash|restore)$/.exec(path);
  if (deskRoute) {
    const operation = deskRoute[1] as "list" | "stat" | "read" | "write" | "mkdir" | "move" | "trash" | "restore";
    const reads = new Set(["list", "stat", "read"]);
    if (reads.has(operation)) {
      if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
      const checked = deskReadRequest(url, operation as "list" | "stat" | "read");
      if ("error" in checked) return send(res, 400, { error: checked.error });
      try {
        const raw = await deskTool(operation, checked, principal);
        return send(res, 200, raw);
      } catch (error) {
        if (error instanceof TunnelUnreachable) {
          return send(res, 503, { error: "brain_unreachable", detail: error.detail });
        }
        return send(res, 502, { error: "desk_unavailable" });
      }
    }
    if (req.method !== "POST") return send(res, 405, { error: "method_not_allowed" });
    let body: unknown;
    try {
      body = await readBody(req, MAX_DESK_WRITE_BYTES + 4096);
    } catch (error) {
      return send(res, 413, { error: "body_too_large" });
    }
    const checked = deskMutationRequest(operation, body);
    if ("error" in checked) return send(res, checked.error === "body_too_large" ? 413 : 400,
      { error: checked.error });
    try {
      const raw = await deskTool(operation, checked.args, principal);
      invalidateSnapshot(principal.id);
      return send(res, 200, raw);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 502, { error: "desk_unavailable" });
    }
  }

  // ── The agent relay ────────────────────────────────────────────────────
  //
  // The cockpit only navigates and explains; everything else routes to
  // background Hermes. Chain: browser ←SSE← here ←HTTP← Runner relay ←HTTP←
  // the Gateway. Runner, rather than a business gateway, owns the one-consumer
  // provider stream and its replay journal.
  //
  // founder-only is removed here too: it once guarded that this surface could
  // start a run with shell access, but authentication now means full
  // capability, and starting a background run is part of that capability. The
  // real boundary is back at the authentication gate and the data-side
  // ownership filter.

  if (req.method === "POST" && path === "/api/agent/runs") {
    const checked = acceptAgentStart(await readBody(req), config.input.maxInputChars);
    if (!checked.ok) return send(res, 400, { error: "invalid_agent_start", detail: checked.reason });
    try {
      const raw = await startAgentRun({ ...checked.value }, relayAs(principal));
      const run = buildAgentRun({ ok: true, run: raw });
      if (!run?.run_id) return send(res, 502, { error: "gateway-error", detail: "后台没有返回 run_id" });
      return send(res, 201, run);
    } catch (error) {
      if (error instanceof RunnerRelayUnreachable) {
        return send(res, 503, { error: "runner_relay_unreachable", detail: error.detail });
      }
      return send(res, 502, {
        error: "agent_start_failed",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const agentPath = /^\/api\/agent\/runs\/([A-Za-z0-9_][A-Za-z0-9_.:-]{0,127})(?:\/(events|cancel|approval|clarify|message))?$/.exec(path);
  if (agentPath) {
    const [, runId, operation] = agentPath;
    if (!isAgentId(runId)) return send(res, 400, { error: "invalid_run_id" });

    // ── Event stream: poll the Runner relay by cursor, re-emit as SSE ─────────
    //
    // The gateway side itself is JSON polling by cursor, not SSE — polling
    // happens only between the panel and the Runner relay, on the same tailnet and at
    // millisecond latency; the browser hop is push.
    if (req.method === "GET" && operation === "events") {
      res.writeHead(200, {
        "content-type": "text/event-stream; charset=utf-8",
        "cache-control": "no-store",
        connection: "keep-alive",
        "x-content-type-options": "nosniff",
      });
      const frame = (value: unknown): void => { res.write(`data: ${JSON.stringify(value)}

`); };
      // resuming a dropped connection: the frontend carries back its last cursor rather than replaying from the start
      let cursor: string | null = url.searchParams.get("cursor") || null;
      let closed = false;
      req.on("close", () => { closed = true; });
      try {
        while (!closed) {
          const raw = await observeAgentRun(runId, cursor, relayAs(principal));
          const observed = buildAgentObservation(raw != null && typeof raw === "object" && !Array.isArray(raw)
            ? { ok: true, ...(raw as Record<string, unknown>) }
            : { ok: false });
          if (!observed) {
            frame({ kind: "relay-error", code: "gateway-error", message: "后台返回了无法解析的事件批次" });
            break;
          }
          if (observed.cursor) cursor = observed.cursor;
          if (observed.events.length || observed.status) {
            frame({ kind: "events", events: observed.events, cursor, status: observed.status });
          }
          const done = observed.events.some((e) => e.terminal)
            || (observed.status != null && isTerminalStatus(observed.status));
          if (done) break;
          // 250ms feels close to streaming and stays well under the gateway's own token rate
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
      } catch (error) {
        frame({
          kind: "relay-error",
          code: error instanceof RunnerRelayUnreachable ? "runner-relay-unreachable" : "gateway-error",
          message: error instanceof Error ? error.message : String(error),
        });
      }
      if (!closed) res.end();
      return;
    }

    if (req.method === "GET" && !operation) {
      try {
        const raw = await getAgentRun(runId, relayAs(principal));
        const run = buildAgentRun({ ok: true, run: raw });
        return run ? send(res, 200, run) : send(res, 404, { error: "not_found" });
      } catch (error) {
        return send(res, 503, { error: "runner_relay_unreachable", detail: String(error) });
      }
    }

    if (req.method === "POST") {
      const body = operation === "cancel" ? {} : await readBody(req);
      let control: "cancel" | "approval" | "clarify" | "message";
      let args: Record<string, unknown> = { run_id: runId };
      if (operation === "cancel") {
        control = "cancel";
      } else if (operation === "approval") {
        const checked = acceptApproval(body);
        if (!checked.ok) return send(res, 400, { error: "invalid_approval", detail: checked.reason });
        control = "approval";
        args = { ...checked.value };
      } else if (operation === "clarify") {
        const checked = acceptClarify(body);
        if (!checked.ok) return send(res, 400, { error: "invalid_clarify", detail: checked.reason });
        control = "clarify";
        args = { ...checked.value };
      } else if (operation === "message") {
        const checked = acceptMessage(body, config.input.maxInputChars);
        if (!checked.ok) return send(res, 400, { error: "invalid_message", detail: checked.reason });
        control = "message";
        args = { ...checked.value };
      } else {
        return send(res, 404, { error: "not_found" });
      }
      try {
        await controlAgentRun(runId, control, args, relayAs(principal));
        return send(res, 200, { ok: true });
      } catch (error) {
        if (error instanceof RunnerRelayUnreachable) {
          return send(res, 503, { error: "runner_relay_unreachable", detail: error.detail });
        }
        return send(res, 502, {
          error: "agent_control_failed",
          detail: error instanceof Error ? error.message : String(error),
        });
      }
    }
  }

  if (req.method === "POST" && path === "/api/cron/action") {
    const checked = acceptCronAction(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_cron_action", detail: checked.reason });
    try {
      // Schedule is founder-only and Schedule itself checks job ownership.
      if (principal.kind !== "founder") return send(res, 404, { error: "not_found" });
      const call = cronActionToolCall(checked.value);
      const actionToSchedule: Record<string, string> = { cron_create: "create", cron_update: "update", cron_delete: "delete", cron_pause: "pause", cron_resume: "resume", cron_run_now: "run" };
      const raw = await scheduleTool(actionToSchedule[call.tool], call.args, principal);
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      // the cache must be cleared: without it, a paused job's old value keeps
      // posing as current for up to a minute, exactly the silent-stale-data
      // failure this repo guards against
      invalidateSnapshot(principal.id);
      if (response?.ok !== true) {
        const detail = (response?.error as Record<string, unknown> | undefined)?.message;
        return send(res, 422, {
          error: "rejected_by_brain",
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
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_brain",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/board/action") {
    const checked = acceptBoardAction(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_board_action", detail: checked.reason });
    try {
      const scoped = scopeCockpit(await loadCockpit(principal), principal);
      if (!boardCardVisible(scoped, checked.value.board, checked.value.task_id)) {
        return send(res, 404, { error: "not_found" });
      }
      const nativeActions = new Set(["board.cancel", "board.unblock", "board.reassign", "board.respond"]);
      const call = boardActionToolCall(checked.value, principal.id);
      // Completion/blocking require the Runner's lease holder.  The remaining
      // controls are native Cockpit Backend calls and preserve Board scope.
      const raw = nativeActions.has(checked.value.action)
        ? await postCockpitBackend("/v1/board/action", checked.value as unknown as Record<string, unknown>, tunnelAs(principal))
        : await callTool(call.tool, call.args, tunnelAs(principal));
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      invalidateSnapshot(principal.id);
      if (response?.stale === true) {
        return send(res, 200, { ok: false, stale: true, note: "这张卡已被推进，请刷新后重新决定。" });
      }
      if (response?.ok !== true) {
        return send(res, 422, { error: "rejected_by_brain", detail: "看板权威拒绝了这次动作" });
      }
      const ref = `kanban://${checked.value.board}/${checked.value.task_id}`;
      const audit = await appendAudit({
        receipt_id: `board:${checked.value.action}:${checked.value.board}:${checked.value.task_id}:${Date.now()}`,
        type: "change",
        timestamp: new Date().toISOString(),
        actor: "cockpit",
        target_refs: [ref],
        outcome: "applied",
        evidence_refs: [ref],
      }, principal);
      return send(res, 200, { ok: true, note: null, audit });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_brain",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/work-items") {
    const body = await readBody(req);
    try {
      const snapshot = await loadCockpit(principal);
      const checked = acceptWorkItemCreate(snapshot, body);
      if (!checked.ok) return send(res, 400, { error: "invalid_work_item", detail: checked.reason });
      const out = await postCockpitBackend("/v1/workitems",
        workItemToolCall(checked.value).args, tunnelAs(principal));
      const parsed = workItemResult(out);
      if (!parsed.ok) return send(res, 422, { error: "rejected_by_brain", detail: parsed.reason });
      invalidateSnapshot(principal.id);
      return send(res, 201, parsed.value);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_brain",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

	  if (req.method === "POST" && path === "/api/projects") {
    const checked = acceptProjectCreate(await loadCockpit(principal), await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_project", detail: checked.reason });
    try {
      const result = await postCockpitBackend("/v1/projects", {
        slug: checked.value.slug, title: checked.value.title, description: checked.value.content,
        area: checked.value.area, category: checked.value.category, division: checked.value.division,
        goals: checked.value.goals,
      }, tunnelAs(principal));
      return send(res, 201, {
        id: checked.value.id,
        slug: checked.value.slug,
        state: "applied",
        result,
        audit: null,
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_brain",
        detail: error instanceof Error ? error.message : String(error),
      });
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
      const approval = decision === "approve"
        ? await prepareApproval({
          source: "cockpit:team-draft",
          confirmation_id: draftId,
          target_refs: [`team://draft/${draftId}`],
          evidence_refs: [`brain-mcp://team-draft/${draftId}`],
        }, principal)
        : undefined;
      const result = await callTool("team_draft_decide", {
        draft_id: draftId,
        decision,
        decided_by: principal.id,
        note: body.note == null ? null : String(body.note).slice(0, 1000),
        ...(approval ?? {}),
      }, tunnelAs(principal), decision === "approve" ? 180_000 : undefined);
      invalidateSnapshot();
      return send(res, 200, { draft_id: draftId, decision, result });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_brain", detail: (error as Error).message });
    }
  }

	  if (req.method === "POST" && path === "/api/intent") {
    const body = (await readBody(req)) as Record<string, unknown>;
    const checked = accept(body);
    if (!checked.ok) return send(res, 400, { error: "rejected", detail: checked.reason });
    const source = acceptRecordSource(body.source_ref);
    if (!source.ok) return send(res, 400, { error: "bad_source_ref", detail: source.reason });
    if (source.ref && checked.intent.target !== "memory") {
      return send(res, 400, { error: "bad_source_ref", detail: "source_ref 只用于 project memory 候选" });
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
        return send(res, 503, { error: "brain_unreachable", detail: e.detail });
      }
      return send(res, 422, { error: "rejected_by_brain", detail: (e as Error).message });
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

server.listen(config.port, config.host, () => {
  const guard = isDev()
    ? " · 开发模式(未设准入)"
    : ` · 准入=${[loginEnabled(config.login) ? "登录" : null, config.accessTokens.length ? "token" : null].filter(Boolean).join("+")}`;
  console.log(`oc-cockpit panel ${config.host}:${config.port} · brain=${TUNNEL.brainUrl || "(未配,面板取不到数据)"}${guard}`);

  // A bypass switch left on must look ugly enough to notice — not security
  // theatre. This class of switch is rarely killed by abuse; it is forgotten
  // after testing, and if it is not glaring in the logs nobody remembers it is
  // still on.
  if (config.login.bypass) {
    console.warn(
      "\n!!! OC_LOGIN_BYPASS=1 —— 登录鉴权已关闭(测试环境专用)\n" +
        "!!! 任何能访问到这个端口的人都能看到全部面板内容。公网部署必须把它拿掉。\n",
    );
  }
});
