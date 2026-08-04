import { createHash } from "node:crypto";
import { loadConfig } from "./config.js";
import { identityOf } from "./proxy.js";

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
chk("已映射 token → 手名", identityOf("tok-a", cfg).hand === "cc-mac", identityOf("tok-a", cfg));
chk("未映射 token → hash 前缀(不回明文)", /^hand-[0-9a-f]{8}$/.test(identityOf("tok-zzz", cfg).hand),
  identityOf("tok-zzz", cfg));
chk("身份里绝不含明文 token", !identityOf("tok-zzz", cfg).hand.includes("tok-zzz"));
chk("无 token → anonymous", identityOf(null, cfg).hand === "anonymous");

// —— 用户维度(实施计划 W1)——
chk("私域解析出 user → 带进身份",
  identityOf("tok-x", cfg, { user: "carter", engine: "cc" }).user === "carter");
chk("私域没给 user(legacy key)→ user 为空,**不猜、不兜底成创始人**",
  identityOf("tok-x", cfg, { user: "", engine: "" }).user === "");
chk("完全没解析结果 → user 为空", identityOf("tok-x", cfg).user === "");
chk("无 token → user 为空", identityOf(null, cfg).user === "");
chk("有 user 时手名由 user 派生(可读,且仍不含明文 token)",
  identityOf("tok-x", cfg, { user: "carter", engine: "cc" }).hand === "carter-hand");
chk("OC_HAND_MAP 仍能覆盖显示名,但覆盖不了 user",
  identityOf("tok-a", cfg, { user: "carter", engine: "cc" }).hand === "cc-mac"
  && identityOf("tok-a", cfg, { user: "carter", engine: "cc" }).user === "carter");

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

  // —— 双形状清单(实施计划 W1)——
  // 公网网关与私域大脑**不会同时发版**。只认新形状 → 大脑没升的那段时间全员 401。
  const { _parseAdmission } = await import("../../shared/admission.js");
  const legacyDoc = { keys: [HASH] };
  const newDoc = { keys: [HASH], principals: [{ h: HASH, u: "carter", e: "cc" }] };
  chk("旧形状清单仍能解析(老大脑 + 新网关)", _parseAdmission(legacyDoc).get(HASH)?.user === "");
  chk("新形状清单带出 user", _parseAdmission(newDoc).get(HASH)?.user === "carter");
  chk("新形状优先于旧形状(同一把 key 不会两种身份)",
    _parseAdmission(newDoc).size === 1 && _parseAdmission(newDoc).get(HASH)?.engine === "cc");
  chk("非 hex 的 hash 被丢掉(它要进 Buffer.from(h,'hex'),松一格 sameHash 的长度比较就失效)",
    _parseAdmission({ keys: ["zzz", "AABB"], principals: [{ h: "nope", u: "x" }] }).size === 0);
  chk("垃圾文档 → 空表(fail-closed,不放行)", _parseAdmission(null).size === 0
    && _parseAdmission({ principals: "not-an-array" }).size === 0);

  // 等它真的关完再往下走:直接 close() 接 process.exit() 会跟 libuv 抢跑,
  // 在 Windows 上报 UV_HANDLE_CLOSING 断言并给出一个非零退出码 —— 测试全过却报失败。
  await new Promise<void>((r) => srv.close(() => r()));
}

// ─────────────────────────────────────────────────────────────────────────────
// ★★ 实施计划 W1 的**头号回归**:伪造的 `X-OC-Principal` 必须被剥掉。
//
// 这是整条身份链唯一的致命面 —— 漏了它,任何人加一行头就能以别人的身份读写私域。
// 故这里不测 STRIP 集合的内容(那是白盒、会随重构失真),而是**跑一次真实转发**,
// 断言上游实际收到了什么。上游收到什么才是唯一要紧的事实。
// ─────────────────────────────────────────────────────────────────────────────
{
  const { createServer } = await import("node:http");
  const { proxy } = await import("./proxy.js");

  let received: Record<string, string> = {};
  const upstream = createServer((req, res) => {
    received = Object.fromEntries(
      Object.entries(req.headers).map(([k, v]) => [k, Array.isArray(v) ? v.join(",") : String(v)]),
    );
    res.writeHead(200, { "content-type": "application/json", connection: "close" });
    res.end("{}");
  });
  await new Promise<void>((r) => upstream.listen(0, "127.0.0.1", r));
  const upstreamPort = (upstream.address() as { port: number }).port;

  const gwCfg = loadConfig({
    OC_BRAIN_URL: `http://127.0.0.1:${upstreamPort}`,
    OC_GATEWAY_PUBLIC_URL: "https://mcp.example.test",
  } as NodeJS.ProcessEnv);

  const gw = createServer((req, res) => {
    void proxy(req, res, "/mcp", { hand: "carter-hand", user: "carter" }, gwCfg);
  });
  await new Promise<void>((r) => gw.listen(0, "127.0.0.1", r));
  const gwPort = (gw.address() as { port: number }).port;

  await fetch(`http://127.0.0.1:${gwPort}/mcp`, {
    method: "POST",
    headers: {
      // ↓↓ 全是攻击者可控的伪造 ↓↓
      "x-oc-principal": "victim",
      "x-oc-hand": "somebody-elses-hand",
      "x-oc-face": "private",
      "x-oc-public-base": "https://evil.example",
      authorization: "Bearer should-not-reach-brain",
      cookie: "oc_session=should-not-reach-brain",
      connection: "close",
    },
    body: "{}",
  });

  chk("★ 伪造的 x-oc-principal 被剥掉,上游只见网关注入的那个",
    received["x-oc-principal"] === "carter", received["x-oc-principal"]);
  chk("★ 伪造的 x-oc-hand 被剥掉", received["x-oc-hand"] === "carter-hand", received["x-oc-hand"]);
  chk("★ 伪造的 x-oc-face 被剥掉", received["x-oc-face"] === "public", received["x-oc-face"]);
  chk("★ 伪造的 x-oc-public-base 被剥掉(否则能让大脑烙出指向别处的装机脚本)",
    received["x-oc-public-base"] === "https://mcp.example.test", received["x-oc-public-base"]);
  chk("★ 客户端 Authorization 不转给私域", received["authorization"] === undefined);
  chk("★ 客户端 Cookie 不转给私域", received["cookie"] === undefined);

  // 匿名(无身份)时:**不发** principal 头,而不是发一个空串。
  // 审计行里"声称了一个空身份"与"没声称"读起来完全不同,而审计是用来对账的。
  const gw2 = createServer((req, res) => {
    void proxy(req, res, "/mcp", { hand: "anonymous", user: "" }, gwCfg);
  });
  await new Promise<void>((r) => gw2.listen(0, "127.0.0.1", r));
  const gw2Port = (gw2.address() as { port: number }).port;
  await fetch(`http://127.0.0.1:${gw2Port}/mcp`, {
    method: "POST",
    headers: { "x-oc-principal": "victim", connection: "close" },
    body: "{}",
  });
  chk("★ 无身份时不发 principal 头(伪造的也已被剥掉)",
    received["x-oc-principal"] === undefined, received["x-oc-principal"]);

  await new Promise<void>((r) => gw2.close(() => r()));
  await new Promise<void>((r) => gw.close(() => r()));
  await new Promise<void>((r) => upstream.close(() => r()));
}

console.log(`gateway smoke: ${pass} 过 · ${fails.length} 败`);
for (const f of fails) console.log(`  ✗ ${f}`);
// 用 exitCode 而不是 process.exit():后者会在 fetch 的连接池还没收干净时强杀事件循环,
// 在 Windows 上触发 libuv 断言,把一个全过的测试变成非零退出码。
process.exitCode = fails.length === 0 ? 0 : 1;
