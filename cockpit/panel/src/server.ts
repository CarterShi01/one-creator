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
import { callTool, fetchSnapshot, tunnelEnabled, tunnelOptions, TunnelUnreachable } from "./tunnel.js";
import {
  acceptAgentStart,
  acceptApproval,
  acceptClarify,
  acceptMessage,
  buildAgentObservation,
  buildAgentRun,
  isAgentId,
  isTerminalStatus,
  relayError,
} from "./agent.js";
import {
  acceptCronAction,
  buildCronJobDetail,
  buildCronRunDetail,
  buildCronRuns,
  cronActionRef,
  cronActionToolCall,
  cronJobVisible,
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
import type { AuditStatus, RecordAppendRequest } from "../../contract/receipt.js";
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
 * Cockpit 面板服务(ADR 0064 的两个服务之一;另一个是 `gateway/` 公网手面网关,**独立进程、不互相 import**)。
 * 分法是受众:本服务服务创始人的浏览器,`gateway` 服务任意机器上的手。
 *
 * API 契约见 brief §8:
 *   GET  /api/cockpit  → CockpitSnapshot(前端只读)
 *   POST /api/agent/*  → Agent 中继(**唯一**的问答/执行入口,经 brain-mcp 到后台 Hermes)
 *   POST /api/intent   → { id, state:"applied", result }(area/goal/project/team/memory)
 *                        经隧道即时生效;失败就如实失败,没有 bus 等待队列(ADR-0072)
 *   POST /api/records/retry → 只重试本进程 HMAC 绑定的 metadata-only 回执
 * 成功回答/变更/落卡均附 audit:recorded|pending;审计失败不改写已发生的业务结果。
 * 准入面(`session.ts`):
 *   GET  /api/me · POST /api/login · POST /api/logout
 *
 * 零依赖(只用 node: 内置):这台是公网机,少一个包就少一片供应链攻击面。
 */

/**
 * 快照缓存 —— **按 principal 分键**(实施计划 W1)。
 *
 * 🔴 原先是一个裸的 `let cached`,不带任何键。单用户时那是对的;多用户下它是一条
 * 静默的串台路径:A 先请求把快照灌进缓存,B 在 60s TTL 内再请求,拿到的是 **A 的快照** ——
 * 不报错,只是把别人的东西给了他。
 *
 * 私域侧有一处**完全同构**的 bug(`brain-mcp/serve/cockpit_routes.py` 的 `_CACHE["key"] == board`),
 * 在 W5 一并修。两处都必须修:任何一处没修,整条链就还是串的。
 */
const snapshotCache = new Map<string, { snap: CockpitSnapshot; at: number }>();
const SNAPSHOT_TTL_MS = 60_000;
/** 缓存条目上限 —— 分桶维度本身不能变成内存放大器(同 `session.ts` 的 MAX_SOURCES)。 */
const MAX_CACHED_PRINCIPALS = 64;

function invalidateSnapshot(principalId?: string): void {
  if (principalId === undefined) snapshotCache.clear();
  else snapshotCache.delete(principalId);
}

/** 草案确认的进程级签名。重启后旧草案失效,但不引入数据库或第二真相源。 */
const interactionSecret = randomBytes(32);

/** 登录失败节流(`session.ts`)。密码可爆破,这是 token 没有的弱点,所以它必须自带一把闸。 */
const loginThrottle = createLoginThrottle();

// 注:此处原有 `identityOf()`(LLM 配额的分桶身份)随 `quota.ts` 一并退役 ——
// 座舱侧不再有模型调用,也就不再需要模型配额。中继那条路的限流在后台 Hermes 侧。

const TUNNEL = tunnelOptions();
const RECORD_TIMEOUT_MS = 3_000;

function publicPrincipal(principal: Principal): { kind: Principal["kind"]; id: string } {
  return { kind: principal.kind, id: principal.id };
}

/**
 * 私域用户表背书的会话 → Principal(实施计划 W0/W1)。
 *
 * 两步:① 验签取断言(纯函数,`brainPrincipalFromSession`);
 *       ② 校验 epoch 还是最新的 —— 这是**踢人**的落点。
 *
 * epoch 查询带 60s 缓存,与 admission 撤销同一个 SLA(`shared/admission.ts` 的 CACHE_MS)。
 * 不缓存的话每个请求都要穿一次隧道;不校验的话踢人要等到会话 TTL 到期(默认 7 天)。
 */
const epochCache = new Map<string, { epoch: number; at: number }>();
const EPOCH_CACHE_MS = 60_000;

async function currentEpoch(userId: string): Promise<number | null> {
  const hit = epochCache.get(userId);
  if (hit && Date.now() - hit.at < EPOCH_CACHE_MS) return hit.epoch;
  try {
    const raw = await callTool("user_session_check", { user_id: userId }, TUNNEL, 5_000);
    const doc = raw as { ok?: unknown; epoch?: unknown } | null;
    if (doc?.ok !== true || typeof doc.epoch !== "number") return null;
    if (epochCache.size >= 256) epochCache.clear();
    epochCache.set(userId, { epoch: doc.epoch, at: Date.now() });
    return doc.epoch;
  } catch {
    // 取不到 ≠ 会话失效。隧道断了就该由下游如实报 503,而不是把所有人踢下线
    // (同 `shared/admission.ts` 取不到清单时沿用上一份的立场)。
    return hit ? hit.epoch : null;
  }
}

/** 问大脑验一次口令。大脑够不到 → null(交给 env 那条腿兜,或如实失败)。 */
async function authenticateAgainstBrain(user: string, password: string): Promise<BrainUser | null> {
  if (!tunnelEnabled(TUNNEL)) return null;
  try {
    const raw = await callTool("user_authenticate", { user_id: user, password }, TUNNEL, 10_000);
    const doc = raw as { ok?: unknown; user?: unknown } | null;
    if (doc?.ok !== true || doc.user == null || typeof doc.user !== "object") return null;
    const u = doc.user as Record<string, unknown>;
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
 * 这个用户能看见哪些项目(实施计划 W5)。
 *
 * 真相源是**项目声明层的 `members`**(`project/core/<slug>.yaml`),读时反向索引出来。
 * 这替掉了 env `OC_PARTNER_USERS[].projects` —— 那份既要重启才能改,又与声明层各採一份。
 *
 * 缓存 60s,与 epoch/admission 同一个 SLA。取不到 → 空(**不猜**:猜多了就是越权,
 * 而猜少了只是"页面暂时空着 + 下游 503",后者可恢复)。
 */
const projectsCache = new Map<string, { projects: string[]; at: number }>();

async function authorizedProjects(userId: string): Promise<string[]> {
  const hit = projectsCache.get(userId);
  if (hit && Date.now() - hit.at < EPOCH_CACHE_MS) return hit.projects;
  try {
    const raw = await callTool("user_projects", {},
      { ...TUNNEL, principal: userId }, 5_000);
    const doc = raw as { ok?: unknown; projects?: unknown } | null;
    if (doc?.ok !== true || !Array.isArray(doc.projects)) return hit?.projects ?? [];
    const projects = doc.projects.filter((p): p is string => typeof p === "string");
    if (projectsCache.size >= 256) projectsCache.clear();
    projectsCache.set(userId, { projects, at: Date.now() });
    return projects;
  } catch {
    return hit?.projects ?? [];
  }
}

async function brainPrincipal(cookie: string | null): Promise<Principal | null> {
  // 先只验签取身份(纯函数),再用那个身份去查授权项目 —— 顺序不能反:
  // 查询本身要带 principal,而 principal 只能从已验签的会话里来。
  const shell = brainPrincipalFromSession(cookie, config.login, () => []);
  if (!shell) return null;
  const live = await currentEpoch(shell.principal.id);
  // live === null:大脑够不到 —— 放行(下游报 503),不误判成"被踢了"。
  if (live !== null && live !== shell.epoch) return null;
  if (shell.principal.kind === "founder") return shell.principal;
  // member:授权项目来自声明层的 members,不来自会话(会话里带项目 = 改 members 要重登)。
  return { ...shell.principal, projects: await authorizedProjects(shell.principal.id) };
}

/**
 * 这次请求该用哪条隧道 —— **带上调用者身份**(实施计划 W1)。
 *
 * ★ 刻意做成"每次调用显式传",而不是把 principal 塞进模块级的 `TUNNEL` 常量:
 *   panel 是并发服务器,模块级可变状态就是串号。这与私域侧坚持 contextvar
 *   而不是改 `os.environ` 是同一条纪律,只是 JS 这边靠**显式传参**做到。
 */
function tunnelAs(principal: Principal | null) {
  return principal ? { ...TUNNEL, principal: principal.id } : TUNNEL;
}

async function appendAudit(record: RecordAppendRequest, principal: Principal): Promise<AuditStatus> {
  const audit = await persistRecord(
    record,
    interactionSecret,
    (payload) => callTool("record_append", payload as unknown as Record<string, unknown>,
      tunnelAs(principal), RECORD_TIMEOUT_MS),
  );
  if (audit.state === "recorded") invalidateSnapshot(principal.id);
  return audit;
}

interface ApprovalPrepareRequest {
  source: string;
  confirmation_id?: string;
  confirmation_prefix?: string;
  draft_payload?: Record<string, unknown>;
  target_refs?: string[];
  evidence_refs?: string[];
}

function preparedApproval(raw: unknown, expectedSource: string): ApprovalArgs {
  const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? raw as Record<string, unknown>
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

async function prepareApproval(args: ApprovalPrepareRequest, principal: Principal): Promise<ApprovalArgs> {
  const raw = await callTool("approval_prepare", args as unknown as Record<string, unknown>,
    tunnelAs(principal), RECORD_TIMEOUT_MS);
  return preparedApproval(raw, args.source);
}

/**
 * L2 会话 —— **panel 只是代理,存储在私域**(brain-mcp `session_*` 工具)。
 *
 * 为什么不落 panel:panel 跑在公网暴露机上、设计上无持久状态;而
 * `action-plane.md` §5.1 的切分判据是「凡是需要**记住**的交给私域」。
 * 落 panel 等于给公网面加第一个落盘文件,且换机器即丢、被攻陷即泄。
 *
 * 私域侧只存索引与每轮**问题原文**,不存答案正文 —— 答案在后台 Hermes 的 run 里
 * (ADR 0088 之后座舱不再自持任何答案状态)。
 */
/**
 * L2 会话工具的转发。
 *
 * ★ 实施计划 W2 起**不再传 `owner` 参数** —— 私域从请求身份取。
 *   原先 `owner` 是调用方传参且私域不校验,任何能走到这套工具的人传一个别人的
 *   owner 字符串就能读/删他的会话。参数留着就是留着后门,所以是删掉而不是加校验。
 */
async function sessionTool(
  tool: string,
  args: Record<string, unknown>,
  principal: Principal,
): Promise<Record<string, unknown>> {
  const raw = await callTool(tool, args, tunnelAs(principal));
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? (raw as Record<string, unknown>)
    : { ok: false, error: "会话权威返回了非对象" };
}

async function loadCockpit(principal: Principal, force = false): Promise<CockpitSnapshot> {
  const key = principal.id;
  const hit = snapshotCache.get(key);
  if (!force && hit && Date.now() - hit.at < SNAPSHOT_TTL_MS) return hit.snap;

  // ADR 0072 终态:隧道是**唯一**路径,公网不持私域数据副本。
  // 不再有 bus 兜底 —— 兜底看上去是善意,实际上会让面板在隐蔽故障下默默展示陈数据:
  // 你看到一个看上去正常的面板,却不知道它已经不是现实。宁可报错。
  if (!tunnelEnabled(TUNNEL)) {
    throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  }
  const raw = await fetchSnapshot(tunnelAs(principal));
  const snap = project(raw, []);   // 隧道路径下没有"待回放意图队列"这回事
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
    // 面板与本服务同源部署(同机 nginx),不开放跨源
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
  return `${intent.target}://${slug}`;
}

async function intentApproval(
  intent: Intent,
  draftPayload: Record<string, unknown>,
  principal: Principal,
): Promise<ApprovalArgs | undefined> {
  if (intent.target === "memory" || intent.target === "team") return undefined;
  return prepareApproval({
    source: "cockpit:intent",
    confirmation_prefix: `intent-${intent.target}-${intent.slug ?? "unknown"}`,
    draft_payload: draftPayload,
    target_refs: [intentTargetRef(intent)],
    evidence_refs: [`intent://${intent.id}`],
  }, principal);
}

async function applyIntent(intent: Intent, principal: Principal): Promise<unknown> {
  if (intent.target === "team") {
    return callTool("team_draft_create", {
      kind: intent.scope === "role" ? "role_candidate" : "scope_change",
      title: intent.title ?? `${intent.scope}:${intent.slug}`,
      reason: "cockpit 提交的 team 声明变更;按新架构先进入候选审批队列。",
      effect: "批准后经 team_upsert 写入 team/core 真相源并运行 validate_roster。",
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
  if (intent.target === "project") return [{ label: `${slug} 项目声明`, href: `repo://one-creator/project/core/${slug}.yaml` }];
  if (intent.target === "goal") return [{ label: `${slug} 目标声明`, href: "repo://one-creator/goal/core/goals.yaml" }];
  if (intent.target === "area") return [{ label: `${slug} 领域声明`, href: "repo://one-creator/goal/core/areas.yaml" }];
  const file = intent.scope === "role" ? "roster.yaml" : "resources.yaml";
  return [{ label: `${slug} 团队声明`, href: `repo://one-creator/team/core/${file}` }];
}

async function applyCheckedIntent(intent: Intent, principal: Principal): Promise<unknown> {
  if (!tunnelEnabled(TUNNEL)) throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  const result = await applyIntent(intent, principal);
  // 声明层是**共享**的(project/goal/area/team 都在 repo 里),一个人改了所有人都该看到新的
  // → 整表失效,不只失效自己那格。这与业务资源(按 owner)刻意不同。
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
  // 两条会话腿并列(实施计划 W1):
  //  ① 私域用户表背书的会话(带 role + epoch 断言)—— 新的主路;
  //  ② env 背书的会话(founder / OC_PARTNER_USERS)—— bootstrap 与回滚路径,一个版本周期后退役。
  // 先试 ①:它是权威。②只在①认不出时兜。
  let principal = await brainPrincipal(cookie);
  if (principal === null && wantsLogin) {
    principal = principalFromSession(cookie, config.login, config.partners);
  }

  // 前端启动时问一句"要不要登录、我登了没"。本身不设防(否则无法引出登录页),
  // 也不泄露任何凭据 —— 只回几个布尔和已登录者自己的名字。
  // `bypass` 也在这里告诉前端:免登录这件事必须在屏幕上看得见,否则它会被忘掉。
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

    // ── 腿 ①:私域用户表(权威)────────────────────────────────────────────
    // 用户表在私域,公网机读不到 —— 登录只能问大脑。这是 W0 之后的主路。
    const brainUser = await authenticateAgainstBrain(who_, pass_);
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

    // ── 腿 ②:env(bootstrap / 回滚路径,一个版本周期后退役)──────────────
    const matched = authenticatePrincipal(who_, pass_, config.login, config.partners);
    if (!matched) {
      loginThrottle.fail(who);
      // 不区分"用户名不对"和"密码不对":区分了等于白送一个可枚举用户名的 oracle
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

  // 拿邀请码来设密码 —— **刻意不要求身份**:持有有效邀请码的人按定义还没有身份。
  // 防线是邀请码本身(一次性 + 有期限 + 私域只存 hash)。
  // 放在准入闸**之前**,否则新人永远进不来。
  if (req.method === "POST" && path === "/api/activate") {
    const who2 = req.socket.remoteAddress ?? "unknown";
    const wait2 = loginThrottle.blockedFor(who2);
    if (wait2 > 0) {
      return send(res, 429, { error: "too_many_attempts", retry_after_sec: wait2 },
        { "retry-after": String(wait2) });
    }
    const body = (await readBody(req)) as { code?: unknown; password?: unknown };
    try {
      const raw = await callTool("user_activate", {
        code: String(body.code ?? ""),
        password: String(body.password ?? ""),
      }, TUNNEL);
      const doc = raw as { ok?: unknown; user?: unknown; error?: unknown } | null;
      if (doc?.ok !== true) {
        loginThrottle.fail(who2);
        // 错码 / 过期 / 已用过 在私域已经收敛成同一个 invalid_invite,这里原样透传。
        return send(res, 400, { error: String(doc?.error ?? "invalid_invite") });
      }
      loginThrottle.reset(who2);
      const user = doc.user as BrainUser;
      const principal = principalOf(user, []);
      return send(res, 200,
        { ok: true, user: principal.id, principal: publicPrincipal(principal) },
        { "set-cookie": sessionCookie(issueBrainSession(user, config.login), config.login) });
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 502, { error: "activate_failed" });
    }
  }

  if (req.method === "POST" && path === "/api/logout") {
    return send(res, 200, { ok: true }, { "set-cookie": clearedCookie(config.login) });
  }

  // 应用层准入(ADR 0064/0066):替代 tailnet 的网络层准入。
  // 两条腿并列 —— **人走登录会话,机器走准入 token**,谁通过都放行。
  // 两把锁都没配才是开发模式,那一档由 `verify` 内部的 `isDev` 处理(见 config.guardedElsewhere)。
  const token = tokenFrom(req.headers);
  if (principal === null) {
    // 机器面:准入 token → 身份。`resolve` 而不是 `verify` —— 通过之后还要知道**是谁**。
    const identity = await resolve(token, { ...config, brainUrl: TUNNEL.brainUrl });
    if (identity === null) {
      // 因由要按**来者是谁**说:机器带了 token 却被拒,告诉它"token 无效"才有用;
      // 回一句"请登录"会让运维顺着完全错误的方向排查。
      return send(res, 401, {
        error: "unauthorized",
        detail: token ? "无效的准入 token" : wantsLogin ? "未登录或会话已过期" : "缺少准入 token",
        login_required: wantsLogin,
      });
    }
    if (identity.user) {
      // 这把 token 归属某个用户 → 以那个用户的身份继续。
      principal = principalOf({ id: identity.user, role: "member", session_epoch: 1 }, []);
    } else if (isDev()) {
      // 一把锁都没配 = 本机开发。给一个**显式命名**的开发身份,而不是冒充创始人 ——
      // 名字会出现在审计行与 owner 字段里,`dev` 一眼看得出这是没设防的环境。
      principal = { kind: "founder", id: "dev" };
    } else {
      // 🔴 **删掉了原先的 `principal = { kind: "founder", ... }` 兜底。**
      //
      // 那一行的意思是「认不出你是谁就当创始人」。单用户时它只是省事;
      // 多用户下它是灾难 —— 一把未归属的 legacy token(或任何 `accessTokens` 里的
      // 部署级明文 token)会**直接拿到创始人身份**,读写别人的一切。
      //
      // 现在:准入过了但带不出身份 = 拒绝,并明说该怎么修。fail-closed。
      return send(res, 403, {
        error: "unattributed_token",
        detail: "这把准入 token 没有归属用户。请用 `admission.py generate <label> --user <id>` 重新签发。",
      });
    }
  }

  if (req.method === "GET" && path === "/api/cockpit") {
    /*
     * ⚠️ 这条路由此前**唯独没有** `TunnelUnreachable → 503` 的映射,而它是座舱的
     *   主数据路由。全仓有 10 处做了这个映射(`/api/board/card` · `/api/cron/*` ·
     *   `/api/notebook/read` · `/api/agent/*`),漏的偏偏是最常走的那条。
     *
     *   后果不是"泄漏"也不是"端陈数据"(那条不变量没破,e2e 的 `P0_NO_STALE`
     *   与 `P4_UI_SHOWS_ERROR` 都证明它确实拒绝作答),而是**故障叙述错了**:
     *   前端把 500 当"未知错误",于是屏幕上写的是「internal — brain unreachable」
     *   而不是那句该有的「脑不可达」。人看到的是一句半技术半乱码的话。
     *
     *   由全景层 e2e 的 `P0_UNREACHABLE_SHAPE` 连续两轮抓到并钉住。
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
      const raw = await callTool("kanban_card", { task_id: cardId, board }, tunnelAs(principal));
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

  // ── 定时任务按需读(ADR 0083 的 kanban_card 同形:正文永不进快照,点开才拉)──────
  // 三条路由共用一套前置:job_id 形状 → 可见性 404 → callTool → 构造式白名单。
  // cron 对 partner 整体不可见(`sanitizeCronJobs()` 恒 null),所以这里天然对 partner 404,
  // **不要**再加第二条 partner 规则 —— 两处各写一遍必然漂移。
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
      const scoped = scopeCockpit(await loadCockpit(principal), principal);
      // 不可见与不存在回同一个 404 —— 不给存在性 oracle。
      if (!cronJobVisible(scoped, jobId)) return send(res, 404, { error: "not_found" });

      if (kind === "runs") {
        const offset = Number(url.searchParams.get("offset") ?? "0");
        const limit = Number(url.searchParams.get("limit") ?? "50");
        if (!Number.isFinite(offset) || !Number.isFinite(limit)) {
          return send(res, 400, { error: "invalid_paging" });
        }
        const raw = await callTool("cron_runs", {
          job_id: jobId,
          offset: Math.max(0, Math.trunc(offset)),
          limit: Math.min(500, Math.max(1, Math.trunc(limit))),
        }, tunnelAs(principal));
        const page = buildCronRuns(raw);
        return page ? send(res, 200, page) : send(res, 404, { error: "not_found" });
      }
      if (kind === "run") {
        const raw = await callTool("cron_run_output", { job_id: jobId, filename }, tunnelAs(principal));
        const detail = buildCronRunDetail(raw);
        return detail ? send(res, 200, detail) : send(res, 404, { error: "not_found" });
      }
      const raw = await callTool("cron_get", { job_id: jobId }, tunnelAs(principal));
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

  // ── /api/bot/runs* 已随 ADR 0088 整体退役 ─────────────────────────────────
  //
  // 那里曾是 Panel 自持的 Function Calling 循环(orchestrator + 18 工具的 JSON Schema
  // + 每轮 manifest 编译 + panel 自己的 LLM key + 配额 + BotRun store)。
  // 现在「问 OC / 让 OC 干活」**只有一条路**:`/api/agent/*` 中继到后台 Hermes。
  // 座舱侧不再有任何模型调用 —— 不留兼容路由,免得有人以为还能回去。

  // ── 「我的手」(实施计划 W4)────────────────────────────────────────────
  //
  // 接一台机器的完整流程都在这三条路由上,全程不碰 env、不重启服务:
  //   GET    /api/hands            我的机器台账(不含任何 token 材料)
  //   POST   /api/hands            签发一台新机器 → 返回**只显示一次**的装机命令
  //   DELETE /api/hands/<label>    撤销(≤60s 生效,受公网清单缓存限制)
  //
  // 归属由私域按请求身份钉死 —— panel 不传 user,也就无从指定别人。
  if (path === "/api/hands" || path.startsWith("/api/hands/")) {
    const detail = /^\/api\/hands\/([A-Za-z0-9][A-Za-z0-9._-]{0,47})$/.exec(path);

    if (req.method === "GET" && path === "/api/hands") {
      const out = await callTool("hand_list", {}, tunnelAs(principal)) as Record<string, unknown>;
      return out?.ok === true
        ? send(res, 200, { hands: out.hands ?? [] })
        : send(res, 502, { error: "hands_unavailable" });
    }

    if (req.method === "POST" && path === "/api/hands") {
      const body = (await readBody(req)) as { label?: unknown; engine?: unknown };
      const out = await callTool("hand_issue", {
        label: String(body.label ?? ""),
        engine: String(body.engine ?? "cc"),
      }, tunnelAs(principal)) as Record<string, unknown>;
      if (out?.ok !== true || typeof out.token !== "string") {
        return send(res, 400, { error: String(out?.error ?? "hand_issue_failed") });
      }
      // 装机命令由 panel 拼 —— 它是**唯一**知道公网基址的一方(私域看到的是 tailnet 地址)。
      // 与 `x-oc-public-base` 同一个理由:不能让请求方决定烙什么地址。
      const base = envStr("OC_PANEL_PUBLIC_URL", "").replace(/\/+$/, "");
      return send(res, 201, {
        ok: true,
        label: out.label,
        engine: out.engine,
        // ★ 明文 token 在**这一次响应**里出现,之后私域也复现不出来。前端必须让人当场复制。
        install_command: base
          ? `curl -fsSL ${base}/oc | OC_TOKEN=${out.token} sh`
          : `OC_TOKEN=${out.token} sh -c 'curl -fsSL <你的座舱地址>/oc | sh'`,
        token_shown_once: true,
      });
    }

    if (req.method === "DELETE" && detail) {
      const out = await callTool("hand_revoke", { label: detail[1] },
        tunnelAs(principal)) as Record<string, unknown>;
      // 撤销别人的机器与"没这台机器"在私域已经收敛成同一个 not_found,这里原样透传。
      return out?.ok === true
        ? send(res, 200, { ok: true, note: "已撤销;公网网关最多 60 秒后完全失效。" })
        : send(res, 404, { error: "not_found" });
    }

    return send(res, 404, { error: "not_found" });
  }

  // ── 行动面(action-plane §4)────────────────────────────────────────────
  //
  // 主动面与被动面是同一台上下文编译器的两个方向:被动面把无界系统状态**压缩**成一眼可决的
  // 异常(接收者=人),主动面把一句模糊话**放大**成意图最显著的结构化上下文(接收者=agent)。
  //
  // 目录是**构建期闭集**(见 actions/registry.ts 头部):能运行时注册行动 = 任意 prompt 注入面。
  if (req.method === "GET" && path === "/api/actions") {
    const viewParam = url.searchParams.get("view");
    const view = (NAV_KEYS as readonly string[]).includes(viewParam ?? "")
      ? (viewParam as NavKey)
      : null;
    return send(res, 200, {
      flows: actionFlowsFor(principal.kind, view),
      // 前端据此决定要不要显示"深答会慢"的提示(§5.7:不确定就问人,别赌)。
      hermes_runtime_available: false,
    });
  }

  // ── L2 会话(action-plane §3 / §5.4)──────────────────────────────────────
  //
  // **panel 只转发,存储在私域** —— 会话是"需要记住"的东西,按 §5.1 的判据归 OC 侧。
  // 私域只存索引与每轮问题原文,不存答案正文;owner 隔离与 anchor 闭集校验也在那边做
  // (校验放权威侧,不放转发侧 —— 转发侧的校验会被绕过,权威侧的不会)。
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
    // anchor 越闭集是**用户输入错误**(400),不是权威挂了(502)。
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
    // 不存在与不属于你在私域侧就是同一个 not_found —— panel 原样透传,不二次解释。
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

  // 记录杂思 / 上浮结论 —— **放在 partner 只读闸之前**,因为写全开、读限 scope 的不对称是故意的:
  // 让协作者随手丢想法价值很高、风险很低(隔离目录 + 强制署名 + 只写不读)。
  if (req.method === "POST" && path === "/api/notebook/capture") {
    const checked = acceptCapture(await readBody(req), principal);
    if (!checked.ok) return send(res, 400, { error: "invalid_capture", detail: checked.reason });
    try {
      const call = captureToolCall(checked.value);
      const raw = await callTool(call.tool, call.args, tunnelAs(principal));
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (result?.ok !== true || typeof result.relpath !== "string") {
        return send(res, 422, { error: "rejected_by_brain", detail: "笔记权威拒绝了这次写入" });
      }
      const ref = notebookRef(result.relpath);
      // 落盘了就必须留痕:审计失败不改写已发生的业务结果,但不能装作没写过。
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
   * ADR 0091:通用 partner 写闸**已删**。
   *
   * 「认证是唯一的权限边界:通过 = 全能力」—— 已认证用户之间不再有能力差。
   * 用户之间的隔离改由**数据**承担:私域按 principal 出快照、按归属过滤行
   * (`brain-mcp/intent/control/scope.py`),而不是在这里按 kind 拒一整类方法。
   *
   * ⚠️ 这道闸此前只挡 POST,所以它从来挡不住 GET —— `/api/notebook/read` 与
   *   `/api/agent/runs` 各自另立了一道 founder-only。那两道同批删,理由同上。
   */

  // ── 笔记正文按需读(ADR 0090)────────────────────────────────────────────────
  //
  // 索引早已在快照里(`learning.notebook`),**正文永远不进快照**(ADR 0062 metadata-only
  // 一个字不放松)—— 所以只在人显式点开某一篇时,经这条端点过一次。
  //
  // ★ **founder-only,partner 连 GET 都不给。** 上面那道 partner 闸只挡 POST,不够
  //   (与 agent 中继同一个理由,见下方那段)。既有策略是「写全开、读限 scope」的
  //   **刻意不对称**:capture 故意放在 partner 闸**之前**(隔离目录 + 强制署名 + 只写不读),
  //   读则必须在闸**之后**。笔记是创始人的私人资产,不是协作面。
  //   ⚠️ 在**服务端**拒,不靠前端不给入口 —— UI 藏不是边界。
  if (path === "/api/notebook/read") {
    // ADR 0091:founder-only **已删** —— 笔记是**共享**的知识底座,不按用户分区
    // (0090 当时的顾虑是「partner 是受限身份」,而 0091 之后不存在受限身份)。
    if (req.method !== "GET") return send(res, 405, { error: "method_not_allowed" });
    const rel = (url.searchParams.get("path") ?? "").trim();
    // 纵深第二道:`notebook_tools.read()` 侧本就有校验,这里不依赖它。
    if (!rel || rel.startsWith("/") || rel.includes("..") || rel.includes("\0")) {
      return send(res, 400, { error: "invalid_path", detail: "path 必须是 notebook 内的相对路径" });
    }
    try {
      const raw = await callTool("recall_notebook", { path: rel }, tunnelAs(principal));
      const result = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? (raw as Record<string, unknown>)
        : null;
      if (!result || typeof result.error === "string") {
        return send(res, 404, { error: "not_found", detail: String(result?.error ?? "读不到这一篇") });
      }
      return send(res, 200, result);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      throw error;
    }
  }

  // ── Agent 中继(docs/design/agent-relay.md)────────────────────────────────
  //
  // 总原则:座舱只做导航与讲解,其余一切「问 OC / 让 OC 干活」路由到后台 Hermes。
  // 链路:浏览器 ←SSE←(本层)←MCP← brain-mcp ←HTTP /v1← Gateway:8643。
  //
  // ★ **整面 founder-only,partner 连 GET 都不给** —— 它能起一个有 shell 权限的
  //   后台 run;拿到 run_id 就能顺着 approve。上面那道 partner 闸只挡 POST,不够。
  // ADR 0091:agent 中继的 founder-only **已删**。它当初的理由是「能起一个有 shell
  // 权限的后台 run」—— 而 0091 之后**已认证 = 全能力**,起后台 run 正是全能力的一部分。
  // 真正的边界回到那道认证门(北京公网机的账密 / token)与数据侧的归属过滤。

  if (req.method === "POST" && path === "/api/agent/runs") {
    const checked = acceptAgentStart(await readBody(req), config.input.maxInputChars);
    if (!checked.ok) return send(res, 400, { error: "invalid_agent_start", detail: checked.reason });
    try {
      const raw = await callTool("agent_run_start", { ...checked.value }, tunnelAs(principal));
      const failed = relayError(raw);
      if (failed) return send(res, 502, { error: failed.code, detail: failed.message });
      const run = buildAgentRun(raw);
      if (!run?.run_id) return send(res, 502, { error: "gateway-error", detail: "后台没有返回 run_id" });
      return send(res, 201, run);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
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

    // ── 事件流:内部按 cursor 轮询 brain-mcp,对浏览器重发成 SSE ──────────────
    //
    // ★ Gateway 侧本身就是 `GET …/events?cursor=` 的 JSON 轮询,**不是 SSE**
    //   —— 上游 webui 自己也是这么做的(轮询 observe_run 再重发成它的 SSE)。
    //   轮询只发生在 panel↔brain-mcp(同 tailnet,毫秒级);浏览器这一跳是推。
    if (req.method === "GET" && operation === "events") {
      res.writeHead(200, {
        "content-type": "text/event-stream; charset=utf-8",
        "cache-control": "no-store",
        connection: "keep-alive",
        "x-content-type-options": "nosniff",
      });
      const frame = (value: unknown): void => { res.write(`data: ${JSON.stringify(value)}

`); };
      // 断线续传:前端把上次的 cursor 带回来,不从头重放。
      let cursor: string | null = url.searchParams.get("cursor") || null;
      let closed = false;
      req.on("close", () => { closed = true; });
      try {
        while (!closed) {
          const raw = await callTool("agent_run_observe", { run_id: runId, cursor }, tunnelAs(principal));
          const failed = relayError(raw);
          if (failed) {
            frame({ kind: "relay-error", code: failed.code, message: failed.message });
            break;
          }
          const observed = buildAgentObservation(raw);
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
          // 250ms:体感接近流式,且远低于 gateway 自身的 token 产出速率。
          await new Promise((resolve) => setTimeout(resolve, 250));
        }
      } catch (error) {
        frame({
          kind: "relay-error",
          code: error instanceof TunnelUnreachable ? "brain-unreachable" : "gateway-error",
          message: error instanceof Error ? error.message : String(error),
        });
      }
      if (!closed) res.end();
      return;
    }

    if (req.method === "GET" && !operation) {
      try {
        const raw = await callTool("agent_run_status", { run_id: runId }, tunnelAs(principal));
        const failed = relayError(raw);
        if (failed) return send(res, 502, { error: failed.code, detail: failed.message });
        const run = buildAgentRun(raw);
        return run ? send(res, 200, run) : send(res, 404, { error: "not_found" });
      } catch (error) {
        return send(res, 503, { error: "brain_unreachable", detail: String(error) });
      }
    }

    if (req.method === "POST") {
      const body = operation === "cancel" ? {} : await readBody(req);
      let tool = "";
      let args: Record<string, unknown> = { run_id: runId };
      if (operation === "cancel") {
        tool = "agent_run_cancel";
      } else if (operation === "approval") {
        const checked = acceptApproval(body);
        if (!checked.ok) return send(res, 400, { error: "invalid_approval", detail: checked.reason });
        tool = "agent_run_approve";
        args = { run_id: runId, ...checked.value };
      } else if (operation === "clarify") {
        const checked = acceptClarify(body);
        if (!checked.ok) return send(res, 400, { error: "invalid_clarify", detail: checked.reason });
        tool = "agent_run_clarify";
        args = { run_id: runId, ...checked.value };
      } else if (operation === "message") {
        const checked = acceptMessage(body, config.input.maxInputChars);
        if (!checked.ok) return send(res, 400, { error: "invalid_message", detail: checked.reason });
        tool = "agent_run_message";
        args = { run_id: runId, ...checked.value };
      } else {
        return send(res, 404, { error: "not_found" });
      }
      try {
        const raw = await callTool(tool, args, tunnelAs(principal));
        const failed = relayError(raw);
        if (failed) return send(res, 502, { error: failed.code, detail: failed.message });
        return send(res, 200, { ok: true });
      } catch (error) {
        if (error instanceof TunnelUnreachable) {
          return send(res, 503, { error: "brain_unreachable", detail: error.detail });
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
      // create 之外的动作都要先证明这个 job 已在作用域快照里。
      if (checked.value.action !== "cron.create") {
        const scoped = scopeCockpit(await loadCockpit(principal), principal);
        if (!cronJobVisible(scoped, checked.value.job_id)) {
          return send(res, 404, { error: "not_found" });
        }
      }
      const call = cronActionToolCall(checked.value);
      const raw = await callTool(call.tool, call.args, tunnelAs(principal));
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      // ★ 必须清缓存:快照 TTL 是 60s,不清的话暂停一个 job 之后面板还会拿旧值
      // 冒充现状最多一分钟 —— 「在隐蔽故障下默默展示陈数据」正是本仓一直在防的事。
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
      // run_now 的返回带 status:"running",前端据此起轮询;其余动作回 job 本身。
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
      const call = boardActionToolCall(checked.value, principal.id);
      // One guarded write, never an automatic retry after stale.
      const raw = await callTool(call.tool, call.args, tunnelAs(principal));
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
      const approval = await prepareApproval({
        source: "cockpit:workitem",
        confirmation_id: checked.value.request_id,
        target_refs: [checked.value.project_ref],
        evidence_refs: [`brain-mcp://workitem/${checked.value.request_id}`],
      }, principal);
      const call = workItemToolCall(
        checked.value,
        approval,
      );
      const out = await callTool(call.tool, call.args, tunnelAs(principal));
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
      const result = await applyCheckedIntent(checked.value, principal);
      const audit = await appendAudit(intentRecord(checked.value, evidenceFor(checked.value)), principal);
      return send(res, 201, {
        id: checked.value.id,
        slug: checked.value.slug,
        state: "applied",
        result,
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
      // 隐蔽失败是最坑人的:写不进去就说写不进去,不假装已受理。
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

  // 绕过开关开着时嗊得足够难看 —— 这不是嘴上安全。这类开关真正的死法从来不是"有人滥用",
  // 而是"测完忘了关",过一周没人记得它开过。日志里不刺眼,就没人会想起来。
  if (config.login.bypass) {
    console.warn(
      "\n!!! OC_LOGIN_BYPASS=1 —— 登录鉴权已关闭(测试环境专用)\n" +
        "!!! 任何能访问到这个端口的人都能看到全部面板内容。公网部署必须把它拿掉。\n",
    );
  }
});
