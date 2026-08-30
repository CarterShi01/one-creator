import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { randomBytes } from "node:crypto";
import { config, envStr } from "./config.js";
import { resolve, tokenFrom } from "../../shared/admission.js";
import {
  SESSION_COOKIE,
  clearedCookie,
  cookieFrom,
  createLoginThrottle,
  sessionCookie,
} from "./session.js";
import {
  principalOf,
  type AccountUser,
  type Principal,
} from "./principal.js";
import { fetchOcApp, postOcApp, tunnelOptions, TunnelRejected, TunnelUnreachable } from "./tunnel.js";
import { assembleAuthorityReadSet, normalizeWorkItem, type ExperienceResource } from "./experience/assemble.js";
import { accountApiOptions, accountRequest, AccountApiError, AccountApiUnreachable } from "./account-api.js";
import { controlAgentRun, getAgentRun, observeAgentRun, agentRunOptions,
  startAgentRun, AgentRunsUnreachable } from "./agent-runs.js";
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
import { accept } from "./intents.js";
import { acceptWorkItemControl, acceptWorkItemCreate, workItemResult, workItemToolCall,
  buildWorkItem, type WorkItemControlOperation } from "./work-items.js";
import { acceptProjectCreate } from "./project-create.js";
import {
  acceptRecordSource,
  intentRecord,
  persistRecord,
  verifyRecordRetry,
} from "./records.js";
import type { AuditStatus, RecordAppendRequest } from "../../contract/receipt.js";
import type { Intent } from "../../contract/intent.js";
import type { AuthorityReadSet } from "../../contract/authority-read.js";
import type { CardGraph } from "../../contract/board.js";
import type { RunPage } from "../../contract/experience.js";
import type { RunProjection } from "../../contract/run.js";
import { loadSemanticCatalog } from "./semantic/catalog.js";
import {
  acceptBoardAction,
  BOARD_KEY,
  buildBoardCardDetail,
} from "./board.js";
import { actionFlowsFor } from "./actions/registry.js";
import { acceptCapture, captureToolCall } from "./actions/capture.js";
import { notebookRef } from "../../contract/notebook.js";
import { NAV_KEYS, type NavKey } from "../../contract/surface.js";
import {
  acceptTaskMutation,
  projectTaskPage,
  taskMutationTarget,
} from "./project-tasks.js";
import { loadRoleMap } from "./role-map.js";
import {
  automationPageOf,
  createOptionsOf,
  deskPageOf,
  knowledgePageOf,
  overviewOf,
  resourcePageOf,
  spacePageOf,
  systemPageOf,
  workPageOf,
} from "./experience.js";

/**
 * The cockpit panel service: one of two services, the other being `gateway/`, the
 * public hand-facing gateway — separate processes, never importing each other.
 * The split is by audience: this one serves the founder's browser, `gateway`
 * serves hands on any machine.
 *
 * API contract:
 *   GET  /api/{overview,work,space,...} → bounded resource projections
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
const AGENT_RUNS = agentRunOptions();
const ACCOUNT_API = accountApiOptions();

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
/** Ask the native Account adapter to verify a password once; unreachable returns null, leaving the
 * env fallback or an honest failure. */
interface AuthenticatedAccount {
  user: AccountUser;
  sessionToken?: string;
}

async function authenticateAgainstAccount(user: string, password: string): Promise<AuthenticatedAccount | null> {
  try {
    const doc = await accountRequest(
      "/v1/account/authenticate", "POST", ACCOUNT_API, { user_id: user, password },
      null,
    );
    if (doc.ok !== true || doc.account == null || typeof doc.account !== "object") return null;
    const u = doc.account as Record<string, unknown>;
    if (typeof u.id !== "string" || (u.role !== "owner" && u.role !== "member")) return null;
    return {
      user: {
        id: u.id,
        role: u.role,
        session_epoch: typeof u.session_epoch === "number" ? u.session_epoch : 1,
      },
      ...(typeof doc.session_token === "string" ? { sessionToken: doc.session_token } : {}),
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
async function accountPrincipal(cookie: string | null): Promise<Principal | null> {
  if (!cookie?.startsWith("oc1.")) return null;
  try {
    const doc = await accountRequest("/v1/account/self", "GET", ACCOUNT_API, undefined, cookie);
    if (doc.ok !== true || doc.account == null || typeof doc.account !== "object") return null;
    const row = doc.account as Record<string, unknown>;
    if (typeof row.id !== "string" || (row.role !== "owner" && row.role !== "member")) return null;
    const user: AccountUser = {
      id: row.id,
      role: row.role,
      session_epoch: typeof row.session_epoch === "number" ? row.session_epoch : 1,
    };
    const projects = Array.isArray(doc.projects)
      ? doc.projects.filter((project): project is string => typeof project === "string")
      : [];
    return principalOf(user, projects, cookie);
  } catch {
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

function agentRunAs(principal: Principal | null) {
  return { ...AGENT_RUNS, bearer: principal?.credential ?? "" };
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
    if (tool === "session_list") {
      const value = await fetchOcApp("/v1/conversations", tunnelAs(principal)) as Record<string, unknown>;
      return { ok: true, ...value };
    }
    if (tool === "session_create") {
      const value = await postOcApp("/v1/conversations", args, tunnelAs(principal)) as Record<string, unknown>;
      return { ok: true, session: value.conversation };
    }
    if (tool === "session_get") {
      const value = await fetchOcApp(`/v1/conversation?conversation_id=${encodeURIComponent(id)}`, tunnelAs(principal)) as Record<string, unknown>;
      return { ok: true, session: value.conversation };
    }
    if (tool === "session_delete") return { ok: true, ...await postOcApp(
      "/v1/conversation/delete", { conversation_id: id }, tunnelAs(principal)) as Record<string, unknown> };
    if (tool === "session_append_turn") {
      const value = await postOcApp("/v1/conversation/turn", {
        ...args, conversation_id: id, session_id: undefined,
      }, tunnelAs(principal)) as Record<string, unknown>;
      return { ok: true, session: value.conversation };
    }
    return { ok: false, error: "unknown_session_operation" };
  } catch (error) {
    if (error instanceof TunnelUnreachable) return { ok: false, error: "session_store_unavailable" };
    const status = (error as Error & { status?: number }).status;
    return { ok: false, error: status === 404 ? "not_found" : String((error as Error).message || "session_store_unavailable") };
  }
}

async function scheduleTool(operation: string, args: Record<string, unknown>, principal: Principal): Promise<Record<string, unknown>> {
  if (principal.kind !== "founder") return { ok: false, error: { code: "not-found", message: "schedule job not found" } };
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
async function deskTool(operation: string, args: Record<string, unknown>, principal: Principal): Promise<Record<string, unknown>> {
  const reads = new Set(["list", "stat", "read"]);
  const query = new URLSearchParams(Object.entries(args).filter(([, value]) => value != null)
    .map(([key, value]): [string, string] => [key, String(value)]));
  const value = (reads.has(operation)
    ? await fetchOcApp(`/v1/desk/${operation}${query.size ? `?${query}` : ""}`, tunnelAs(principal))
    : await postOcApp(`/v1/desk/${operation}`, args, tunnelAs(principal))) as Record<string, unknown>;
  if (operation === "list") return { ok: true, ...value };
  if (operation === "read") return { ok: true, file: value };
  if (["stat", "write", "mkdir", "move"].includes(operation)) return { ok: true, entry: value };
  return { ok: true, ...value };
}

/** Request-time composition for one browser resource. No cross-request data cache. */
async function readAuthorityResources(
  principal: Principal,
  resources: readonly ExperienceResource[],
): Promise<AuthorityReadSet> {
  if (!TUNNEL.appUrl) throw new TunnelUnreachable("OC_APP_BASE_URL 或 Cockpit Backend 未配置");
  return assembleAuthorityReadSet(
    tunnelAs(principal),
    principal.kind === "founder",
    new Set(resources),
  );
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

async function applyIntent(intent: Intent, principal: Principal): Promise<unknown> {
  // A deliberate Panel submission is the human confirmation boundary.  Every
  // Every declaration target below has a native OC App authority; the retired host
  // approval-binding shim is therefore not part of this path.
  if (intent.target === "goal" || intent.target === "area") {
    const args = intent.target === "goal"
      ? { slug: intent.slug, why: intent.content, area: intent.area, title: intent.title, horizon: intent.horizon, success: intent.success }
      : { slug: intent.slug, why: intent.content, title: intent.title, standard: intent.standard, objects: intent.objects };
    return postOcApp(intent.target === "goal" ? "/v1/goals" : "/v1/areas", args, tunnelAs(principal));
  }
  if (intent.target === "project") {
    return postOcApp("/v1/projects", {
      slug: intent.slug, description: intent.content, title: intent.title, category: intent.category,
      division: intent.division, area: intent.area, goals: intent.goals,
    }, tunnelAs(principal));
  }
  if (intent.target === "memory") {
    return postOcApp("/v1/memory/append", {
      uri: `memory://project/${intent.slug}`, body: intent.content, title: intent.title,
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
  if (intent.target === "memory") return [{ label: `${slug} 项目记忆`, href: `memory://project/${slug}` }];
  if (intent.target === "project") return [{ label: `${slug} 项目声明`, href: `repo://one-creator/oc_app/modules/project/adapters/declarations/data/${slug}.yaml` }];
  if (intent.target === "goal") return [{ label: `${slug} 目标声明`, href: "repo://one-creator/oc_app/modules/goal/adapters/declarations/goals.yaml" }];
  if (intent.target === "area") return [{ label: `${slug} 领域声明`, href: "repo://one-creator/oc_app/modules/goal/adapters/declarations/areas.yaml" }];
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

  if (path === "/api/health") {
    return send(res, 200, {
      ok: true,
      facade: config.appBaseUrl,
      semantic: semanticHealth(),
    });
  }

  const wantsLogin = true;
  const cookie = cookieFrom(req.headers.cookie, SESSION_COOKIE);
  let principal = await accountPrincipal(cookie);
  if (principal === null && config.loginBypass && config.bypassCredential) {
    principal = { kind: "founder", id: "local-bypass", credential: config.bypassCredential };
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
    });
  }

  if (req.method === "POST" && path === "/api/login") {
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
    const authenticated = await authenticateAgainstAccount(who_, pass_);
    if (authenticated) {
      loginThrottle.reset(who);
      const accountUser = authenticated.user;
      if (!authenticated.sessionToken) return send(res, 502, { error: "account_session_missing" });
      const principal = principalOf(accountUser, [], authenticated.sessionToken);
      return send(
        res,
        200,
        { ok: true, user: principal.id, principal: publicPrincipal(principal), login_required: true },
        { "set-cookie": sessionCookie(
          authenticated.sessionToken, config.login,
        ) },
      );
    }
    loginThrottle.fail(who);
    return send(res, 401, { error: "bad_credentials", detail: "用户名或密码不对" });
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
      }, null);
      if (doc.ok !== true) {
        loginThrottle.fail(who2);
        // a wrong, expired, or already-used code all collapse to one invalid_invite on the private side, and it is passed through unchanged
        return send(res, 400, { error: String(doc.error ?? "invalid_invite") });
      }
      loginThrottle.reset(who2);
      const user = doc.account as AccountUser;
      if (user == null || typeof user !== "object" || typeof user.id !== "string"
        || (user.role !== "owner" && user.role !== "member")) {
        return send(res, 502, { error: "account_response_invalid" });
      }
      if (typeof doc.session_token !== "string") return send(res, 502, { error: "account_session_missing" });
      const principal = principalOf(user, [], doc.session_token);
      return send(res, 200,
        { ok: true, user: principal.id, principal: publicPrincipal(principal) },
        { "set-cookie": sessionCookie(
          doc.session_token,
          config.login,
        ) });
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError && error.status === 400) {
        loginThrottle.fail(who2);
        return send(res, 400, { error: error.code });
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
        { id: identity.user, role: "member", session_epoch: 1 },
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

  const resourceRead = /^\/api\/space\/(area|goal|project|role|team-resource|infra)\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && resourceRead) {
    try {
      const value = await readAuthorityResources(principal, [
        "projects", "areas", "goals", "workitems", "team", "team_resources",
        "team_drafts", "activity", "infra",
      ]);
      const page = resourcePageOf(value, resourceRead[1], resourceRead[2]);
      if (resourceRead[1] === "project") {
        let graph: unknown = null;
        try {
          graph = await fetchOcApp(
            `/v1/project-intent/graph?project=${encodeURIComponent(resourceRead[2])}`,
            tunnelAs(principal),
          );
        } catch (error) {
          if ((error as Error & { status?: number }).status !== 404) throw error;
        }
        page.projects = page.projects.map((group) => ({
          ...group,
          projects: group.projects.map((project) => project.slug === resourceRead[2]
            ? { ...project, project_intent: graph as typeof project.project_intent }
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

  const projectTasks = /^\/api\/projects\/([A-Za-z0-9._~-]{1,128})\/tasks$/.exec(path);
  if (projectTasks && (req.method === "GET" || req.method === "POST")) {
    const project = projectTasks[1];
    try {
      if (req.method === "GET") {
        const encoded = encodeURIComponent(project);
        const [tasks, graph] = await Promise.all([
          fetchOcApp(`/v1/work/tasks?project=${encoded}&limit=500`, tunnelAs(principal)),
          fetchOcApp(`/v1/work/graph?project=${encoded}&limit=1000`, tunnelAs(principal)),
        ]);
        return send(res, 200, projectTaskPage(project, tasks, graph));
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

  if (req.method === "GET" && path === "/api/system/role-map") {
    try {
      return send(res, 200, loadRoleMap());
    } catch (error) {
      return send(res, 503, {
        error: "role_map_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  const experienceRoute = req.method === "GET" ? {
    "/api/overview": { project: overviewOf, resources: ["focus", "workitems", "pending"] },
    "/api/work": { project: workPageOf, resources: ["projects", "workitems", "records"] },
    "/api/space": { project: spacePageOf, resources: ["projects", "areas", "goals", "team", "team_resources", "team_drafts", "activity", "infra"] },
    "/api/automation": { project: automationPageOf, resources: ["cron"] },
    "/api/knowledge": { project: knowledgePageOf, resources: ["notebook", "memory"] },
    "/api/desk": { project: deskPageOf, resources: ["desk"] },
    "/api/system/status": { project: systemPageOf, resources: ["storage", "infra"] },
    "/api/create/options": { project: createOptionsOf, resources: ["projects", "areas", "goals", "team", "team_resources", "infra"] },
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

  // Personal inbox reading state. This is Account-owned preference data,
  // scoped by the authenticated session token. It never changes the message
  // or WorkItem truth that produced an attention item.
  if (path === "/api/triage" && (req.method === "GET" || req.method === "POST")) {
    const upstream = "/v1/account/preferences/cockpit-triage";
    try {
      if (req.method === "GET") {
        const out = await accountRequest(upstream, "GET", ACCOUNT_API, undefined, principal.credential);
        return send(res, 200, out);
      }
      const body = (await readBody(req)) as Record<string, unknown>;
      const operation = String(body.operation ?? "");
      if (!["mark", "restore", "restore_all", "prune"].includes(operation)) {
        return send(res, 400, { error: "invalid_triage_operation" });
      }
      const messageId = body.message_id == null ? "" : String(body.message_id);
      if ((operation === "mark" || operation === "restore")
        && (!messageId || messageId.length > 200 || messageId.trim() !== messageId)) {
        return send(res, 400, { error: "invalid_triage_message_id" });
      }
      const state = body.state == null ? "" : String(body.state);
      if (operation === "mark" && state !== "done" && state !== "snoozed") {
        return send(res, 400, { error: "invalid_triage_state" });
      }
      const messageIds = body.message_ids;
      if (operation === "prune" && (!Array.isArray(messageIds) || messageIds.length > 500
        || messageIds.some((value) => typeof value !== "string" || !value || value.length > 200))) {
        return send(res, 400, { error: "invalid_triage_message_ids" });
      }
      const out = await accountRequest(upstream, "POST", ACCOUNT_API, {
        operation,
        ...(messageId ? { message_id: messageId } : {}),
        ...(state ? { state } : {}),
        ...(Array.isArray(messageIds) ? { message_ids: messageIds } : {}),
      }, principal.credential);
      return send(res, 200, out);
    } catch (error) {
      if (error instanceof AccountApiUnreachable) {
        return send(res, 503, { error: "account_api_unreachable", detail: error.detail });
      }
      if (error instanceof AccountApiError) {
        return send(res, error.status, { error: error.code });
      }
      return send(res, 502, { error: "triage_unavailable" });
    }
  }

  const workItemRead = /^\/api\/work-items\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && workItemRead) {
    try {
      const raw = await fetchOcApp(
        `/v1/workitem?id=${encodeURIComponent(workItemRead[1])}`,
        tunnelAs(principal),
      );
      const item = buildWorkItem(normalizeWorkItem(
        raw != null && typeof raw === "object" && !Array.isArray(raw)
          ? raw as Record<string, unknown> : {},
      ));
      if (!item.id) return send(res, 404, { error: "not_found" });
      let graph: unknown = null;
      const board = item.board;
      const root = item.root_card?.href.split("/").at(-1) ?? "";
      if (board && root) {
        graph = await fetchOcApp(
          `/v1/work-plan/subgraph?board=${encodeURIComponent(board)}&card_id=${encodeURIComponent(root)}&limit=1000`,
          tunnelAs(principal),
        );
      }
      return send(res, 200, { observed_at: new Date().toISOString(), item, graph });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = (error as Error & { status?: number }).status;
      return send(res, status === 404 ? 404 : 502, {
        error: status === 404 ? "not_found" : "work_item_read_failed",
      });
    }
  }

  if (req.method === "GET" && path === "/api/run") {
    const board = url.searchParams.get("board") ?? "";
    const cardId = url.searchParams.get("card") ?? "";
    if (!BOARD_KEY.test(board) || !/^[A-Za-z0-9._~-]{1,128}$/.test(cardId)) {
      return send(res, 400, { error: "invalid_run_key" });
    }
    try {
      const raw = await fetchOcApp(
        `/v1/work-plan/subgraph?board=${encodeURIComponent(board)}&card_id=${encodeURIComponent(cardId)}&limit=1000`,
        tunnelAs(principal),
      );
      const source = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown> : {};
      const cards = Array.isArray(source.cards) ? source.cards.flatMap((value) => {
        if (value == null || typeof value !== "object" || Array.isArray(value)) return [];
        const row = value as Record<string, unknown>;
        const status = String(row.status ?? "unknown");
        const allowed = ["triage", "todo", "ready", "running", "blocked", "done", "archived", "unknown"];
        return [{
          id: String(row.id ?? ""),
          title: String(row.title ?? ""),
          assignee: typeof row.assignee === "string" ? row.assignee : null,
          status: (allowed.includes(status) ? status : "unknown"),
          run_id: typeof row.run_id === "number" || typeof row.run_id === "string" ? row.run_id : null,
          lease: null,
          depth: typeof row.depth === "number" ? row.depth : 0,
        }];
      }) : [];
      const links = Array.isArray(source.links) ? source.links.flatMap((value) => {
        if (value == null || typeof value !== "object" || Array.isArray(value)) return [];
        const row = value as Record<string, unknown>;
        return [{ parent: String(row.parent ?? ""), child: String(row.child ?? "") }];
      }).filter((link) => link.parent && link.child) : [];
      const graph: CardGraph = {
        board,
        root_id: String(source.root_id ?? cardId),
        cards: cards as CardGraph["cards"],
        links,
        truncated: source.truncated === true,
      };
      const card = graph.cards.find((candidate) => candidate.id === cardId);
      if (!card) return send(res, 404, { error: "not_found" });
      const nativeStatus = card.status === "running" || card.status === "ready" || card.status === "blocked"
        ? card.status : "unknown";
      const state: RunProjection["state"] = card.status === "blocked" ? "needs_human"
        : card.status === "done" ? "completed"
        : card.status === "running" || card.status === "ready" ? "running" : "unknown";
      const href = `kanban://${board}/${cardId}`;
      const run: RunProjection = {
        source: { authority: "backlog", board, card_id: cardId, run_id: card.run_id },
        title: card.title,
        state,
        holder: card.status === "blocked" ? "human" : card.status === "running" ? "system" : "none",
        native_status: nativeStatus,
        ...(card.assignee ? { assignee: card.assignee } : {}),
        depends_on: graph.links.filter((link) => link.child === cardId).map((link) => link.parent),
        unlocks: graph.links.filter((link) => link.parent === cardId).map((link) => link.child),
        last_event: null,
        evidence: [{ label: href, href }],
      };
      const page: RunPage = { observed_at: new Date().toISOString(), run, graph };
      return send(res, 200, page);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = (error as Error & { status?: number }).status;
      return send(res, status === 404 ? 404 : 502, {
        error: status === 404 ? "not_found" : "run_read_failed",
      });
    }
  }

  const boardCardPath = /^\/api\/board\/card\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && boardCardPath) {
    const cardId = boardCardPath[1];
    const board = url.searchParams.get("board") ?? "";
    if (!BOARD_KEY.test(board)) {
      return send(res, 400, { error: "invalid_board" });
    }
    try {
      const raw = await fetchOcApp(`/v1/work-plan/card?card_id=${encodeURIComponent(cardId)}&board=${encodeURIComponent(board)}`,
        tunnelAs(principal));
      const detail = buildBoardCardDetail(raw);
      if (!detail || detail.id !== cardId) return send(res, 404, { error: "not_found" });
      return send(res, 200, detail);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 502, {
        error: "board_read_failed",
        detail: error instanceof Error ? error.message : String(error),
      });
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
      // Schedule is founder-only by domain policy.  The native adapter applies
      // owner matching too, so no Panel-side visibility surrogate is needed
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
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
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
    const out = await postOcApp("/v1/activity/dismiss", {
      machine,
      entries: [{ repo_root: repoRoot, reason: String(body.reason ?? "").slice(0, 400) }],
    }, tunnelAs(principal)) as Record<string, unknown>;
    return out ? send(res, 200, { ok: true }) : send(res, 502, { error: "dismiss_failed" });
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
      const raw = await postOcApp("/v1/notebook/captures", call.args, tunnelAs(principal));
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (result?.ok !== true || typeof result.relpath !== "string") {
        return send(res, 422, { error: "rejected_by_authority", detail: "笔记权威拒绝了这次写入" });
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
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_authority",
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
   * OC App scopes resource queries and filters rows by ownership rather than
   * this layer rejecting a whole class of method by kind.
   *
   * This gate only ever blocked POST, so it never blocked GET either; two
   * routes had their own separate founder-only gates for that reason, removed
   * in the same change for the same reason.
   */

  // ── Notebook bodies, read on demand ────────────────────────────────────
  //
  // The page query already returned the index; bodies never enter it, so this route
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
      const raw = await fetchOcApp(
        `/v1/notebook/read?ref=${encodeURIComponent(rel)}&byte_budget=20000`, tunnelAs(principal));
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (!result || typeof result.error === "string") {
        return send(res, 404, { error: "not_found", detail: String(result?.error ?? "读不到这一篇") });
      }
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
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
      const raw = await fetchOcApp(
        `/v1/memory/read?uri=${encodeURIComponent(checked.ref)}&byte_budget=${checked.byteBudget}`,
        tunnelAs(principal),
      );
      const memory = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      if (!memory || typeof memory.body !== "string") return send(res, 404, { error: "not_found" });
      return send(res, 200, {
        ref: checked.ref,
        ...boundedText(memory.body, checked.byteBudget),
      });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 404, { error: "not_found" });
    }
  }

  // ── Project Intent node bodies, one at a time ──────────────────────────
  //
  // The project page carries only the graph index; prose lives here, fetched when
  // a person actually opens a node. Structurally identical to memory reads,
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
          return send(res, 503, { error: "backend_unreachable", detail: error.detail });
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
      return send(res, 200, raw);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 502, { error: "desk_unavailable" });
    }
  }

  // ── OC App Agent Run domain ────────────────────────────────────────────
  //
  // The cockpit only navigates and explains; everything else routes to
  // background Hermes. Chain: browser ←SSE← Panel ←REST← OC App ←provider← Hermes.
  // OC App owns authorization and the replay journal.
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
      const raw = await startAgentRun({ ...checked.value }, agentRunAs(principal));
      const run = buildAgentRun({ ok: true, run: raw });
      if (!run?.run_id) return send(res, 502, { error: "gateway-error", detail: "后台没有返回 run_id" });
      return send(res, 201, run);
    } catch (error) {
      if (error instanceof AgentRunsUnreachable) {
        return send(res, 503, { error: "agent_runs_unreachable", detail: error.detail });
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

    // ── Event stream: poll OC App by cursor, re-emit as SSE ──────────────────
    //
    // The gateway side itself is JSON polling by cursor, not SSE — polling
    // happens only between Panel and OC App, on the same tailnet and at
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
          const raw = await observeAgentRun(runId, cursor, agentRunAs(principal));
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
          code: error instanceof AgentRunsUnreachable ? "agent-runs-unreachable" : "gateway-error",
          message: error instanceof Error ? error.message : String(error),
        });
      }
      if (!closed) res.end();
      return;
    }

    if (req.method === "GET" && !operation) {
      try {
        const raw = await getAgentRun(runId, agentRunAs(principal));
        const run = buildAgentRun({ ok: true, run: raw });
        return run ? send(res, 200, run) : send(res, 404, { error: "not_found" });
      } catch (error) {
        return send(res, 503, { error: "agent_runs_unreachable", detail: String(error) });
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
        await controlAgentRun(runId, control, args, agentRunAs(principal));
        return send(res, 200, { ok: true });
      } catch (error) {
        if (error instanceof AgentRunsUnreachable) {
          return send(res, 503, { error: "agent_runs_unreachable", detail: error.detail });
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

  if (req.method === "POST" && path === "/api/board/action") {
    const checked = acceptBoardAction(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_board_action", detail: checked.reason });
    try {
      const action = checked.value.action;
      const card_id = checked.value.task_id;
      const route = `/v1/board/${action.slice("board.".length)}`;
      const runId = "expected_run_id" in checked.value
        ? checked.value.expected_run_id
        : undefined;
      const fields = { ...checked.value } as Record<string, unknown>;
      delete fields.action;
      delete fields.task_id;
      delete fields.expected_run_id;
      const raw = await postOcApp(route, {
        ...fields,
        board: checked.value.board,
        card_id,
        ...(action === "board.complete" || action === "board.block"
          ? { run_id: runId }
          : {}),
      }, tunnelAs(principal));
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      if (response?.stale === true) {
        return send(res, 200, { ok: false, stale: true, note: "这张卡已被推进，请刷新后重新决定。" });
      }
      if (response?.ok !== true) {
        return send(res, 422, { error: "rejected_by_authority", detail: "看板权威拒绝了这次动作" });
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
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_authority",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/work-items") {
    const body = await readBody(req);
    try {
      const options = createOptionsOf(await readAuthorityResources(
        principal, ["projects", "goals", "team", "team_resources", "infra"],
      ));
      const checked = acceptWorkItemCreate(options, body);
      if (!checked.ok) return send(res, 400, { error: "invalid_work_item", detail: checked.reason });
      const out = await postOcApp("/v1/workitems",
        workItemToolCall(checked.value).args, tunnelAs(principal));
      const parsed = workItemResult(out);
      if (!parsed.ok) return send(res, 422, { error: "rejected_by_authority", detail: parsed.reason });
      return send(res, 201, parsed.value);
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

  const workItemControl = /^\/api\/work-items\/([A-Za-z0-9._~-]{1,128})\/(update|accept|cancel|request-revision|ledger\/acknowledge)$/.exec(path);
  if (req.method === "POST" && workItemControl) {
    const [, id, rawOperation] = workItemControl;
    const operation = rawOperation as WorkItemControlOperation;
    const scoped = await readAuthorityResources(principal, ["workitems", "goals"]);
    const scopedWork = workPageOf(scoped);
    const scopedOptions = createOptionsOf(scoped);
    const checked = acceptWorkItemControl(
      { workitems: scopedWork.workitems, goals: scopedOptions.goals }, id, operation, await readBody(req),
    );
    if (!checked.ok) return send(res, 400, { error: "invalid_work_item_action", detail: checked.reason });
    try {
      const endpoint = operation === "ledger/acknowledge"
        ? "/v1/workitems/ledger/acknowledge"
        : `/v1/workitems/${operation}`;
      const result = await postOcApp(endpoint,
        checked.value as unknown as Record<string, unknown>, tunnelAs(principal));
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      const status = error instanceof TunnelRejected ? error.status
        : (error as Error & { status?: number }).status;
      const responseStatus = status === 403 ? 403 : status === 409 ? 409 : 422;
      return send(res, responseStatus, {
        error: responseStatus === 403 ? "forbidden"
          : responseStatus === 409 ? "revision_conflict" : "rejected_by_authority",
        detail: error instanceof TunnelRejected ? error.detail
          : error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/projects") {
    const options = createOptionsOf(await readAuthorityResources(
      principal, ["projects", "areas", "goals", "team", "team_resources", "infra"],
    ));
    const checked = acceptProjectCreate(options, await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_project", detail: checked.reason });
    try {
      const result = await postOcApp("/v1/projects", {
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
        return send(res, 503, { error: "backend_unreachable", detail: error.detail });
      }
      return send(res, 422, {
        error: "rejected_by_authority",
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

server.listen(config.port, config.host, () => {
  console.log(`oc-cockpit panel ${config.host}:${config.port} · OC App=${TUNNEL.appUrl || "(未配置)"} · Account 准入`);
});
