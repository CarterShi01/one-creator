/**
 * `/api/ask` 的配额闸 —— 这台公网机上**唯一会变成账单**的端点。
 *
 * 为什么单独为 ask 做这件事:面板的只读端点被刷,代价是流量;ask 被刷,代价是钱。
 * ADR-0063 让 bot"只吃快照 + 公网就近 LLM",好处是不回连私域,**代价**是这台机上
 * 第一次出现了一把可计费凭据。准入 key 是发出去的、会泄漏的,所以必须有一道不依赖
 * "key 没泄漏"这个假设的防线。
 *
 * 两道闸,各挡一种滥用:
 * · **每身份每分钟** —— 挡单把 key 泄漏后的爆刷,把爆炸半径锁在那把 key 上。
 * · **全局每日** —— 挡账单本身。无论几把 key、无论请求方合不合法,一天就这么多次。
 *   这道是兜底:前一道假设"能识别是谁",这道**什么都不假设**。
 *
 * 零依赖、纯内存:这台是公网机,少一个包就少一片供应链面(与 `server.ts` 同一条纪律);
 * 且两个服务各是独立单元(PLAN §8.2),不存在需要跨进程共享配额的拓扑。
 * 进程重启配额清零 —— 可接受:重启不是攻击者能触发的动作,而全局日闸防的是**持续**消耗。
 *
 * 窗口用"首次请求锚定的固定窗口"而不是自然日:自然日要选时区(UTC?北京?),
 * 而账单闸关心的是"任意 24 小时内不超过 N",与时区无关。锚定窗口正好给这个保证,
 * 且不需要存时间戳列表 —— 一个计数 + 一个起点就够,内存 O(身份数)。
 *
 * 本模块**不读任何配置**(与 `shared/admission.ts` 同一条约定):
 * 配置是各服务自己的事,闸只负责计数。依赖方向永远朝这里、不朝外。
 */

export interface QuotaLimits {
  /** 单个身份每分钟允许的问答次数。 */
  perIdentityPerMinute: number;
  /** 全机每 24 小时允许的问答总次数(账单闸)。 */
  globalPerDay: number;
}

export type QuotaVerdict =
  | { ok: true; remainingToday: number }
  | { ok: false; scope: "identity" | "global"; retryAfterSec: number };

interface Window {
  count: number;
  startedAt: number;
}

const MINUTE_MS = 60_000;
const DAY_MS = 86_400_000;

/**
 * 身份表上限:身份维度本身不能变成内存放大器。
 * 正常情况下身份数 = 已发出的准入 key 数(个位数),到顶只可能是异常,直接清空重来。
 */
const MAX_IDENTITIES = 1024;

export interface AskQuota {
  take(identity: string, now?: number): QuotaVerdict;
}

export function createAskQuota(limits: QuotaLimits): AskQuota {
  const perIdentity = new Map<string, Window>();
  const global: Window = { count: 0, startedAt: 0 };

  function roll(w: Window, now: number, span: number): void {
    if (now - w.startedAt >= span) {
      w.count = 0;
      w.startedAt = now;
    }
  }

  function prune(now: number): void {
    for (const [k, w] of perIdentity) {
      if (now - w.startedAt >= MINUTE_MS) perIdentity.delete(k);
    }
    if (perIdentity.size >= MAX_IDENTITIES) perIdentity.clear();
  }

  return {
    take(identity: string, now: number = Date.now()): QuotaVerdict {
      // 全局闸先判:它是账单闸,任何身份都不该有绕过它的路径。
      roll(global, now, DAY_MS);
      if (global.count >= limits.globalPerDay) {
        return { ok: false, scope: "global", retryAfterSec: secsUntil(global.startedAt + DAY_MS, now) };
      }

      let w = perIdentity.get(identity);
      if (!w) {
        if (perIdentity.size >= MAX_IDENTITIES) prune(now);
        w = { count: 0, startedAt: now };
        perIdentity.set(identity, w);
      }
      roll(w, now, MINUTE_MS);
      if (w.count >= limits.perIdentityPerMinute) {
        return { ok: false, scope: "identity", retryAfterSec: secsUntil(w.startedAt + MINUTE_MS, now) };
      }

      // 两道闸都过了**才**双双记账。被限流的请求绝不能消耗全局日额度 ——
      // 否则攻击者光用注定被拒的请求就能把创始人当天的额度耗光(限流器自己成了放大器)。
      w.count += 1;
      global.count += 1;
      return { ok: true, remainingToday: limits.globalPerDay - global.count };
    },
  };
}

function secsUntil(deadline: number, now: number): number {
  return Math.max(1, Math.ceil((deadline - now) / 1000));
}
