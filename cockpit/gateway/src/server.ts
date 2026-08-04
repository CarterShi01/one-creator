import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { config } from "./config.js";
import { identityOf, proxy } from "./proxy.js";
import { isDev, resolve, tokenFrom } from "../../shared/admission.js";

/**
 * gateway — 公网手面网关(ADR 0072)。
 *
 * 它是**唯一**一个被允许经隧道触碰私域核心机的进程。整台网关机进 tailnet 的粒度太粗,
 * 故部署上 `tailscaled` 以 userspace-networking 跑在本进程的容器内 —— 宿主被入侵
 * ≠ 拿到 tailnet 访问(ADR 0072 §三 2)。
 *
 * 路由(全部纯转发,零业务逻辑):
 *   POST /mcp          → <brain>/mcp            手面 MCP(含 SSE 流)
 *   GET  /cockpit/*    → <brain>/cockpit/*      人面数据(api/ 用)
 *   GET  /bundle/*·/oc → <brain>/bundle/*·/oc   装备分发(ADR 0055;team-service 由此退役)
 *   GET  /health       → 本机探活,免准入
 *
 * 准入复用 `shared/admission.ts` —— 与面板服务同一把锁(ADR 0064:锁分叉,消毒边界就糊了)。
 */

/**
 * ★ `guardedElsewhere` 恒为 true(除非显式 DEV_OPEN)—— 因为**大脑的 `/admission` 清单本身就是一把锁**。
 *
 * 不这么写的话,`isDev()` 会因为"本地没配明文 token"而退回全放行。而本服务默认绑 0.0.0.0、
 * 背后是私域大脑的全量读写 —— 2026-07-26 实测过后果:匿名无 token 即可读全量快照、
 * 列 26 个工具、并成功写入真相源。**少配一个环境变量 = 公网匿名可写真相源**,这种默认不能存在。
 * 回归断言见 `smoke.ts` 末尾四条。
 */
const ADMISSION = {
  brainUrl: config.brainUrl,
  accessTokens: config.accessTokens,
  guardedElsewhere: !config.devOpen,
};

/** 上游白名单:只有这些前缀能被转发,杜绝把网关变成任意 SSRF 跳板。 */
const ALLOW = ["/mcp", "/cockpit/", "/bundle/", "/oc"];

function upstreamPathOf(rawPath: string): string | null {
  // 只取 path + query,丢掉任何 scheme/host 形态的输入(防 `http://evil` 这类绝对 URL)
  if (!rawPath.startsWith("/")) return null;
  if (rawPath.includes("..")) return null;
  const bare = rawPath.split("?", 1)[0]!;
  return ALLOW.some((p) => (p.endsWith("/") ? bare.startsWith(p) : bare === p)) ? rawPath : null;
}

function deny(res: ServerResponse, code: number, error: string): void {
  res.writeHead(code, { "content-type": "application/json" });
  res.end(JSON.stringify({ error }));
}

async function handle(req: IncomingMessage, res: ServerResponse): Promise<void> {
  const path = req.url ?? "/";

  if (path.split("?", 1)[0] === "/health") {
    res.writeHead(200, { "content-type": "text/plain" });
    res.end("ok\n");
    return;
  }

  const upstreamPath = upstreamPathOf(path);
  if (!upstreamPath) return deny(res, 404, "not found");

  const token = tokenFrom(req.headers);
  const identity = await resolve(token, ADMISSION);
  if (identity === null) {
    // 不回"为什么不过"—— 免得成了 token 探测的 oracle
    return deny(res, 401, "unauthorized");
  }

  await proxy(req, res, upstreamPath, identityOf(token, config, identity), config);
}

const server = createServer((req, res) => {
  handle(req, res).catch(() => {
    if (!res.headersSent) deny(res, 500, "internal error");
    else res.end();
  });
});

server.listen(config.port, config.host, () => {
  const mode = isDev(ADMISSION) ? "⚠ 全开" : "准入已启用";
  console.log(`oc-cockpit gateway on http://${config.host}:${config.port} → ${config.brainUrl}  [${mode}]`);
  if (isDev(ADMISSION)) {
    console.log("");
    console.log("!!! OC_GATEWAY_DEV_OPEN=1 —— 准入已关闭(本机调试专用)");
    console.log("!!! 任何能访问到这个端口的人都能**读写你的私域大脑**。公网部署必须拿掉。");
    console.log("");
  }
});
