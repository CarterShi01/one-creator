import { createHash, timingSafeEqual } from "node:crypto";
import { execFile } from "node:child_process";
import { resolve } from "node:path";
import { promisify } from "node:util";

const run = promisify(execFile);

/**
 * 应用层准入 —— `dumper/admission.py` 的公网侧同构实现(ADR 0064/0066)。
 *
 * 这是 ADR-0064 允许两个服务**共用的那一点点代码**:面板服务与 team 资源服务受众不同、
 * 内容量级不同,但守的是同一把锁。锁分叉了,消毒边界就糊了。
 *
 * tailnet 提供的是**网络层**准入;内容搬上公网后必须换一个应用层等价物。
 * 分工由私域侧定死(`admission.py` 的 docstring):
 * · 私域持明文的**唯一一次**是 `generate()` 的返回值,清单里只落 sha256;
 * · 公网**只拿到 hash 清单**(经 bus `bundles/admission.json`),对请求带来的 token 现算 hash 比对。
 *   → 公网机被攻陷也拿不到任何可用 key,拿到的只是一堆 hash。
 *
 * 撤销走私域:`admission.py revoke` 后下一次 `dump_bundle.py` 推新清单,公网自然失效。
 *
 * 本模块**不读任何配置**:配置是各服务自己的事,锁只负责比对。
 * 依赖方向永远朝这里、不朝外 —— 否则两个服务就经"共享配置"隐式耦合上了。
 */

export interface AdmissionOptions {
  /** bus 本地 checkout;准入清单在它的 `bundles` 分支上。 */
  busDir: string;
  /** 本地额外允许的明文 token(留空 = 开发模式不设防,公网部署必须设)。 */
  accessTokens: string[];
  /**
   * 本服务另有守门人时置 true(面板服务的登录会话,`panel/src/session.ts`)。
   *
   * 少了这一条,"只开登录、不发 token" 的部署会因为 token 清单为空而退回开发模式、整个放行 ——
   * 锁装了等于没装。开发模式的判据必须是**一把锁都没配**,而不是"这把锁没配"。
   */
  guardedElsewhere?: boolean;
}

const CACHE_MS = 60_000;
const cache = new Map<string, { hashes: Set<string>; at: number }>();

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

async function loadHashes(busDir: string): Promise<Set<string>> {
  const key = resolve(busDir);
  const hit = cache.get(key);
  if (hit && Date.now() - hit.at < CACHE_MS) return hit.hashes;

  let hashes = new Set<string>();
  try {
    await run("git", ["fetch", "origin", "bundles"], { cwd: key });
    const { stdout } = await run("git", ["show", "origin/bundles:bundles/admission.json"], { cwd: key });
    const parsed = JSON.parse(stdout) as { keys?: string[] };
    hashes = new Set(parsed.keys ?? []);
  } catch {
    // 清单读不到时**不放行**(fail-closed);开发模式由 accessTokens 为空单独决定
  }
  cache.set(key, { hashes, at: Date.now() });
  return hashes;
}

/** 定长比较,避免按字符早退泄漏信息。 */
function sameHash(a: string, b: string): boolean {
  const x = Buffer.from(a, "hex");
  const y = Buffer.from(b, "hex");
  return x.length === y.length && timingSafeEqual(x, y);
}

/** 未配置任何准入 = 本机开发模式。公网部署必须配,否则等于不设防。 */
export function isDev(opts: AdmissionOptions): boolean {
  return !opts.guardedElsewhere && opts.accessTokens.length === 0;
}

export async function verify(token: string | null, opts: AdmissionOptions): Promise<boolean> {
  if (isDev(opts)) return true;
  if (!token) return false;

  const h = sha256(token);
  if (opts.accessTokens.some((t) => sameHash(sha256(t), h))) return true;

  for (const known of await loadHashes(opts.busDir)) {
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
