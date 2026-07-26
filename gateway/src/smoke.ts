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

  console.log(`gateway smoke: ${pass} 过 · ${fails.length} 败`);
for (const f of fails) console.log(`  ✗ ${f}`);
process.exit(fails.length === 0 ? 0 : 1);
