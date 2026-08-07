import { createHash } from "node:crypto";
import type { IncomingMessage, ServerResponse } from "node:http";
import type { GatewayConfig } from "./config.js";

/**
 * 反向代理核心 —— 把请求原样转给隧道另一端的私域 brain-mcp。
 *
 * **零业务逻辑**是本模块的硬约束(ADR 0072):不解析 payload、不做投影、不落盘、
 * 不缓存正文。公网机上不该出现私域数据的持久副本 —— 那正是隧道方案比 bus 方案
 * 更安全的地方(攻陷只能拿到当时穿过去的,且每次都在私域留审计)。
 *
 * 只加两件事:
 *  · `X-OC-Face: public`  标记这条来自公网面(私域审计据此区分,本地调用不记)
 *  · `X-OC-Hand: <name>`  透传**手的身份**,而非以网关身份调用
 *    → 私域按既有 kernel/boundary/persona.py 决策,功能对等不打折,且审计能追到具体哪只手
 */

/** 逐跳头(hop-by-hop)不能转发 —— 转了会破坏连接语义。 */
const HOP_BY_HOP = new Set([
  "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
  "te", "trailer", "transfer-encoding", "upgrade", "host", "content-length",
]);

/** 客户端凭据绝不转给上游:私域不认它,带过去只是徒增泄漏面。
 *  `x-oc-*` 一律剔掉后重新注入 —— 这**四个**头是**网关的断言**,不允许请求方伪造。
 *
 *  ★ `x-oc-principal`(实施计划 W1)是这条纪律里代价最高的一个:漏了它,
 *    任何人加一行 `X-OC-Principal: <别人>` 就能以别人的身份读写私域。
 *    回归断言在 `smoke.ts` 末尾 —— 不过不许部署。 */
const STRIP = new Set([
  "authorization", "cookie",
  "x-oc-face", "x-oc-hand", "x-oc-public-base", "x-oc-principal",
]);

/** 网关解析出的调用者身份。`user` 为空 = legacy key / 部署级 token,准入过但无归属。 */
export interface GatewayIdentity {
  hand: string;
  user: string;
}

/**
 * token → 身份(实施计划 W1)。
 *
 * ★ 与旧版 `handIdentity(token, cfg): string` 的差别:身份的真相源从**公网机的 env**
 *   (`OC_HAND_MAP`)搬到了**私域的准入清单**。旧写法让公网机自己决定"这把 token 叫什么名字",
 *   而公网机是暴露面 —— 它不该是任何身份的权威。现在它只是转述私域说的话。
 *
 * `OC_HAND_MAP` 仍作为**显示名**的回落(私域没给 label 时),但**不再产生 user**。
 */
export function identityOf(
  token: string | null,
  cfg: GatewayConfig,
  resolved?: { user: string; engine: string } | null,
): GatewayIdentity {
  if (!token) return { hand: "anonymous", user: "" };
  const user = resolved?.user ?? "";
  const mapped = cfg.handMap.get(token);
  const hand = mapped
    ?? (user ? `${user}-hand` : "hand-" + createHash("sha256").update(token, "utf8").digest("hex").slice(0, 8));
  return { hand, user };
}

function outboundHeaders(req: IncomingMessage, identity: GatewayIdentity, publicBase: string): Headers {
  const h = new Headers();
  for (const [k, v] of Object.entries(req.headers)) {
    const key = k.toLowerCase();
    if (HOP_BY_HOP.has(key) || STRIP.has(key) || v === undefined) continue;
    h.set(key, Array.isArray(v) ? v.join(", ") : String(v));
  }
  h.set("x-oc-face", "public");
  h.set("x-oc-hand", identity.hand);
  // 只在真有身份时才发 —— 发一个空的 `x-oc-principal` 与不发是两回事:
  // 私域的形状闸会把空串判成匿名(结果一样),但审计行里"声称了一个空身份"
  // 与"没声称"读起来完全不同,而审计是用来对账的。
  if (identity.user) h.set("x-oc-principal", identity.user);
  // 告诉大脑“对外你叫什么”—— `/oc` 据此烙出公网可达的安装脚本。
  // 值来自网关自己的配置,不来自请求 —— 不可伪造。
  if (publicBase) h.set("x-oc-public-base", publicBase);
  return h;
}

async function readBody(req: IncomingMessage): Promise<Buffer | undefined> {
  if (req.method === "GET" || req.method === "HEAD") return undefined;
  const chunks: Buffer[] = [];
  for await (const c of req) chunks.push(c as Buffer);
  return Buffer.concat(chunks);
}

/**
 * 转发一个请求到上游,并把响应**流式**回写。
 *
 * ★ SSE:MCP streamable-HTTP 会以 `text/event-stream` 推流。这里用 `body.getReader()`
 *   逐块回写而不是 `await res.text()` —— 后者会一直等到流结束,长连接直接挂死。
 *   这是本模块唯一有实质难度的地方(计划里标为风险 ①)。
 */
export async function proxy(
  req: IncomingMessage,
  res: ServerResponse,
  upstreamPath: string,
  identity: GatewayIdentity,
  cfg: GatewayConfig,
): Promise<void> {
  const url = cfg.brainUrl + upstreamPath;
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), cfg.timeoutMs);
  // 客户端断开 → 一并掐上游,别把私域的连接漏在那儿
  res.on("close", () => ac.abort());

  let upstream: Response;
  try {
    const body = await readBody(req);
    upstream = await fetch(url, {
      method: req.method ?? "GET",
      headers: outboundHeaders(req, identity, cfg.publicBase),
      body,
      signal: ac.signal,
    });
  } catch (e) {
    clearTimeout(timer);
    // ★ 私域不可达是 ADR 0072 明写接受的代价 —— 要给**明确的 503**,
    //   不能 500、更不能把上游地址/栈漏给公网调用方。
    if (!res.headersSent) {
      res.writeHead(503, { "content-type": "application/json" });
      res.end(JSON.stringify({
        error: "brain unreachable",
        detail: (e as Error)?.name === "AbortError" ? "timeout" : "connect failed",
      }));
    }
    return;
  }
  clearTimeout(timer);

  const outHeaders: Record<string, string> = {};
  upstream.headers.forEach((v, k) => {
    if (!HOP_BY_HOP.has(k.toLowerCase())) outHeaders[k] = v;
  });
  res.writeHead(upstream.status, outHeaders);

  if (!upstream.body) {
    res.end();
    return;
  }
  const reader = upstream.body.getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      if (!res.write(Buffer.from(value))) {
        await new Promise((r) => res.once("drain", r));   // 背压:别把内存吃爆
      }
    }
  } catch {
    // 流中断(客户端走了 / 上游断了)—— 不再写头,直接收尾
  } finally {
    res.end();
  }
}
