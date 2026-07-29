import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { createHash, randomBytes, randomUUID } from "node:crypto";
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
import { callTool, fetchSnapshot, tunnelEnabled, tunnelOptions, TunnelUnreachable } from "./tunnel.js";
import { project } from "./project.js";
import { accept } from "./intents.js";
import { acceptAskContext, acceptAskMode } from "./consult.js";
import { ask, type ConsultRunner } from "./ask.js";
import { compileInteraction, compileRun, toProposal, validateRunPlan } from "./interaction.js";
import { intentToolCall } from "./intent-tool.js";
import { runReceiptFromResult, runToolCall } from "./run-tool.js";
import { acceptWorkItemCreate, workItemResult, workItemToolCall } from "./work-items.js";
import { acceptCreationStepRequest, acceptProjectCreate, compileCreationStep, creationStepNeedsModel } from "./creation.js";
import {
  answerRecord,
  acceptRecordSource,
  changeRecord,
  intentRecord,
  persistRecord,
  runRecord,
  verifyRecordRetry,
} from "./records.js";
import { signInteraction, verifyInteractionSignature } from "./interaction-signature.js";
import { CONSULT_TIMEOUT_MS, type ConsultResult } from "../../contract/consult.js";
import {
  COMMAND_KINDS,
  type CommandEnvelope,
  type RunPlanProposal,
} from "../../contract/interaction.js";
import type { ChangeReceipt } from "../../contract/receipt.js";
import type { AuditStatus, RecordAppendRequest } from "../../contract/receipt.js";
import type { Intent } from "../../contract/intent.js";
import { createAskQuota } from "./quota.js";
import type { CockpitSnapshot } from "../../contract/cockpit.js";
import type { AskContext } from "../../contract/consult.js";
import type { SemanticBundle } from "../../contract/semantic.js";
import { loadSemanticCatalog } from "./semantic/catalog.js";
import { searchSemanticCatalog } from "./semantic/search.js";
import { toSemanticBundle } from "./semantic/to-prompt.js";
import { loadDynamicContext } from "./context/client.js";
import { proposeUiActions } from "./bot/ui-action.js";

/**
 * Cockpit 面板服务(ADR 0064 的两个服务之一;另一个是 `gateway/` 公网手面网关,**独立进程、不互相 import**)。
 * 分法是受众:本服务服务创始人的浏览器,`gateway` 服务任意机器上的手。
 *
 * API 契约见 brief §8:
 *   GET  /api/cockpit  → CockpitSnapshot(前端只读)
 *   POST /api/ask      → { answer, jumps, sources_used }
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

/**
 * `/api/ask` 的配额闸(`quota.ts`)。只有 ask 有配额,因为只有它花钱。
 * 限额由配置注入,闸本身不读配置 —— 这样它能被冒烟测试直接喂假时钟。
 */
const askQuota = createAskQuota(config.llm.quota);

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

/**
 * profile 执行器(ADR 0075)—— 把 typed dispatch 穿隧道交给私域。
 * 自动分诊只能产生只读咨询;infra-manager 只来自 founder 显式模式。
 *
 * 三件事只在这里做(ask.ts 保持可离线测试):
 *   ① **per-task 超时**覆盖 —— 私域预算 60~300s,而隔壁默认才 15s；
 *      不覆盖的话隧道先断,用户看到的是网络错误而不是“profile 还在想”
 *   ② **单飞锁** —— 私域也有一道,这里再加一道是为了**不白跑一趟隧道**
 *      (反正会被私域拒,不如就地返回)
 *   ③ 隧道未启用时直接说清楚,不让它表现成神秘失败
 */
const consultInflight = new Set<string>();

const runConsult: ConsultRunner = async (req) => {
  if (!tunnelEnabled(TUNNEL)) {
    return { ok: false, error: "hermes_failed", detail: "隧道未启用(未配 OC_BRAIN_URL)" };
  }
  if (consultInflight.has(req.profile)) {
    return { ok: false, error: "busy", detail: `${req.profile} 正在处理另一个请求` };
  }
  consultInflight.add(req.profile);
  try {
    const out = (await callTool(
      "profile_ask",
      { profile: req.profile, task: req.task, scope: req.scope ?? null, verbatim: req.verbatim ?? null },
      TUNNEL,
      CONSULT_TIMEOUT_MS[req.task],
    )) as ConsultResult;
    return out ?? { ok: false, error: "hermes_failed", detail: "空返回" };
  } catch (e) {
    if (e instanceof TunnelUnreachable) {
      return { ok: false, error: "timeout", detail: `隧道:${e.detail}` };
    }
    return { ok: false, error: "hermes_failed", detail: e instanceof Error ? e.message : String(e) };
  } finally {
    consultInflight.delete(req.profile);
  }
};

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

function localSemantic(
  principal: Principal,
  question: string,
  context?: AskContext,
): SemanticBundle {
  try {
    const catalog = loadSemanticCatalog(principal.kind);
    return toSemanticBundle(searchSemanticCatalog(catalog, question, context));
  } catch {
    return { catalog_revision: "", refs: [], prompt: "", unavailable: true };
  }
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

function cleanCommand(raw: unknown): CommandEnvelope | null {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return null;
  const source = raw as Record<string, unknown>;
  const kind = String(source.kind ?? "");
  if (!(COMMAND_KINDS as readonly string[]).includes(kind)) return null;
  if (source.route !== "intent" || source.requires_confirmation !== true) return null;
  const id = String(source.id ?? "");
  const utterance = String(source.utterance ?? "");
  if (!/^cmd-[a-zA-Z0-9-]{8,80}$/.test(id) || !utterance.trim()) return null;

  return {
    id,
    utterance: utterance.slice(0, config.llm.maxQuestionChars),
    kind: kind as CommandEnvelope["kind"],
    context: [],
    route: "intent",
    requires_confirmation: true,
  };
}

function cleanRunCommand(raw: unknown): CommandEnvelope | null {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) return null;
  const source = raw as Record<string, unknown>;
  if (source.kind !== "delegate" || source.route !== "run" || source.requires_confirmation !== true) return null;
  const id = String(source.id ?? "");
  const utterance = String(source.utterance ?? "");
  if (!/^cmd-[a-zA-Z0-9-]{8,80}$/.test(id) || !utterance.trim()) return null;
  return {
    id,
    utterance: utterance.slice(0, config.llm.maxQuestionChars),
    kind: "delegate",
    context: [],
    route: "run",
    requires_confirmation: true,
  };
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

  if (req.method === "POST" && path === "/api/ask") {
    const body = (await readBody(req)) as { q?: unknown; context?: unknown; mode?: unknown };
    const q = String(body.q ?? "").trim();
    if (!q) return send(res, 400, { error: "bad_request", detail: "缺少 q" });

    // 问题原样进 prompt,所以长度必须在**打模型之前**卡住,不能靠 body 大小上限兜。
    if (q.length > config.llm.maxQuestionChars) {
      return send(res, 400, {
        error: "question_too_long",
        detail: `问题最多 ${config.llm.maxQuestionChars} 字(收到 ${q.length});bot 是导航,不是长文输入框`,
      });
    }

    // 当前视野(常驻对话栏)。**不合法就整个丢掉,不报错** ——
    // 少一点上下文只是答得糙,而收下一个不受控的字符串是让攻击面多一条边:
    // 它会参与分诊(= 参与控制),与 verbatim「永不参与控制但可任意文本」正好相反。
    const ctx = acceptAskContext(body.context);
    const mode = acceptAskMode(body.mode);
    if (!mode) {
      return send(res, 400, {
        error: "bad_request",
        detail: "mode 只允许 auto | snapshot | project-review | team-consult | infra-manage",
      });
    }

    // 配额在打模型之前判 —— 闸开在花钱之前才叫闸。
    const verdict = askQuota.take(identityOf(req, token, principal));
    if (!verdict.ok) {
      return send(
        res,
        429,
        {
          error: "rate_limited",
          detail:
            verdict.scope === "global"
              ? "本机今日问答额度已用尽(账单闸);面板只读部分不受影响"
              : "问得太快了,稍等一下",
          retry_after_sec: verdict.retryAfterSec,
          fallback: { label: "直接去消息甲板", href: "/" },
        },
        { "retry-after": String(verdict.retryAfterSec) },
      );
    }

    const snap = scopeCockpit(await loadCockpit(), principal);
    const semantic = localSemantic(principal, q, ctx);
    const dynamic = await loadDynamicContext(principal, q, snap, ctx, TUNNEL);
    try {
      // ★ 配额已在上面扣过 —— 咨询路还会额外烧**私域** token,
      //   但它仍然只算**一次** ask:分诊选了哪条路不该影响用户的额度预期。
      if (principal.kind === "partner" && !["auto", "snapshot"].includes(mode)) {
        return send(res, 403, { error: "partner_scope", detail: "合作伙伴只可使用共享快照快答" });
      }
      const result = principal.kind === "partner"
        ? await ask(snap, q, undefined, ctx, "snapshot", semantic, dynamic)
        : await ask(snap, q, runConsult, ctx, mode, semantic, dynamic);
      const suggestions = proposeUiActions(q, principal);
      const enriched = suggestions.length ? { ...result, suggested_actions: suggestions } : result;
      if (principal.kind === "partner") return send(res, 200, enriched);
      if (mode === "infra-manage" && result.consulted?.profile === "infra-manager") cached = null;
      const audit = await appendAudit(answerRecord(`ask-${randomUUID()}`, enriched, snap.generated_at, ctx));
      return send(res, 200, { ...enriched, audit });
    } catch (e) {
      // §6:bot 失败要给兜底跳转,不是白屏
      return send(res, 502, {
        error: "llm_unavailable",
        detail: e instanceof Error ? e.message : String(e),
        fallback: { label: "直接去消息甲板", href: "/" },
      });
    }
  }

  if (principal.kind === "partner" && req.method === "POST") {
    return send(res, 403, { error: "partner_read_only", detail: "合作伙伴当前只可读取授权项目并使用快答" });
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

  if (req.method === "POST" && path === "/api/creation/step") {
    const checked = acceptCreationStepRequest(await readBody(req));
    if (!checked.ok) return send(res, 400, { error: "invalid_creation_request", detail: checked.reason });
    const request = checked.value;
    const message = typeof request.message === "string"
      ? request.message
      : typeof request.answer === "string" ? request.answer : "";
    if (message.length > config.llm.maxQuestionChars) {
      return send(res, 400, {
        error: "answer_too_long",
        detail: `创建回答最多 ${config.llm.maxQuestionChars} 字`,
      });
    }
    if (creationStepNeedsModel(request)) {
      const verdict = askQuota.take(identityOf(req, token, principal));
      if (!verdict.ok) {
        return send(res, 429, { error: "rate_limited", detail: "创建助手额度已用尽;没有写入任何对象" },
          { "retry-after": String(verdict.retryAfterSec) });
      }
    }
    try {
      const result = await compileCreationStep(await loadCockpit(), request);
      if (!result.ok) return send(res, 400, { error: "invalid_creation_draft", detail: result.reason });
      return send(res, 200, result.value);
    } catch (error) {
      return send(res, 502, {
        error: "creation_compiler_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/interaction/compile") {
    const body = (await readBody(req)) as { utterance?: unknown; context?: unknown };
    const utterance = String(body.utterance ?? "").trim();
    if (!utterance) return send(res, 400, { error: "bad_request", detail: "缺少 utterance" });
    if (utterance.length > config.llm.maxQuestionChars) {
      return send(res, 400, {
        error: "utterance_too_long",
        detail: `动作原话最多 ${config.llm.maxQuestionChars} 字(收到 ${utterance.length})`,
      });
    }

    const verdict = askQuota.take(identityOf(req, token, principal));
    if (!verdict.ok) {
      return send(
        res,
        429,
        { error: "rate_limited", detail: "动作编译额度已用尽;没有执行任何写入", retry_after_sec: verdict.retryAfterSec },
        { "retry-after": String(verdict.retryAfterSec) },
      );
    }

    try {
      const snapshot = await loadCockpit();
      const result = await compileInteraction(snapshot, utterance, acceptAskContext(body.context));
      if (result.type === "change_draft") {
        return send(res, 200, {
          ...result,
          confirmation_token: signInteraction(interactionSecret, result.command, result.proposal),
        });
      }
      return send(res, 200, result);
    } catch (error) {
      return send(res, 502, {
        error: "compiler_unavailable",
        detail: error instanceof Error ? error.message : String(error),
      });
    }
  }

  if (req.method === "POST" && path === "/api/interaction/confirm") {
    const body = (await readBody(req)) as { command?: unknown; proposal?: unknown; confirmation_token?: unknown };
    if (!verifyInteractionSignature(interactionSecret, body.confirmation_token, body.command, body.proposal)) {
      return send(res, 409, {
        error: "draft_mismatch",
        detail: "草案已改变或服务已重启;请重新生成预览后再确认",
      });
    }
    const command = cleanCommand(body.command);
    if (!command) return send(res, 400, { error: "bad_command", detail: "命令草案无效或已失去确认语义" });

    const checked = accept((body.proposal ?? {}) as Record<string, unknown>);
    if (!checked.ok) return send(res, 400, { error: "rejected", detail: checked.reason });

    try {
      const result = await applyCheckedIntent(checked.intent);
      const receipt: ChangeReceipt = {
        type: "change_receipt",
        command,
        intent_id: checked.intent.id,
        target: checked.intent.target,
        slug: checked.intent.slug ?? "",
        state: "applied",
        applied_at: new Date().toISOString(),
        proposal: toProposal(checked.intent),
        result,
        evidence: evidenceFor(checked.intent),
      };
      receipt.audit = await appendAudit(changeRecord(receipt));
      return send(res, 200, receipt);
    } catch (error) {
      if (error instanceof TunnelUnreachable) {
        return send(res, 503, { error: "brain_unreachable", detail: error.detail });
      }
      return send(res, 422, { error: "rejected_by_brain", detail: (error as Error).message });
    }
  }

  if (req.method === "POST" && path === "/api/run/compile") {
    const body = (await readBody(req)) as { utterance?: unknown; context?: unknown };
    const utterance = String(body.utterance ?? "").trim();
    if (!utterance) return send(res, 400, { error: "bad_request", detail: "缺少 utterance" });
    if (utterance.length > config.llm.maxQuestionChars) {
      return send(res, 400, { error: "utterance_too_long", detail: `任务原话最多 ${config.llm.maxQuestionChars} 字` });
    }
    const verdict = askQuota.take(identityOf(req, token, principal));
    if (!verdict.ok) {
      return send(res, 429, { error: "rate_limited", detail: "任务编译额度已用尽;没有创建任何卡" },
        { "retry-after": String(verdict.retryAfterSec) });
    }
    try {
      const snapshot = await loadCockpit();
      const result = await compileRun(snapshot, utterance, acceptAskContext(body.context));
      if (result.type === "run_draft") {
        return send(res, 200, {
          ...result,
          confirmation_token: signInteraction(interactionSecret, result.command, result.plan),
        });
      }
      return send(res, 200, result);
    } catch (error) {
      return send(res, 502, { error: "compiler_unavailable", detail: error instanceof Error ? error.message : String(error) });
    }
  }

  if (req.method === "POST" && path === "/api/run/confirm") {
    const body = (await readBody(req)) as { command?: unknown; plan?: unknown; confirmation_token?: unknown };
    if (!verifyInteractionSignature(interactionSecret, body.confirmation_token, body.command, body.plan)) {
      return send(res, 409, { error: "draft_mismatch", detail: "任务草案已改变或服务已重启;请重新生成" });
    }
    const command = cleanRunCommand(body.command);
    if (!command) return send(res, 400, { error: "bad_command", detail: "任务草案无效或已失去确认语义" });
    const snapshot = await loadCockpit();
    const planError = validateRunPlan(snapshot, { type: "run", ...(body.plan as Record<string, unknown>) });
    if (planError) return send(res, 400, { error: "rejected", detail: planError });
    const plan = body.plan as RunPlanProposal;
    try {
      const call = runToolCall(plan);
      const out = await callTool(call.tool, call.args, TUNNEL);
      const parsed = runReceiptFromResult(command, plan, out);
      if (!parsed.ok) return send(res, 422, { error: "rejected_by_brain", detail: parsed.reason });
      parsed.receipt.audit = await appendAudit(runRecord(parsed.receipt));
      cached = null;
      return send(res, 200, parsed.receipt);
    } catch (error) {
      if (error instanceof TunnelUnreachable) return send(res, 503, { error: "brain_unreachable", detail: error.detail });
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
