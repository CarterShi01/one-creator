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

/**
 * 一把 key 解析出来的身份(实施计划 W1)。
 *
 * `user` 为空串 = **legacy key**(私域侧那条 `admission.py` 条目没有 `user` 字段)。
 * 它仍然**准入通过** —— 存量的手不该因为一次发版被集体挡在门外 —— 但它带不出身份,
 * 调用方据此决定怎么处置(见 `identityOf` 的注释)。
 */
export interface HandIdentity {
  /** 这把 key 属于谁;`""` = 未归属的 legacy key。 */
  user: string;
  /** 引擎简名(cc / codex),`""` = 未声明。 */
  engine: string;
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

/** hash → 身份。legacy(私域只发了 `keys`)时值是 `{user:"",engine:""}`。 */
type HashMap = Map<string, HandIdentity>;

const cache = new Map<string, { map: HashMap; at: number; fresh: boolean }>();

function sha256(s: string): string {
  return createHash("sha256").update(s, "utf8").digest("hex");
}

const HEX = /^[0-9a-f]{64}$/;

/**
 * 解析 `/admission` 的两种形状(实施计划 W1)。
 *
 * · `principals: [{h,u,e}]` —— 新形状,带身份。**优先**。
 * · `keys: ["<hex>"]`       —— 旧形状,只有 hash。回落,身份为空。
 *
 * 两种都认是刻意的:公网网关与私域大脑**不会同时发版**(一个在暴露机、一个在核心机)。
 * 只认新形状 → 大脑还没升的那段时间**全员 401**;只认旧形状 → 拿不到 user。
 * 私域侧同时发两份(`admission.py::export_public`),这里同时认两份,
 * 两个方向的版本差都能跑。
 *
 * 形状闸:hash 必须是 64 位小写 hex —— 它要进 `Buffer.from(h,"hex")`,
 * 非 hex 会被静默解析成短 buffer,让 `sameHash` 的长度比较失去意义。
 */
function parseAdmission(doc: unknown): HashMap {
  const map: HashMap = new Map();
  if (doc == null || typeof doc !== "object") return map;
  const source = doc as { keys?: unknown; principals?: unknown };

  if (Array.isArray(source.principals)) {
    for (const row of source.principals) {
      if (row == null || typeof row !== "object") continue;
      const { h, u, e } = row as { h?: unknown; u?: unknown; e?: unknown };
      if (typeof h !== "string" || !HEX.test(h)) continue;
      map.set(h, {
        user: typeof u === "string" ? u : "",
        engine: typeof e === "string" ? e : "",
      });
    }
    if (map.size > 0) return map;
  }

  if (Array.isArray(source.keys)) {
    for (const h of source.keys) {
      if (typeof h === "string" && HEX.test(h) && !map.has(h)) {
        map.set(h, { user: "", engine: "" });
      }
    }
  }
  return map;
}

async function loadHashes(brainUrl: string): Promise<HashMap> {
  const key = brainUrl.replace(/\/+$/, "");
  const hit = cache.get(key);
  if (hit && hit.fresh && Date.now() - hit.at < CACHE_MS) return hit.map;

  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 5_000);
  try {
    const r = await fetch(`${key}/admission`, { signal: ac.signal, headers: { accept: "application/json" } });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const map = parseAdmission(await r.json());
    cache.set(key, { map, at: Date.now(), fresh: true });
    return map;
  } catch {
    // 取不到:在 STALE_MS 内沿用上一份(见常量注释),之后 fail-closed。
    if (hit && Date.now() - hit.at < STALE_MS) {
      cache.set(key, { map: hit.map, at: hit.at, fresh: false });
      return hit.map;
    }
    return new Map();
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
  return (await resolve(token, opts)) !== null;
}

/**
 * `verify` 的带身份版(实施计划 W1)—— 准入通过时回出**这把 key 属于谁**。
 *
 * `verify` 现在是它的布尔投影,两者不可能给出不一致的答案(同一段代码)。
 * 分开留着是因为调用点的语义不同:纯闸门只关心通不通,`identityOf` 要身份。
 *
 * 三种通过、身份各不同:
 *  · 本地 `accessTokens` 命中 → `{user:"",engine:""}` —— 本地明文 token 是**部署级**
 *    凭据(compose 里配的),它按定义不属于任何用户;
 *  · 清单里的新形状条目 → 真实 user;
 *  · 清单里的 legacy 条目 → `{user:""}`,准入过但无身份。
 *
 * ★ 开发模式(一把锁都没配)也回 `{user:""}` 而不是某个默认用户 ——
 *   "认不出你是谁就当创始人" 在多用户下是灾难,这条纪律在最底层就钉死。
 */
export async function resolve(
  token: string | null,
  opts: AdmissionOptions,
): Promise<HandIdentity | null> {
  if (isDev(opts)) return { user: "", engine: "" };
  if (!token) return null;

  const h = sha256(token);
  if (opts.accessTokens.some((t) => sameHash(sha256(t), h))) return { user: "", engine: "" };

  if (!opts.brainUrl) return null;
  for (const [known, identity] of await loadHashes(opts.brainUrl)) {
    if (sameHash(known, h)) return identity;
  }
  return null;
}

/** 仅供自检:直接喂一份 `/admission` 文档,拿到解析后的 hash→身份表。 */
export function _parseAdmission(doc: unknown): HashMap {
  return parseAdmission(doc);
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
