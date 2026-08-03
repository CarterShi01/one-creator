import { createHash, timingSafeEqual } from "node:crypto";

/**
 * 应用层准入 —— `dumper/admission.py` 的公网侧同构实现(ADR 0064/0066/0072)。
 *
 * 这是允许两个服务**共用的那一点点代码**:面板服务(`panel/`)与公网手面网关(`gateway/`)
 * 受众不同,但守的是同一把锁。锁分叉了,消毒边界就糊了。
 *
 * tailnet 提供的是**网络层**准入;内容搬上公网后必须换一个应用层等价物。
 * 分工由私域侧定死(`admission.py` 的 docstring):
 * · 私域持明文的**唯一一次**是 `generate()` 的返回值,清单里只落 sha256;
 * · 公网**只拿到 hash 清单**,对请求带来的 token 现算 hash 比对。
 *   → 公网机被攻陷也拿不到任何可用 key,拿到的只是一堆 hash。
 *
 * ★ 2026-07-26(ADR 0072 终态):清单来源从 bus 换成隧道。
 *   旧:`git fetch origin bundles` + `git show origin/bundles:bundles/admission.json`
 *   新:`GET <brain>/admission`
 *   隧道打通后,为了传一个 sha256 列表还挂着一个独立 git 仓 + deploy key + 10 分钟 cron,
 *   是隧道之前那个设计的纯残留。顺带修掉:撤销一个 token 原本最坏要等 10 分钟 cron
 *   才生效,现在最坏 60 秒(本模块缓存),源头一改即生效。
 *
 * 本模块**不读任何配置**:配置是各服务自己的事,锁只负责比对。
 * 依赖方向永远朝这里、不朝外 —— 否则两个服务就经"共享配置"隐式耦合上了。
 */

export interface AdmissionOptions {
  /** 私域 brain-mcp 根(隧道另一端)。准入清单在它的 `GET /admission`。 */
  brainUrl: string;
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
/**
 * 取不到清单时,上一份还能用多久。
 *
 * 为什么不直接 fail-closed(取不到就当零个 key):那会把"私域挂了"报成 401 未授权,
 * 而真实原因是上游不可达 —— 手会去查自己的 token,查错方向。放行到代理层,
 * 它会如实回 503 brain unreachable,诊断是对的。
 *
 * 为什么也不无限期沿用:万一是 `/admission` 这一条路由单独坏了(而大脑其余部分正常),
 * 无限期沿用意味着**撤销永远不生效**。10 分钟是上界 —— 恰好不劣于它替掉的那条 cron 链路。
 */
const STALE_MS = 10 * 60_000;

const cache = new Map<string, { hashes: Set<string>; at: number; fresh: boolean }>();

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

async function loadHashes(brainUrl: string): Promise<Set<string>> {
  const key = brainUrl.replace(/\/+$/, "");
  const hit = cache.get(key);
  if (hit && hit.fresh && Date.now() - hit.at < CACHE_MS) return hit.hashes;

  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 5_000);
  try {
    const r = await fetch(`${key}/admission`, { signal: ac.signal, headers: { accept: "application/json" } });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const doc = (await r.json()) as { keys?: string[] };
    const hashes = new Set(doc.keys ?? []);
    cache.set(key, { hashes, at: Date.now(), fresh: true });
    return hashes;
  } catch {
    // 取不到:在 STALE_MS 内沿用上一份(见常量注释),之后 fail-closed。
    if (hit && Date.now() - hit.at < STALE_MS) {
      cache.set(key, { hashes: hit.hashes, at: hit.at, fresh: false });
      return hit.hashes;
    }
    return new Set();
  } finally {
    clearTimeout(timer);
  }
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

  if (!opts.brainUrl) return false;
  for (const known of await loadHashes(opts.brainUrl)) {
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

/** 仅供自检:清空清单缓存,让下一次 `verify` 真的去打一次上游。 */
export function _resetCache(): void {
  cache.clear();
}
