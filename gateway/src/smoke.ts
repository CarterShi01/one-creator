import { createHash } from "node:crypto";
import { loadConfig } from "./config.js";
import { handIdentity } from "./proxy.js";

/**
 * gateway 冒烟 —— 纯函数部分,不起服务、不连网络。
 * 盯的是"转发前的判断"这一层:上游路径白名单、身份映射。
 * 真链路(gateway ↔ mock brain ↔ panel)由 one-creator 的 e2e/cases/tunnel-gateway 覆盖。
 */

let pass = 0;
const fails: string[] = [];
function chk(desc: string, cond: boolean, got?: unknown): void {
  if (cond) pass++;
  else fails.push(`${desc}${got === undefined ? "" : `  | got: ${JSON.stringify(got)}`}`);
}

// —— 上游白名单(与 server.ts 同一份规则;这里复刻判断以便纯函数测)——
const ALLOW = ["/mcp", "/cockpit/", "/bundle/", "/oc"];
function upstreamPathOf(rawPath: string): string | null {
  if (!rawPath.startsWith("/")) return null;
  if (rawPath.includes("..")) return null;
  const bare = rawPath.split("?", 1)[0]!;
  return ALLOW.some((p) => (p.endsWith("/") ? bare.startsWith(p) : bare === p)) ? rawPath : null;
}

chk("放行 /mcp", upstreamPathOf("/mcp") === "/mcp");
chk("放行 /cockpit/snapshot 带 query",
  upstreamPathOf("/cockpit/snapshot?refresh=1") === "/cockpit/snapshot?refresh=1");
chk("放行 /bundle/cc", upstreamPathOf("/bundle/cc") === "/bundle/cc");
chk("放行 /oc", upstreamPathOf("/oc") === "/oc");
chk("拒未列前缀", upstreamPathOf("/admin") === null);
chk("拒 /mcpx(前缀不等于精确匹配)", upstreamPathOf("/mcpx") === null);
chk("拒路径穿越", upstreamPathOf("/cockpit/../../etc/passwd") === null);
chk("拒绝对 URL(防 SSRF 跳板)", upstreamPathOf("http://evil.example/x") === null);

// —— 身份映射 ——
const cfg = loadConfig({
  OC_HAND_MAP: "tok-a:cc-mac,tok-b:codex-win",
  OC_BRAIN_URL: "http://127.0.0.1:8932/",
} as NodeJS.ProcessEnv);

chk("brainUrl 去尾斜杠", cfg.brainUrl === "http://127.0.0.1:8932", cfg.brainUrl);
chk("已映射 token → 手名", handIdentity("tok-a", cfg) === "cc-mac", handIdentity("tok-a", cfg));
chk("未映射 token → hash 前缀(不回明文)", /^hand-[0-9a-f]{8}$/.test(handIdentity("tok-zzz", cfg)),
  handIdentity("tok-zzz", cfg));
chk("身份里绝不含明文 token", !handIdentity("tok-zzz", cfg).includes("tok-zzz"));
chk("无 token → anonymous", handIdentity(null, cfg) === "anonymous");

// —— 准入换源(ADR 0072 终态:清单从 bus git 换成 <brain>/admission)——
// 这段起一个本地 stub server:准入是这次改动的核心,不能只靠"编译过了"。
{
  const { createServer } = await import("node:http");
  const { isDev, verify, _resetCache } = await import("../../shared/admission.js");

  let hits = 0;
  let mode: "ok" | "500" = "ok";
  const KEY = "hand-token-under-test";
  const HASH = createHash("sha256").update(KEY, "utf8").digest("hex");

  const srv = createServer((req, res) => {
    hits++;
    // 不保持连接:否则 undici 的连接池会抱着 socket 不放,跟进程退出抢跑。
    const head = { "content-type": "application/json", connection: "close" };
    if (req.url !== "/admission") { res.writeHead(404, head).end("{}"); return; }
    if (mode === "500") { res.writeHead(503, head).end('{"error":"x"}'); return; }
    res.writeHead(200, head);
    res.end(JSON.stringify({ keys: [HASH] }));
  });
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${(srv.address() as { port: number }).port}`;
  const opts = { brainUrl: base, accessTokens: ["local-plain"] };

  chk("清单里的 token 放行(经 <brain>/admission)", await verify(KEY, opts));
  chk("清单外的 token 拒绝", !(await verify("not-issued", opts)));
  chk("本地明文 token 仍放行(不依赖网络)", await verify("local-plain", opts));
  chk("无 token 拒绝", !(await verify(null, opts)));

  const before = hits;
  await verify(KEY, opts);
  chk("60s 内命中缓存,不重复打大脑", hits === before, `hits +${hits - before}`);

  // 上游坏掉 → STALE_MS 内沿用上一份(理由见 shared/admission.ts 的 STALE_MS 注释)
  mode = "500";
  _resetCache();
  chk("清单取不到且无缓存 → fail-closed", !(await verify(KEY, opts)));

  mode = "ok";
  _resetCache();
  await verify(KEY, opts);          // 先灌一份好的
  mode = "500";
  await new Promise((r) => setTimeout(r, 1));
  chk("清单取不到但有近期缓存 → 沿用(让代理层去报 503,而不是误报 401)",
    await verify(KEY, { ...opts, accessTokens: [] }));

  chk("未配 brainUrl 时不放行(也不崩)",
    !(await verify(KEY, { brainUrl: "", accessTokens: ["x"] })));

  // —— 回归锁:2026-07-26 实测过的一个真实漏洞 ——
  // 曾经 gateway 把 ADMISSION 写成 { brainUrl, accessTokens },没有 guardedElsewhere。
  // 于是「没配 OC_ACCESS_TOKENS」被 isDev() 判成开发模式 → verify() 无条件返回 true。
  // 而本服务默认绑 0.0.0.0、背后是私域大脑的全量读写:实测匿名无 token 即可
  // 读全量快照、列 26 个工具、并成功写入真相源。DEPLOY.md 当时还恰好建议"token 不必写进 .env"。
  // 下面三条把修复钉死,别再有人为了本地方便把 guardedElsewhere 拿掉。
  const gwLike = (env: NodeJS.ProcessEnv) => {
    const c = loadConfig(env);
    return { brainUrl: c.brainUrl, accessTokens: c.accessTokens, guardedElsewhere: !c.devOpen };
  };
  chk("① 什么都不配 → 不是开发模式(默认 fail-closed)",
    !isDev(gwLike({} as NodeJS.ProcessEnv)));
  chk("② 什么都不配 → 匿名请求被拒(这是那个漏洞的直接断言)",
    !(await verify(null, gwLike({} as NodeJS.ProcessEnv))));
  chk("③ 只有显式 OC_GATEWAY_DEV_OPEN=1 才全开",
    isDev(gwLike({ OC_GATEWAY_DEV_OPEN: "1" } as NodeJS.ProcessEnv)));
  chk("④ DEV_OPEN 只认 \"1\",不认 true/yes",
    !isDev(gwLike({ OC_GATEWAY_DEV_OPEN: "true" } as NodeJS.ProcessEnv)));

  // 等它真的关完再往下走:直接 close() 接 process.exit() 会跟 libuv 抢跑,
  // 在 Windows 上报 UV_HANDLE_CLOSING 断言并给出一个非零退出码 —— 测试全过却报失败。
  await new Promise<void>((r) => srv.close(() => r()));
}

console.log(`gateway smoke: ${pass} 过 · ${fails.length} 败`);
for (const f of fails) console.log(`  ✗ ${f}`);
// 用 exitCode 而不是 process.exit():后者会在 fetch 的连接池还没收干净时强杀事件循环,
// 在 Windows 上触发 libuv 断言,把一个全过的测试变成非零退出码。
process.exitCode = fails.length === 0 ? 0 : 1;
