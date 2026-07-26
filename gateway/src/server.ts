import { createServer, type IncomingMessage, type ServerResponse } from "node:http";
import { config } from "./config.js";
import { handIdentity, proxy } from "./proxy.js";
import { isDev, tokenFrom, verify } from "../../shared/admission.js";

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

const ADMISSION = { brainUrl: config.brainUrl, accessTokens: config.accessTokens };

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
  if (!(await verify(token, ADMISSION))) {
    // 不回"为什么不过"—— 免得成了 token 探测的 oracle
    return deny(res, 401, "unauthorized");
  }

  await proxy(req, res, upstreamPath, handIdentity(token, config), config);
}

const server = createServer((req, res) => {
  handle(req, res).catch(() => {
    if (!res.headersSent) deny(res, 500, "internal error");
    else res.end();
  });
});

server.listen(config.port, config.host, () => {
  const mode = isDev(ADMISSION) ? "DEV(未设准入,勿用于公网)" : "准入已启用";
  console.log(`oc-cockpit gateway on http://${config.host}:${config.port} → ${config.brainUrl}  [${mode}]`);
});
