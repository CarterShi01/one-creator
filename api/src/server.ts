import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { createHash } from "node:crypto";
import { config, isDev } from "./config.js";
import { tokenFrom, verify } from "../../shared/admission.js";
import { pullBrain, readPending, readSnapshot, submitIntent } from "./bus.js";
import { project } from "./project.js";
import { accept } from "./intents.js";
import { ask } from "./ask.js";
import { createAskQuota } from "./quota.js";
import type { CockpitSnapshot } from "../../contract/cockpit.js";

/**
 * Cockpit 面板服务(ADR 0064 的两个服务之一;另一个是 team 资源服务,**独立进程、不互相 import**)。
 *
 * API 契约见 brief §8:
 *   GET  /api/cockpit  → CockpitSnapshot(前端只读)
 *   POST /api/ask      → { answer, jumps, sources_used }
 *   POST /api/intent   → { id, state:"submitted" }(team/memory 写意图,非直写真相)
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

/**
 * 配额的分桶身份。**只用 token 的 hash,不留明文** —— 与 `shared/admission.ts` 同一条纪律:
 * 这台机上任何地方都不该出现可用的明文凭据。
 *
 * 无 token 时(= 开发模式)退回连接地址。生产上必配准入,所以走的一定是 token 分支;
 * 这点很重要:公网部署在 nginx 后面,`remoteAddress` 恒为 127.0.0.1,拿它分桶等于不分桶。
 */
function identityOf(req: IncomingMessage, token: string | null): string {
  if (token) return `k:${createHash("sha256").update(token, "utf8").digest("hex").slice(0, 16)}`;
  return `a:${req.socket.remoteAddress ?? "unknown"}`;
}

async function loadCockpit(force = false): Promise<CockpitSnapshot> {
  if (!force && cached && Date.now() - cached.at < SNAPSHOT_TTL_MS) return cached.snap;

  await pullBrain();
  const [raw, queue] = await Promise.all([readSnapshot(), readPending()]);
  const snap = project(raw, queue.pending);
  cached = { snap, at: Date.now() };
  return snap;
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

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const url = new URL(req.url ?? "/", `http://${req.headers.host ?? "localhost"}`);
  const path = url.pathname;

  if (path === "/api/health") return send(res, 200, { ok: true, dev: isDev() });

  // 应用层准入(ADR 0064/0066):替代 tailnet 的网络层准入
  const token = tokenFrom(req.headers);
  if (!(await verify(token, config))) {
    return send(res, 401, { error: "unauthorized", detail: "缺少或无效的准入 token" });
  }

  if (req.method === "GET" && path === "/api/cockpit") {
    const snap = await loadCockpit(url.searchParams.get("refresh") === "1");
    return send(res, 200, snap);
  }

  if (req.method === "POST" && path === "/api/ask") {
    const body = (await readBody(req)) as { q?: unknown };
    const q = String(body.q ?? "").trim();
    if (!q) return send(res, 400, { error: "bad_request", detail: "缺少 q" });

    // 问题原样进 prompt,所以长度必须在**打模型之前**卡住,不能靠 body 大小上限兜。
    if (q.length > config.llm.maxQuestionChars) {
      return send(res, 400, {
        error: "question_too_long",
        detail: `问题最多 ${config.llm.maxQuestionChars} 字(收到 ${q.length});bot 是导航,不是长文输入框`,
      });
    }

    // 配额在打模型之前判 —— 闸开在花钱之前才叫闸。
    const verdict = askQuota.take(identityOf(req, token));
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

    const snap = await loadCockpit();
    try {
      return send(res, 200, await ask(snap, q));
    } catch (e) {
      // §6:bot 失败要给兜底跳转,不是白屏
      return send(res, 502, {
        error: "llm_unavailable",
        detail: e instanceof Error ? e.message : String(e),
        fallback: { label: "直接去消息甲板", href: "/" },
      });
    }
  }

  if (req.method === "POST" && path === "/api/intent") {
    const checked = accept((await readBody(req)) as Record<string, unknown>);
    if (!checked.ok) return send(res, 400, { error: "rejected", detail: checked.reason });

    await submitIntent(checked.intent);
    cached = null; // 让下一次 GET 带上新意图
    return send(res, 202, { id: checked.intent.id, state: "submitted" });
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

server.listen(config.port, () => {
  console.log(`oc-cockpit api :${config.port} · bus=${config.busDir}${isDev() ? " · 开发模式(未设准入)" : ""}`);
});
