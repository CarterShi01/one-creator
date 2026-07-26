import type { BrainSnapshot } from "../../contract/snapshot.js";

/**
 * 隧道数据源(ADR 0072)—— 面板数据的**唯一**路径。
 *
 * 此前 `bus.ts` 走的是「私域 cron 推快照到 bus → 公网 git pull → 读文件」。
 * ADR 0072 把主路换成隧道直连:面板要什么就穿隧道向私域现取,**公网不再持有
 * 任何私域数据副本**。攻陷公网机只能拿到当时穿过去的那些,而不是一份完整的持久副本。
 *
 * ★ 终态(2026-07-26):bus 兜底已移除,`bus.ts` 已删。
 * 兜底看上去是善意 —— "隧道断时仍能看到上一次快照" —— 但它让面板在隐蔽故障下
 * 默默展示陈数据:你看到一个看上去正常的面板,却不知道它已经不是现实。
 * 对一台用来做决策的面板而言,陈数据比报错危险。宁可报错。
 *
 * 本模块只做取数,不做投影 —— 投影仍归 `project.ts`(那份逻辑一行不改)。
 */

export interface TunnelOptions {
  /** 私域 brain-mcp 根,或公网网关根(两者路由同构)。 */
  brainUrl: string;
  timeoutMs: number;
}

export function tunnelOptions(env: NodeJS.ProcessEnv = process.env): TunnelOptions {
  return {
    brainUrl: (env.OC_BRAIN_URL ?? "").replace(/\/+$/, ""),
    timeoutMs: Number(env.OC_TUNNEL_TIMEOUT_MS ?? 15_000),
  };
}

export function tunnelEnabled(opts: TunnelOptions): boolean {
  return opts.brainUrl.length > 0;
}

/** 隧道不可达时抛这个 —— 调用方据此决定要不要落 bus 兜底。 */
export class TunnelUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`brain unreachable: ${detail}`);
    this.name = "TunnelUnreachable";
  }
}

export async function fetchSnapshot(opts: TunnelOptions): Promise<BrainSnapshot> {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), opts.timeoutMs);
  try {
    const r = await fetch(`${opts.brainUrl}/cockpit/snapshot`, { signal: ac.signal });
    if (!r.ok) throw new TunnelUnreachable(`upstream ${r.status}`);
    return (await r.json()) as BrainSnapshot;
  } catch (e) {
    if (e instanceof TunnelUnreachable) throw e;
    throw new TunnelUnreachable((e as Error)?.name === "AbortError" ? "timeout" : "connect failed");
  } finally {
    clearTimeout(timer);
  }
}

/**
 * 人在面板上点的写动作 → 直接调私域的 MCP 工具(不再写 bus 意图队列)。
 *
 * 这是 ADR 0072 §一说的那件事:**写不该异步**。真相只有一份、在私域,
 * 用邮筒模拟双向只是凭空造了一个同步问题。
 *
 * `timeoutMs` 可按调用覆盖(ADR 0075):`profile_ask` 是**同步等一个 profile 想完**,
 * 私域预算 60~180s,而 `opts.timeoutMs` 默认才 15s —— 不覆盖的话隧道先断,
 * 用户看到的是网络错误而不是"profile 还在想",排查方向会完全跑偏。
 * ★ 刻意做成**按调用传**而不是改默认值:改默认会让所有只读调用也变成"卡很久才失败"。
 */
export async function callTool(
  name: string,
  args: Record<string, unknown>,
  opts: TunnelOptions,
  timeoutMs?: number,
): Promise<unknown> {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), timeoutMs ?? opts.timeoutMs);
  try {
    const r = await fetch(`${opts.brainUrl}/mcp`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({
        jsonrpc: "2.0", id: Date.now(),
        method: "tools/call", params: { name, arguments: args },
      }),
      signal: ac.signal,
    });
    if (!r.ok) throw new TunnelUnreachable(`upstream ${r.status}`);
    const doc = (await r.json()) as {
      result?: { content?: Array<{ text?: string }> };
      error?: { message?: string };
    };
    // 私域侧的闸(值域校验 / validate_roster 回滚 / exposure 单向门)拒绝时,
    // 如实把理由回给面板 —— 不吞、不改写成"成功"。
    if (doc.error) throw new Error(doc.error.message ?? "tool call failed");
    const text = doc.result?.content?.[0]?.text;
    return text ? JSON.parse(text) : doc.result;
  } catch (e) {
    if (e instanceof TunnelUnreachable) throw e;
    if ((e as Error)?.name === "AbortError") throw new TunnelUnreachable("timeout");
    throw e;
  } finally {
    clearTimeout(timer);
  }
}
