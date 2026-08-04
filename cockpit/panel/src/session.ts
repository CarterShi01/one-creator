import { createHash, createHmac, timingSafeEqual } from "node:crypto";

/**
 * 面板登录 —— 用户名 + 密码 + HMAC 签名 cookie 会话。
 *
 * 为什么面板服务要**自己**长一把锁,而不是复用 `shared/admission.ts` 的准入 token:
 * 两把锁守的是两个受众。准入 token 是发给**机器**的(手、bot、脚本),它注定要被写进
 * 配置文件、被 curl 带在命令行里;而面板的受众是**一个人和一个浏览器**,人不会去粘贴
 * 一串 64 位 hex,浏览器也不该把长期凭据留在 JS 能读到的地方。硬把人塞进机器的锁里,
 * 结果一定是那串 token 被存进 localStorage —— 那时它既不是机器凭据也不是会话,两头不靠。
 *
 * 所以分工是:**机器走 token(Authorization: Bearer),人走登录会话(HttpOnly cookie)**。
 * 两条腿在 `server.ts` 的准入闸上并列,谁通过都放行;都没配 = 开发模式(见 config.isDev)。
 *
 * 会话本身**不落盘、不进内存表**:token = `payload.hmac`,服务端只留密钥。
 * 这是刻意的 —— 这台是公网机(ADR 0062/0063),不存会话表就没有会话表可被读走,
 * 重启也不需要考虑持久化。代价是"单个会话无法定点吊销",换来的是零状态;
 * 真要全部吊销:改密码(默认密钥由密码派生)或改 `OC_SESSION_SECRET`,所有会话立刻失效。
 *
 * 零依赖(只用 node: 内置),与 `server.ts` / `quota.ts` 同一条纪律:
 * 公网机上少一个包就少一片供应链攻击面。
 */

export interface LoginConfig {
  /** 面板用户名。与密码**同时非空**才算启用登录。 */
  user: string;
  /** 面板密码。明文只存在于这台机的环境变量里,不进仓库、不进快照、不回私域。 */
  password: string;
  /** cookie 签名密钥;留空则由 用户名+密码 派生 —— 改密码 = 旧会话全失效。 */
  secret: string;
  /** 会话有效期(秒)。 */
  ttlSec: number;
  /** cookie 是否带 `Secure`。公网必须开,否则密码/会话是明文过网;只有本机 http 调试才该关。 */
  cookieSecure: boolean;
  /**
   * **测试环境绕过开关**(`OC_LOGIN_BYPASS=1`)。开着时登录整个不存在 ——
   * 不是"登录了但不校验",而是当成根本没配登录。
   *
   * 为什么设成"一个开关关掉整条腿",而不是在准入闸里多一个 `if`:
   * 后者会造出一个**矛盾态** —— `/api/me` 说要登录、闸却放行,前端会弹出一个登不登都一样的登录页。
   * 测试环境里最害人的不是"不设防",是"说法和行为不一致"。
   *
   * ⚠️ 它会跟着连带关掉 `guardedElsewhere`(见 config.ts)—— 没配 token 时就真的全放行。
   * 这正是测试想要的,也正是它**绝不能出现在公网部署里**的理由:启动日志会大声喊,
   * `/api/me` 会告诉前端,顶栏会挂一个抹不掉的"免登录"角标 —— 三处都在防同一件事:忘了关。
   */
  bypass: boolean;
}

export const SESSION_COOKIE = "oc_session";

/** 用户名与密码都配了才算开着登录。只配一半 = 没配(不许半开着门);bypass 一开则一律当没配。 */
export function loginEnabled(cfg: LoginConfig): boolean {
  return !cfg.bypass && Boolean(cfg.user && cfg.password);
}

function keyOf(cfg: LoginConfig): Buffer {
  return createHash("sha256")
    .update(cfg.secret || `${cfg.user}\n${cfg.password}`, "utf8")
    .digest();
}

function sign(payload: string, cfg: LoginConfig): string {
  return createHmac("sha256", keyOf(cfg)).update(payload, "utf8").digest("base64url");
}

/**
 * 定长比较。先各自 hash 再比,是为了让"长度不同"也走同一条路径 ——
 * 按字符早退会把"前几位对了"从耗时上泄漏出去,那等于给爆破一个逐位的进度条。
 */
function sameSecret(a: string, b: string): boolean {
  const x = createHash("sha256").update(a, "utf8").digest();
  const y = createHash("sha256").update(b, "utf8").digest();
  return timingSafeEqual(x, y);
}

/** 校验用户名+密码。**两项都比完**再合并,不用 `&&` 短路 —— 短路会让"用户名对不对"可测。 */
export function credentialsOk(user: string, password: string, cfg: LoginConfig): boolean {
  const u = sameSecret(user, cfg.user);
  const p = sameSecret(password, cfg.password);
  return u && p;
}

/** 签发会话 token(仅签名,不加密:里面没有秘密,只有"谁"和"何时")。 */
export function issueSession(cfg: LoginConfig): string {
  const payload = Buffer.from(JSON.stringify({ u: cfg.user, t: Date.now() }), "utf8").toString("base64url");
  return `${payload}.${sign(payload, cfg)}`;
}

/**
 * 会话里携带的断言(实施计划 W0/W1)。
 *
 * `r`(role)与 `e`(session_epoch)是**登录那一刻**从私域用户表取回来的,签进 payload。
 *
 * 为什么把 role 签进来而不是每次请求去问大脑:panel 在公网机上,读不到用户表;
 * 每请求一次往返会把每个页面加载变成 N 次跨隧道调用。签名已经保证不可篡改 ——
 * 这正是签名会话该干的活。
 *
 * 为什么 epoch 也签进来:它是**踢人**的判据。会话本身仍是零状态的(不建会话表),
 * 踢人 = 用户表里 epoch+1 → 旧会话带着旧 epoch,校验时对不上即失效。
 * 代价是需要一次(可缓存的)"当前 epoch 是多少"的查询,SLA 与 admission 撤销一致(≤60s)。
 */
export interface SessionClaims {
  user: string;
  role: "owner" | "member";
  epoch: number;
  issuedAt: number;
}

/** 签发带断言的会话。`cfg` 只提供密钥与 TTL,身份来自 `claims`。 */
export function issueClaims(
  claims: Omit<SessionClaims, "issuedAt">,
  cfg: LoginConfig,
): string {
  const body = { u: claims.user, r: claims.role, e: claims.epoch, t: Date.now() };
  const payload = Buffer.from(JSON.stringify(body), "utf8").toString("base64url");
  return `${payload}.${sign(payload, cfg)}`;
}

/**
 * 验签并取出断言。签名不对 / 过期 / 形状不对 → null。
 *
 * ★ 与 `sessionUser()` 的关键差别:**不比对 `cfg.user`**。
 *   那条比对是单用户时代的产物(会话里的名字必须等于 env 里配的那一个)。
 *   多用户下每个人的名字都不同,再比就等于只有一个人能登录。
 *   身份的真相由**签名**保证,不由 env 保证。
 */
export function sessionClaims(token: string | null, cfg: LoginConfig): SessionClaims | null {
  if (!token) return null;

  const dot = token.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = token.slice(0, dot);
  const mac = token.slice(dot + 1);

  // 先验签再解析:未验签的 payload 是攻击者可控输入。
  if (!sameSecret(sign(payload, cfg), mac)) return null;

  try {
    const c = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as Record<string, unknown>;
    if (typeof c.u !== "string" || typeof c.t !== "number") return null;
    if (c.r !== "owner" && c.r !== "member") return null;
    if (typeof c.e !== "number" || !Number.isFinite(c.e)) return null;
    if (Date.now() - c.t >= cfg.ttlSec * 1000) return null;
    return { user: c.u, role: c.r, epoch: c.e, issuedAt: c.t };
  } catch {
    return null;
  }
}

/** 验会话,通过则返回用户名,否则 null。签名不对、过期、或用户名已被改掉,都算不通过。 */
export function sessionUser(token: string | null, cfg: LoginConfig): string | null {
  if (!token) return null;

  const dot = token.lastIndexOf(".");
  if (dot <= 0) return null;
  const payload = token.slice(0, dot);
  const mac = token.slice(dot + 1);

  // 先验签再解析:未验签的 payload 是攻击者可控输入,不该喂给 JSON.parse 之后的任何逻辑
  if (!sameSecret(sign(payload, cfg), mac)) return null;

  try {
    const claims = JSON.parse(Buffer.from(payload, "base64url").toString("utf8")) as { u?: unknown; t?: unknown };
    if (typeof claims.u !== "string" || typeof claims.t !== "number") return null;
    if (claims.u !== cfg.user) return null; // 用户名换了 = 旧会话作废
    if (Date.now() - claims.t >= cfg.ttlSec * 1000) return null;
    return claims.u;
  } catch {
    return null;
  }
}

/**
 * `Set-Cookie` 串。三个属性都不是装饰:
 * · `HttpOnly` —— JS 读不到,XSS 偷不走会话;
 * · `SameSite=Strict` —— 跨站请求不带 cookie,这是本服务的 CSRF 防线
 *   (面板有 `POST /api/intent` 这样的写端点,没它就是一张现成的跨站写入卡);
 * · `Secure` —— 只走 HTTPS。
 */
export function sessionCookie(token: string, cfg: LoginConfig): string {
  const attrs = [`${SESSION_COOKIE}=${token}`, "Path=/", "HttpOnly", "SameSite=Strict", `Max-Age=${cfg.ttlSec}`];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

export function clearedCookie(cfg: LoginConfig): string {
  const attrs = [`${SESSION_COOKIE}=`, "Path=/", "HttpOnly", "SameSite=Strict", "Max-Age=0"];
  if (cfg.cookieSecure) attrs.push("Secure");
  return attrs.join("; ");
}

/** 从 `Cookie` 头里取一个 cookie。不引 cookie 解析包,这点活不值一片供应链面。 */
export function cookieFrom(header: string | string[] | undefined, name: string): string | null {
  const raw = Array.isArray(header) ? header.join("; ") : header;
  if (!raw) return null;

  for (const part of raw.split(";")) {
    const eq = part.indexOf("=");
    if (eq < 0) continue;
    if (part.slice(0, eq).trim() === name) return part.slice(eq + 1).trim() || null;
  }
  return null;
}

/**
 * 登录失败节流 —— 密码是**可爆破**的凭据,这是 token 没有的弱点,所以必须有配套的闸。
 *
 * 只数**失败**,成功即清零:正常使用永远碰不到它。
 * 也**只按来源分桶、不设全局上限** —— 全局闸会让攻击者用注定失败的请求把创始人自己锁在门外
 * (限流器反过来成了 DoS 面)。这里宁可只压速率,不做全局锁死。
 *
 * ⚠️ 部署在 nginx 后面时 `remoteAddress` 恒为 127.0.0.1,这个桶会退化成"全机一个桶"。
 * 那也仍然把爆破速率钉死在 N 次/窗口(闸的主要作用),代价只是同窗口内自己也要等 —— 等几分钟,
 * 不是锁死。不去信 `X-Forwarded-For`:那是请求方可伪造的,信了等于这道闸可被一行头绕过。
 */
export interface LoginThrottle {
  /** 返回还需等待的秒数;0 = 放行。 */
  blockedFor(identity: string, now?: number): number;
  fail(identity: string, now?: number): void;
  reset(identity: string): void;
}

/** 来源表上限:分桶维度本身不能变成内存放大器(同 `quota.ts` 的理由)。 */
const MAX_SOURCES = 1024;

export function createLoginThrottle(maxFails = 8, windowMs = 300_000): LoginThrottle {
  const fails = new Map<string, { count: number; startedAt: number }>();

  function roll(identity: string, now: number): { count: number; startedAt: number } | undefined {
    const w = fails.get(identity);
    if (w && now - w.startedAt >= windowMs) {
      fails.delete(identity);
      return undefined;
    }
    return w;
  }

  return {
    blockedFor(identity, now = Date.now()) {
      const w = roll(identity, now);
      if (!w || w.count < maxFails) return 0;
      return Math.max(1, Math.ceil((w.startedAt + windowMs - now) / 1000));
    },

    fail(identity, now = Date.now()) {
      const w = roll(identity, now);
      if (w) {
        w.count += 1;
        return;
      }
      if (fails.size >= MAX_SOURCES) fails.clear();
      fails.set(identity, { count: 1, startedAt: now });
    },

    reset(identity) {
      fails.delete(identity);
    },
  };
}
