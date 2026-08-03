import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { createHash, randomBytes } from "node:crypto";
import { config, isDev } from "./config.js";
import { tokenFrom, verify } from "../../shared/admission.js";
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
  issuePrincipalSession,
  principalFromSession,
  principalLoginEnabled,
  scopeCockpit,
  type Principal,
} from "./principal.js";
import { callTool, fetchSnapshot, listToolNames, tunnelEnabled, tunnelOptions, TunnelUnreachable } from "./tunnel.js";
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
import { acceptBotContext } from "./consult.js";
import { intentToolCall } from "./intent-tool.js";
import { acceptWorkItemCreate, workItemResult, workItemToolCall } from "./work-items.js";
import { acceptProjectCreate } from "./project-create.js";
import {
  answerRecord,
  acceptRecordSource,
  intentRecord,
  persistRecord,
  verifyRecordRetry,
} from "./records.js";
import type { AuditStatus, RecordAppendRequest } from "../../contract/receipt.js";
import type { Intent } from "../../contract/intent.js";
import { createBotQuota } from "./quota.js";
import type { CockpitSnapshot } from "../../contract/cockpit.js";
import { loadSemanticCatalog } from "./semantic/catalog.js";
import { BotRunStore } from "./bot/run-store.js";
import { BotOrchestrator } from "./bot/orchestrator.js";
import { acceptBotDecision, acceptBotObservation, acceptBotRunCreate } from "./bot/input.js";
import type { BotRunView } from "../../contract/bot-run.js";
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

/**
 * Cockpit 面板服务(ADR 0064 的两个服务之一;另一个是 `gateway/` 公网手面网关,**独立进程、不互相 import**)。
 * 分法是受众:本服务服务创始人的浏览器,`gateway` 服务任意机器上的手。
 *
 * API 契约见 brief §8:
 *   GET  /api/cockpit  → CockpitSnapshot(前端只读)
 *   POST /api/bot/runs → Panel-owned Function Calling run
 *   POST /api/intent   → { id, state:"applied", result }(area/goal/project/team/memory)
 *                        经隧道即时生效;失败就如实失败,没有 bus 等待队列(ADR-0072)
 *   POST /api/records/retry → 只重试本进程 HMAC 绑定的 metadata-only 回执
 * 成功回答/变更/落卡均附 audit:recorded|pending;审计失败不改写已发生的业务结果。
 * 准入面(`session.ts`):
 *   GET  /api/me · POST /api/login · POST /api/logout
 *
 * 零依赖(只用 node: 内置):这台是公网机,少一个包就少一片供应链攻击面。
 */

// 快照缓存:bus 是 10 分钟一推,没必要每个请求都 git fetch
let cached: { snap: CockpitSnapshot; at: number } | null = null;
const SNAPSHOT_TTL_MS = 60_000;

/** 模型调用配额在创建 BotRun 前扣除。 */
const botQuota = createBotQuota(config.llm.quota);

/** 草案确认的进程级签名。重启后旧草案失效,但不引入数据库或第二真相源。 */
const interactionSecret = randomBytes(32);

/** 登录失败节流(`session.ts`)。密码可爆破,这是 token 没有的弱点,所以它必须自带一把闸。 */
const loginThrottle = createLoginThrottle();

/**
 * 配额的分桶身份。**只用 token 的 hash,不留明文** —— 与 `shared/admission.ts` 同一条纪律:
 * 这台机上任何地方都不该出现可用的明文凭据。
 *
 * 优先级:token(机器面,一把 key 一个桶)> 登录用户(浏览器面)> 连接地址。
 * 最后那一档只在开发模式成立:公网部署在 nginx 后面,`remoteAddress` 恒为 127.0.0.1,
 * 拿它分桶等于不分桶。
 */
function identityOf(req: IncomingMessage, token: string | null, principal: Principal | null): string {
  if (token) return `k:${createHash("sha256").update(token, "utf8").digest("hex").slice(0, 16)}`;
  if (principal) return `u:${principal.id}`;
  return `a:${req.socket.remoteAddress ?? "unknown"}`;
}

const TUNNEL = tunnelOptions();
const RECORD_TIMEOUT_MS = 3_000;

function publicPrincipal(principal: Principal): { kind: Principal["kind"]; id: string } {
  return { kind: principal.kind, id: principal.id };
}

async function appendAudit(record: RecordAppendRequest): Promise<AuditStatus> {
  const audit = await persistRecord(
    record,
    interactionSecret,
    (payload) => callTool("record_append", payload as unknown as Record<string, unknown>, TUNNEL, RECORD_TIMEOUT_MS),
  );
  if (audit.state === "recorded") cached = null;
  return audit;
}

const botRuns = new BotRunStore();

/** 与 `bot/orchestrator.ts` 的 owner 同形 —— 两处必须一致,否则同一个人会看到两套历史。 */
function sessionOwner(principal: Principal): string {
  return `${principal.kind}:${principal.id}`;
}

/**
 * L2 会话 —— **panel 只是代理,存储在私域**(brain-mcp `session_*` 工具)。
 *
 * 为什么不落 panel:panel 跑在公网暴露机上、设计上无持久状态;而
 * `action-plane.md` §5.1 的切分判据是「凡是需要**记住**的交给私域」。
 * 落 panel 等于给公网面加第一个落盘文件,且换机器即丢、被攻陷即泄。
 *
 * 私域侧只存索引与每轮**问题原文**,不存答案正文(答案在上面的 `botRuns` 里、有 TTL)。
 */
async function sessionTool(
  tool: string,
  args: Record<string, unknown>,
): Promise<Record<string, unknown>> {
  const raw = await callTool(tool, args, TUNNEL);
  return raw != null && typeof raw === "object" && !Array.isArray(raw)
    ? (raw as Record<string, unknown>)
    : { ok: false, error: "会话权威返回了非对象" };
}
const botOrchestrator = new BotOrchestrator(botRuns, {
  callBrain: (tool, args, timeoutMs) => callTool(tool, args, TUNNEL, timeoutMs),
  appendAudit,
  onMutation: () => { cached = null; },
});

function botTerminal(view: BotRunView): boolean {
  return view.state === "succeeded" || view.state === "failed" || view.state === "canceled";
}

async function finalizeBotAnswer(view: BotRunView, principal: Principal): Promise<BotRunView> {
  let finalized = view;
  if (principal.kind !== "partner" && view.state === "succeeded" && view.answer && !view.answer.audit) {
    const generatedAt = botOrchestrator.snapshotGeneratedAt(view.id, principal);
    if (generatedAt) {
      const audit = await appendAudit(answerRecord(view.id, {
        answer: view.answer.text,
        jumps: view.answer.jumps,
        semantic_refs: view.answer.semantic_refs,
        tool_refs: view.answer.tool_refs,
      }, generatedAt, view.context));
      finalized = botOrchestrator.attachAnswerAudit(view.id, principal, audit) ?? view;
    }
  }
  if (botTerminal(finalized)) botOrchestrator.compact(finalized.id, principal);
  return finalized;
}

async function loadCockpit(force = false): Promise<CockpitSnapshot> {
  if (!force && cached && Date.now() - cached.at < SNAPSHOT_TTL_MS) return cached.snap;

  // ADR 0072 终态:隧道是**唯一**路径,公网不持私域数据副本。
  // 不再有 bus 兜底 —— 兜底看上去是善意,实际上会让面板在隐蔽故障下默默展示陈数据:
  // 你看到一个看上去正常的面板,却不知道它已经不是现实。宁可报错。
  if (!tunnelEnabled(TUNNEL)) {
    throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  }
  const raw = await fetchSnapshot(TUNNEL);
  const snap = project(raw, []);   // 隧道路径下没有"待回放意图队列"这回事
  cached = { snap, at: Date.now() };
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

async function applyIntent(intent: Intent): Promise<unknown> {
  const call = intentToolCall(intent);
  return callTool(call.tool, call.args, TUNNEL);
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

async function applyCheckedIntent(intent: Intent): Promise<unknown> {
  if (!tunnelEnabled(TUNNEL)) throw new TunnelUnreachable("OC_BRAIN_URL 未配置");
  const result = await applyIntent(intent);
  cached = null;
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
  let principal = wantsLogin
    ? principalFromSession(cookieFrom(req.headers.cookie, SESSION_COOKIE), config.login, config.partners)
    : null;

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
    const matched = authenticatePrincipal(String(body.user ?? ""), String(body.password ?? ""), config.login, config.partners);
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

  if (req.method === "POST" && path === "/api/logout") {
    return send(res, 200, { ok: true }, { "set-cookie": clearedCookie(config.login) });
  }

  // 应用层准入(ADR 0064/0066):替代 tailnet 的网络层准入。
  // 两条腿并列 —— **人走登录会话,机器走准入 token**,谁通过都放行。
  // 两把锁都没配才是开发模式,那一档由 `verify` 内部的 `isDev` 处理(见 config.guardedElsewhere)。
  const token = tokenFrom(req.headers);
  if (principal === null && !(await verify(token, { ...config, brainUrl: TUNNEL.brainUrl }))) {
    // 因由要按**来者是谁**说:机器带了 token 却被拒,告诉它"token 无效"才有用;
    // 回一句"请登录"会让运维顺着完全错误的方向排查。
    return send(res, 401, {
      error: "unauthorized",
      detail: token ? "无效的准入 token" : wantsLogin ? "未登录或会话已过期" : "缺少准入 token",
      login_required: wantsLogin,
    });
  }
  if (principal === null) principal = { kind: "founder", id: config.login.user || "founder" };

  if (req.method === "GET" && path === "/api/cockpit") {
    const snap = await loadCockpit(url.searchParams.get("refresh") === "1");
    return send(res, 200, scopeCockpit(snap, principal));
  }

  const boardCardPath = /^\/api\/board\/card\/([A-Za-z0-9._~-]{1,128})$/.exec(path);
  if (req.method === "GET" && boardCardPath) {
    const cardId = boardCardPath[1];
    const board = url.searchParams.get("board") ?? "";
    if (!/^[A-Za-z0-9._~-]{1,128}$/.test(board)) {
      return send(res, 400, { error: "invalid_board" });
    }
    try {
      const scoped = scopeCockpit(await loadCockpit(), principal);
      // Same 404 for invisible and nonexistent Cards:Partner must not get an existence oracle.
      if (!boardCardVisible(scoped, board, cardId)) {
        return send(res, 404, { error: "not_found" });
      }
      const raw = await callTool("kanban_card", { task_id: cardId, board }, TUNNEL);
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
      const scoped = scopeCockpit(await loadCockpit(), principal);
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
        }, TUNNEL);
        const page = buildCronRuns(raw);
        return page ? send(res, 200, page) : send(res, 404, { error: "not_found" });
      }
      if (kind === "run") {
        const raw = await callTool("cron_run_output", { job_id: jobId, filename }, TUNNEL);
        const detail = buildCronRunDetail(raw);
        return detail ? send(res, 200, detail) : send(res, 404, { error: "not_found" });
      }
      const raw = await callTool("cron_get", { job_id: jobId }, TUNNEL);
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

  if (req.method === "POST" && path === "/api/bot/runs") {
    const checked = acceptBotRunCreate(await readBody(req), config.llm.maxQuestionChars);
    if (!checked.ok) return send(res, 400, {
      error: checked.reason.startsWith("问题最多") ? "question_too_long" : "bad_request",
      detail: checked.reason,
    });
    const verdict = botQuota.take(identityOf(req, token, principal));
    if (!verdict.ok) {
      return send(res, 429, { error: "rate_limited", detail: "BotRun 额度已用尽", retry_after_sec: verdict.retryAfterSec },
        { "retry-after": String(verdict.retryAfterSec) });
    }
    try {
      const snapshot = scopeCockpit(await loadCockpit(), principal);
      const catalog = loadSemanticCatalog(principal.kind);
      const availableBrainTools = await listToolNames(TUNNEL);
      const view = await botOrchestrator.create({
        question: checked.value.question,
        intent: checked.value.intent,
        surface: checked.value.surface,
        context: acceptBotContext(checked.value.context),
      }, principal, snapshot, catalog, availableBrainTools);
      return send(res, 201, await finalizeBotAnswer(view, principal));
    } catch (error) {
      return send(res, 502, { error: "bot_run_failed", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  const botPath = /^\/api\/bot\/runs\/(bot-[0-9a-f-]{36})(?:\/(events|observations|decisions))?$/.exec(path);
  if (botPath) {
    const [, runId, operation] = botPath;
    if (req.method === "GET" && operation === "events") {
      const current = botOrchestrator.get(runId, principal);
      if (!current) return send(res, 404, { error: "not_found" });
      res.writeHead(200, {
        "content-type": "text/event-stream; charset=utf-8",
        "cache-control": "no-store",
        connection: "keep-alive",
        "x-content-type-options": "nosniff",
      });
      const write = (view: BotRunView): void => {
        res.write(`data: ${JSON.stringify(view)}\n\n`);
      };
      write(current);
      if (botTerminal(current)) {
        res.end();
        return;
      }
      let unsubscribe: (() => void) | null = null;
      unsubscribe = botOrchestrator.subscribe(runId, principal, (view) => {
        write(view);
        if (botTerminal(view)) {
          unsubscribe?.();
          res.end();
        }
      });
      req.on("close", () => unsubscribe?.());
      return;
    }
    if (req.method === "GET" && !operation) {
      const view = botOrchestrator.get(runId, principal);
      return view ? send(res, 200, view) : send(res, 404, { error: "not_found" });
    }
    if (req.method === "POST" && operation === "observations") {
      const observation = acceptBotObservation(await readBody(req));
      if (!observation.ok) return send(res, 400, { error: "bad_observation", detail: observation.reason });
      const view = await botOrchestrator.observe(runId, principal, observation.value);
      return view
        ? send(res, 200, await finalizeBotAnswer(view, principal))
        : send(res, 409, { error: "run_state_mismatch" });
    }
    if (req.method === "POST" && operation === "decisions") {
      const decision = acceptBotDecision(await readBody(req));
      if (!decision.ok) return send(res, 400, { error: "bad_decision", detail: decision.reason });
      const view = await botOrchestrator.decide(runId, principal, decision.value);
      return view
        ? send(res, 200, await finalizeBotAnswer(view, principal))
        : send(res, 409, { error: "run_state_mismatch" });
    }
    if (req.method === "DELETE" && !operation) {
      const view = botOrchestrator.cancel(runId, principal);
      return view ? send(res, 200, view) : send(res, 404, { error: "not_found" });
    }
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
    const out = await sessionTool("session_list", { owner: sessionOwner(principal) });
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
      owner: sessionOwner(principal),
      runtime: "panel",
      ...(source.anchor === undefined ? {} : { anchor: source.anchor }),
    });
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
      owner: sessionOwner(principal),
      session_id: sessionDetail[1],
    });
    // 不存在与不属于你在私域侧就是同一个 not_found —— panel 原样透传,不二次解释。
    return out.ok === true ? send(res, 200, { session: out.session }) : send(res, 404, { error: "not_found" });
  }

  if (sessionDetail && req.method === "DELETE") {
    const out = await sessionTool("session_delete", {
      owner: sessionOwner(principal),
      session_id: sessionDetail[1],
    });
    return out.ok === true ? send(res, 200, { ok: true }) : send(res, 404, { error: "not_found" });
  }

  const sessionTurns = /^\/api\/sessions\/([A-Za-z0-9-]{1,80})\/turns$/.exec(path);
  if (sessionTurns && req.method === "POST") {
    const body = await readBody(req);
    const source = body != null && typeof body === "object" && !Array.isArray(body)
      ? (body as Record<string, unknown>)
      : {};
    const out = await sessionTool("session_append_turn", {
      owner: sessionOwner(principal),
      session_id: sessionTurns[1],
      question: typeof source.question === "string" ? source.question : "",
      run_id: typeof source.run_id === "string" ? source.run_id : "",
      ...(typeof source.flow_id === "string" ? { flow_id: source.flow_id } : {}),
    });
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
      const raw = await callTool(call.tool, call.args, TUNNEL);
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
      });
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

  if (principal.kind === "partner" && req.method === "POST") {
    return send(res, 403, { error: "partner_read_only", detail: "合作伙伴当前只可读取授权项目并使用快答" });
  }

  // ── Agent 中继(docs/design/agent-relay.md)────────────────────────────────
  //
  // 总原则:座舱只做导航与讲解,其余一切「问 OC / 让 OC 干活」路由到后台 Hermes。
  // 链路:浏览器 ←SSE←(本层)←MCP← brain-mcp ←HTTP /v1← Gateway:8642。
  //
  // ★ **整面 founder-only,partner 连 GET 都不给** —— 它能起一个有 shell 权限的
  //   后台 run;拿到 run_id 就能顺着 approve。上面那道 partner 闸只挡 POST,不够。
  if (path === "/api/agent/runs" || path.startsWith("/api/agent/runs/")) {
    if (principal.kind !== "founder") {
      return send(res, 403, { error: "founder_only", detail: "后台 agent 只对创始人开放" });
    }
  }

  if (req.method === "POST" && path === "/api/agent/runs") {
    const checked = acceptAgentStart(await readBody(req), config.llm.maxQuestionChars);
    if (!checked.ok) return send(res, 400, { error: "invalid_agent_start", detail: checked.reason });
    try {
      const raw = await callTool("agent_run_start", { ...checked.value }, TUNNEL);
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
          const raw = await callTool("agent_run_observe", { run_id: runId, cursor }, TUNNEL);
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
        const raw = await callTool("agent_run_status", { run_id: runId }, TUNNEL);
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
        const checked = acceptMessage(body, config.llm.maxQuestionChars);
        if (!checked.ok) return send(res, 400, { error: "invalid_message", detail: checked.reason });
        tool = "agent_run_message";
        args = { run_id: runId, ...checked.value };
      } else {
        return send(res, 404, { error: "not_found" });
      }
      try {
        const raw = await callTool(tool, args, TUNNEL);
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
        const scoped = scopeCockpit(await loadCockpit(), principal);
        if (!cronJobVisible(scoped, checked.value.job_id)) {
          return send(res, 404, { error: "not_found" });
        }
      }
      const call = cronActionToolCall(checked.value);
      const raw = await callTool(call.tool, call.args, TUNNEL);
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      // ★ 必须清缓存:快照 TTL 是 60s,不清的话暂停一个 job 之后面板还会拿旧值
      // 冒充现状最多一分钟 —— 「在隐蔽故障下默默展示陈数据」正是本仓一直在防的事。
      cached = null;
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
      });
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
      const scoped = scopeCockpit(await loadCockpit(), principal);
      if (!boardCardVisible(scoped, checked.value.board, checked.value.task_id)) {
        return send(res, 404, { error: "not_found" });
      }
      const call = boardActionToolCall(checked.value, principal.id);
      // One guarded write, never an automatic retry after stale.
      const raw = await callTool(call.tool, call.args, TUNNEL);
      const response = raw != null && typeof raw === "object" && !Array.isArray(raw)
        ? raw as Record<string, unknown>
        : null;
      cached = null;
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
      });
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
      const snapshot = await loadCockpit();
      const checked = acceptWorkItemCreate(snapshot, body);
      if (!checked.ok) return send(res, 400, { error: "invalid_work_item", detail: checked.reason });
      const call = workItemToolCall(checked.value);
      const out = await callTool(call.tool, call.args, TUNNEL);
      const parsed = workItemResult(out);
      if (!parsed.ok) return send(res, 422, { error: "rejected_by_brain", detail: parsed.reason });
      cached = null;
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
    const checked = acceptProjectCreate(await loadCockpit(), await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_project", detail: checked.reason });
    try {
      const result = await applyCheckedIntent(checked.value);
      const audit = await appendAudit(intentRecord(checked.value, evidenceFor(checked.value)));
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
      const out = await applyCheckedIntent(checked.intent);
      const evidence = [
        ...evidenceFor(checked.intent),
        ...(source.ref ? [{ label: source.ref, href: source.ref }] : []),
      ];
      const audit = await appendAudit(intentRecord(checked.intent, evidence));
      return send(res, 200, { id: checked.intent.id, state: "applied", result: out, audit });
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
    return send(res, 200, await appendAudit(body.record));
  }

  // MessageAction.endpoint(放行/解阻等)—— 裁决 E:双向只给 team/memory,
  // 看板动作**不在公网可写范围**。这里明确拒绝并指路,不做假按钮、不悄悄吞掉。
  if (req.method === "POST" && path.startsWith("/api/")) {
    return send(res, 501, {
      error: "not_on_public_plane",
      detail: "看板/网关动作只在私域控制面执行(ADR 0063 裁决 E);请按消息卡的 action_ref 前往",
    });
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
