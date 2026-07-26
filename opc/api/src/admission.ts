import { createHash, timingSafeEqual } from "node:crypto";
import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";
import { config, isDev } from "./config.js";

const run = promisify(execFile);

/**
 * 应用层准入 —— `dumper/admission.py` 的公网侧同构实现(ADR 0064/0066)。
 *
 * tailnet 提供的是**网络层**准入;内容搬上公网后必须换一个应用层等价物。
 * 分工由私域侧定死(`admission.py` 的 docstring):
 * · 私域持明文的**唯一一次**是 `generate()` 的返回值,清单里只落 sha256;
 * · 公网**只拿到 hash 清单**(经 bus `bundles/admission.json`),对请求带来的 token 现算 hash 比对。
 *   → 公网机被攻陷也拿不到任何可用 key,拿到的只是一堆 hash。
 *
 * 撤销走私域:`admission.py revoke` 后下一次 `dump_bundle.py` 推新清单,公网自然失效。
 */

let cache: { hashes: Set<string>; at: number } | null = null;
const CACHE_MS = 60_000;

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

async function loadHashes(): Promise<Set<string>> {
  if (cache && Date.now() - cache.at < CACHE_MS) return cache.hashes;

  try {
    await run("git", ["fetch", "origin", "bundles"], { cwd: resolve(config.busDir) });
    const { stdout } = await run("git", ["show", "origin/bundles:admission.json"], {
      cwd: resolve(config.busDir),
    });
    const parsed = JSON.parse(stdout) as { keys?: string[] };
    cache = { hashes: new Set(parsed.keys ?? []), at: Date.now() };
  } catch {
    // 清单读不到时**不放行**(fail-closed)。开发模式(未配 token)另说,见 verify()。
    cache = { hashes: new Set(), at: Date.now() };
  }
  return cache.hashes;
}

/** 定长比较,避免按字符早退泄漏信息。 */
function sameHash(a: string, b: string): boolean {
  const x = Buffer.from(a, "hex");
  const y = Buffer.from(b, "hex");
  return x.length === y.length && timingSafeEqual(x, y);
}

export async function verify(token: string | null): Promise<boolean> {
  // 未配置任何准入 = 本机开发模式(config.isDev)。公网部署必须配,否则等于不设防。
  if (isDev()) return true;
  if (!token) return false;

  const h = sha256(token);
  if (config.accessTokens.some((t) => sameHash(sha256(t), h))) return true;

  const hashes = await loadHashes();
  for (const known of hashes) {
    if (sameHash(known, h)) return true;
  }
  return false;
}

/** 从请求头取 token:`Authorization: Bearer <token>` 或 `X-OC-Token`。 */
export function tokenFrom(headers: NodeJS.Dict<string | string[]>): string | null {
  const auth = headers.authorization;
  const raw = Array.isArray(auth) ? auth[0] : auth;
  if (raw?.startsWith("Bearer ")) return raw.slice(7).trim();

  const alt = headers["x-oc-token"];
  const v = Array.isArray(alt) ? alt[0] : alt;
  return v?.trim() || null;
}
