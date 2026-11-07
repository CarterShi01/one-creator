import { createHash } from "node:crypto";
import { identityOf } from "./proxy.js";

// The production module constructs its process config at import time and must
// fail closed without an upstream. The smoke imports it only after installing
// an explicit inert fixture, so the test itself never relies on a localhost
// fallback.
process.env.OC_APP_BASE_URL = "http://oc-app.invalid:8932";
const { loadConfig } = await import("./config.js");

/**
 * Gateway smoke coverage — pure-function parts only, no service started, no
 * network. Focused on the pre-forward decision layer: the upstream path
 * allowlist and identity mapping. The real path (gateway to mock upstream to
 * panel) is covered by a separate e2e suite.
 */

let pass = 0;
const fails: string[] = [];
function chk(desc: string, cond: boolean, got?: unknown): void {
  if (cond) pass++;
  else fails.push(`${desc}${got === undefined ? "" : `  | got: ${JSON.stringify(got)}`}`);
}

// the server's own upstream rule over the generated public surface
const { publicPathOf } = await import("./surface.js");
function upstreamPathOf(rawPath: string): string | null {
  return publicPathOf(rawPath) ? rawPath : null;
}
function authOf(rawPath: string): string | null {
  return publicPathOf(rawPath)?.auth ?? null;
}

chk("放行 /mcp", upstreamPathOf("/mcp") === "/mcp");
chk("放行 OAuth 授权服务器发现",
  authOf("/.well-known/oauth-authorization-server") === "anonymous");
chk("放行 OAuth 动态客户端注册", authOf("/oauth/register") === "anonymous");
chk("放行 OAuth 浏览器授权", authOf("/oauth/authorize") === "anonymous");
chk("拒绝已退役的 /cockpit/snapshot",
  upstreamPathOf("/cockpit/snapshot?refresh=1") === null);
chk("放行 /bundle/cc", upstreamPathOf("/bundle/cc") === "/bundle/cc");
chk("放行 /oc", upstreamPathOf("/oc") === "/oc");
chk("放行 Windows 原生 launcher", upstreamPathOf("/oc.ps1") === "/oc.ps1");
chk("放行 Windows Codex launcher", upstreamPathOf("/oc-codex.ps1") === "/oc-codex.ps1");
chk("放行 Windows 通用 MCP launcher", upstreamPathOf("/oc-mcp.ps1") === "/oc-mcp.ps1");
chk("放行 Agent 可读的 /setup", upstreamPathOf("/setup") === "/setup");
chk("放行浏览器 setup 跳转", upstreamPathOf("/setup-redirect.js") === "/setup-redirect.js");
chk("放行 Distribution REST", upstreamPathOf("/v1/distribution/targets/codex/manifest") !== null);
chk("放行首次接入设备授权", upstreamPathOf("/v1/account/device-authorizations") !== null);
chk("放行一次性验证码交换", upstreamPathOf("/v1/account/device-authorizations/exchange") !== null);
chk("放行本机 Agent 凭证注册", upstreamPathOf("/v1/account/hands") !== null);
chk("放行运行 Host 与 OC Machine 关联", upstreamPathOf("/v1/hands/host-links") !== null);
chk("放行本机显式登记当前 Workspace", upstreamPathOf("/v1/workspaces/observe") !== null);
chk("拒绝机器网关读取 Workspace 管理列表", upstreamPathOf("/v1/workspaces") === null);
chk("拒绝 Workspace 子路径借精确路由穿透", upstreamPathOf("/v1/workspaces/observe/extra") === null);
chk("拒绝设备授权详情穿过机器网关", upstreamPathOf("/v1/account/device-authorizations/ABCD-EFGH") === null);
chk("放行 Client 拉 Project Binding manifest", upstreamPathOf("/v1/project-binding?ticket=t") !== null);
chk("放行 Client 回传 Project Binding receipt", upstreamPathOf("/v1/project-binding/receipt") !== null);
chk("放行 oc leave 撤销本机凭证", upstreamPathOf("/v1/account/credentials/hand/x-cc") !== null);
chk("拒绝密码登录出现在公网面", upstreamPathOf("/v1/account/authenticate") === null);
chk("Project Binding 必须经准入", authOf("/v1/project-binding") === "bearer");
chk("安装脚本匿名放行", authOf("/oc") === "anonymous");
chk("首次设备授权匿名放行", authOf("/v1/account/device-authorizations") === "anonymous");
chk("/mcp 必须经准入", authOf("/mcp") === "bearer");
chk("拒未列前缀", upstreamPathOf("/admin") === null);
chk("拒 /mcpx(前缀不等于精确匹配)", upstreamPathOf("/mcpx") === null);
chk("拒路径穿越", upstreamPathOf("/cockpit/../../etc/passwd") === null);
chk("拒绝对 URL(防 SSRF 跳板)", upstreamPathOf("http://evil.example/x") === null);

// identity mapping
const cfg = loadConfig({
  OC_APP_BASE_URL: "http://127.0.0.1:8932/",
} as NodeJS.ProcessEnv);

chk("appUrl 去尾斜杠", cfg.appUrl === "http://127.0.0.1:8932", cfg.appUrl);
let missingAppUrlRejected = false;
try { loadConfig({} as NodeJS.ProcessEnv); } catch { missingAppUrlRejected = true; }
chk("未配 OC_APP_BASE_URL 时拒绝启动", missingAppUrlRejected);
chk("未映射 token → hash 前缀(不回明文)", /^hand-[0-9a-f]{8}$/.test(identityOf("tok-zzz", cfg).hand),
  identityOf("tok-zzz", cfg));
chk("身份里绝不含明文 token", !identityOf("tok-zzz", cfg).hand.includes("tok-zzz"));
chk("无 token → anonymous", identityOf(null, cfg).hand === "anonymous");

// the user dimension
chk("私域解析出 user → 带进身份",
  identityOf("tok-x", cfg, { user: "carter", engine: "cc" }).user === "carter");
chk("私域没给 user(legacy key)→ user 为空,**不猜、不兜底成创始人**",
  identityOf("tok-x", cfg, { user: "", engine: "" }).user === "");
chk("完全没解析结果 → user 为空", identityOf("tok-x", cfg).user === "");
chk("无 token → user 为空", identityOf(null, cfg).user === "");
chk("有 user 时手名由 user 派生(可读,且仍不含明文 token)",
  identityOf("tok-x", cfg, { user: "carter", engine: "cc" }).hand === "carter-cc");

// admission source: the list now comes from a live admission endpoint
// rather than a bus git pull — this section starts a local stub server,
// since admission is the crux of this design and deserves more than "it compiles"
{
  const { createServer } = await import("node:http");
  const { isDev, verify, _resetCache } = await import("../../shared/admission.js");

  let hits = 0;
  let mode: "ok" | "500" = "ok";
  const KEY = "hand-token-under-test";
  const HASH = createHash("sha256").update(KEY, "utf8").digest("hex");
  const NEW_KEY = "newly-issued-hand-token";
  const NEW_HASH = createHash("sha256").update(NEW_KEY, "utf8").digest("hex");
  let issued = false;

  const srv = createServer((req, res) => {
    hits++;
    // no keep-alive — otherwise the HTTP client's connection pool holds the
    // socket open and races the process exit
    const head = { "content-type": "application/json", connection: "close" };
    if (req.url !== "/admission") { res.writeHead(404, head).end("{}"); return; }
    if (mode === "500") { res.writeHead(503, head).end('{"error":"x"}'); return; }
    res.writeHead(200, head);
    res.end(JSON.stringify({ keys: issued ? [HASH, NEW_HASH] : [HASH] }));
  });
  await new Promise<void>((r) => srv.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${(srv.address() as { port: number }).port}`;
  const opts = { admissionUrl: base, accessTokens: ["local-plain"] };

  chk("清单里的 token 放行(经 OC App Account /admission)", await verify(KEY, opts));
  chk("清单外的 token 拒绝", !(await verify("not-issued", opts)));
  chk("本地明文 token 不构成第二身份源",
    !(await verify("local-plain", { ...opts, accessTokens: [], guardedElsewhere: true })));
  chk("无 token 拒绝", !(await verify(null, opts)));

  const before = hits;
  await verify(KEY, opts);
  chk("60s 内命中缓存,不重复打 Account", hits === before, `hits +${hits - before}`);
  issued = true;
  await new Promise((r) => setTimeout(r, 260));
  const beforeNewHand = hits;
  chk("新签发 Hand 首次使用会刷新旧 admission snapshot", await verify(NEW_KEY, opts));
  chk("未知 token 刷新有界", hits === beforeNewHand + 1, `hits +${hits - beforeNewHand}`);

  // an upstream failure falls back to the previous list within the
  // staleness window — see the staleness-constant comment in the shared
  // admission module for why
  mode = "500";
  _resetCache();
  chk("清单取不到且无缓存 → fail-closed", !(await verify(KEY, opts)));

  mode = "ok";
  _resetCache();
  await verify(KEY, opts);          // seed a good list first
  mode = "500";
  await new Promise((r) => setTimeout(r, 1));
  chk("清单取不到但有近期缓存 → 沿用(让代理层去报 503,而不是误报 401)",
    await verify(KEY, { ...opts, accessTokens: [] }));

  chk("未配 admissionUrl 时不放行(也不崩)",
    !(await verify(KEY, { admissionUrl: "", accessTokens: ["x"] })));

  // regression lock for a real, previously observed vulnerability: the
  // gateway once built its admission config without the flag marking that
  // it has its own separate gatekeeper, so an unconfigured access-token
  // list was judged as dev mode and verification unconditionally passed.
  // This service defaults to binding all interfaces, sitting in front of
  // full private-side read/write access — an anonymous caller with no
  // token could read the full snapshot, list every tool, and successfully
  // write to the source of truth, while the deployment docs at the time
  // happened to suggest the token was optional. The three checks below
  // pin the fix down, so nobody removes that flag again for local convenience
  const gwLike = (env: NodeJS.ProcessEnv) => {
    const c = loadConfig({ OC_APP_BASE_URL: "http://127.0.0.1:8932", ...env });
    return {
      admissionUrl: c.appUrl,
      accessTokens: [],
      guardedElsewhere: true,
    };
  };
  chk("① 什么都不配 → 不是开发模式(默认 fail-closed)",
    !isDev(gwLike({} as NodeJS.ProcessEnv)));
  chk("② 什么都不配 → 匿名请求被拒(这是那个漏洞的直接断言)",
    !(await verify(null, gwLike({} as NodeJS.ProcessEnv))));
  chk("③ 遗留 DEV_OPEN 也不能绕过 Account",
    !isDev(gwLike({ OC_GATEWAY_DEV_OPEN: "1" } as NodeJS.ProcessEnv)));
  chk("④ DEV_OPEN=true 同样不能绕过",
    !isDev(gwLike({ OC_GATEWAY_DEV_OPEN: "true" } as NodeJS.ProcessEnv)));

  // the dual-shape admission list: the public gateway and the private
  // gateway and Distribution do not necessarily deploy together. Accepting
  // both shapes keeps rolling upgrades safe.
  const { _parseAdmission } = await import("../../shared/admission.js");
  const legacyDoc = { keys: [HASH] };
  const newDoc = { keys: [HASH], principals: [{ h: HASH, u: "carter", e: "cc" }] };
  chk("旧形状清单仍能解析", _parseAdmission(legacyDoc).get(HASH)?.user === "");
  chk("新形状清单带出 user", _parseAdmission(newDoc).get(HASH)?.user === "carter");
  chk("新形状优先于旧形状(同一把 key 不会两种身份)",
    _parseAdmission(newDoc).size === 1 && _parseAdmission(newDoc).get(HASH)?.engine === "cc");
  chk("非 hex 的 hash 被丢掉(它要进 Buffer.from(h,'hex'),松一格 sameHash 的长度比较就失效)",
    _parseAdmission({ keys: ["zzz", "AABB"], principals: [{ h: "nope", u: "x" }] }).size === 0);
  chk("垃圾文档 → 空表(fail-closed,不放行)", _parseAdmission(null).size === 0
    && _parseAdmission({ principals: "not-an-array" }).size === 0);

  // wait for it to actually finish closing before continuing — closing and
  // immediately exiting races the event loop internals and triggers an
  // assertion failure on Windows, turning a fully passing test into a
  // nonzero exit code
  await new Promise<void>((r) => srv.close(() => r()));
}

// the top regression risk in this identity work: a forged principal header
// must be stripped.
//
// this is the one genuinely fatal spot in the whole identity chain — miss
// it, and anyone can add a header claiming someone else's identity and read
// or write the private side as them. Rather than testing the contents of an
// internal strip-list (white-box, and would drift out of sync with a
// refactor), this runs an actual forward and asserts what upstream actually
// received — that is the only fact that matters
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
    OC_APP_BASE_URL: `http://127.0.0.1:${upstreamPort}`,
  } as NodeJS.ProcessEnv);

  const gw = createServer((req, res) => {
    void proxy(
      req, res, req.url === "/artifact" ? "/bundle/cc" : "/mcp",
      { hand: "carter-hand", user: "carter" }, gwCfg,
      gwCfg.appUrl,
    );
  });
  await new Promise<void>((r) => gw.listen(0, "127.0.0.1", r));
  const gwPort = (gw.address() as { port: number }).port;

  await fetch(`http://127.0.0.1:${gwPort}/mcp`, {
    method: "POST",
    headers: {
      // everything below is attacker-controlled, forged input
      "x-oc-principal": "victim",
      "x-oc-hand": "somebody-elses-hand",
      "x-oc-face": "private",
      "x-oc-public-base": "https://evil.example",
      authorization: "Bearer admitted-contexture-token",
      cookie: "oc_session=should-not-reach-upstream",
      connection: "close",
    },
    body: "{}",
  });

  chk("★ 伪造的 x-oc-principal 被剥掉且网关不代签身份",
    received["x-oc-principal"] === undefined, received["x-oc-principal"]);
  chk("★ 伪造的 x-oc-hand 被剥掉", received["x-oc-hand"] === "carter-hand", received["x-oc-hand"]);
  chk("★ 伪造的 x-oc-face 被剥掉", received["x-oc-face"] === "public", received["x-oc-face"]);
  chk("★ 伪造的 x-oc-public-base 被剥掉(发布基址只由 OC App 配置)",
    received["x-oc-public-base"] === undefined, received["x-oc-public-base"]);
  chk("★ 已准入的 MCP Bearer 继续交给 Contexture 独立验身",
    received["authorization"] === "Bearer admitted-contexture-token", received["authorization"]);
  chk("★ 客户端 Cookie 不转给私域", received["cookie"] === undefined);

  await fetch(`http://127.0.0.1:${gwPort}/artifact`, {
    method: "POST",
    headers: { authorization: "Bearer must-reach-oc-app", connection: "close" },
    body: "{}",
  });
  chk("★ Distribution REST 也由 OC App 独立验身", received["authorization"] === "Bearer must-reach-oc-app",
    received["authorization"]);

  // anonymous means no principal header sent at all, never an empty
  // string — an audit line reading "claimed an empty identity" reads very
  // differently from "claimed nothing," and audit trails exist to be
  // reconciled against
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

  const oauthGateway = createServer((req, res) => {
    void proxy(
      req, res, "/oauth/authorize", { hand: "anonymous", user: "" },
      gwCfg, gwCfg.appUrl, { preserveCookie: true },
    );
  });
  await new Promise<void>((r) => oauthGateway.listen(0, "127.0.0.1", r));
  const oauthPort = (oauthGateway.address() as { port: number }).port;
  await fetch(`http://127.0.0.1:${oauthPort}/oauth/authorize`, {
    headers: { cookie: "other=drop-me; oc_session=signed-account-session; third=drop-too" },
  });
  chk("★ OAuth authorize 只转发 OC Account session cookie",
    received["cookie"] === "oc_session=signed-account-session", received["cookie"]);

  await new Promise<void>((r) => oauthGateway.close(() => r()));
  await new Promise<void>((r) => gw2.close(() => r()));
  await new Promise<void>((r) => gw.close(() => r()));
  await new Promise<void>((r) => upstream.close(() => r()));
}

console.log(`gateway smoke: ${pass} 过 · ${fails.length} 败`);
for (const f of fails) console.log(`  ✗ ${f}`);
// sets exitCode rather than calling process.exit() directly, which would
// force-kill the event loop before the fetch connection pool finishes
// cleaning up and trigger an assertion failure on Windows, turning a fully
// passing test into a nonzero exit code
process.exitCode = fails.length === 0 ? 0 : 1;
