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
  /**
   * 仅当 `brainUrl` 指向公网 Gateway 时需要的 admission token。
   * 直连 tailnet 的生产 Panel 不配;值只从进程环境读取,不进浏览器或快照。
   */
  token: string;
  timeoutMs: number;
  /**
   * 这次调用代表**谁**(实施计划 W1)。私域按它决定读写谁的数据。
   *
   * ★ 它是**每次调用传**的,不进 `tunnelOptions()` 产出的那个模块级常量 ——
   *   panel 是并发服务器,把身份放进共享对象就是串号。调用方用
   *   `{ ...TUNNEL, principal: p.id }` 现拼一个。
   *
   * 留空 = 不声明身份(私域按匿名处理)。**不会**被兜底成任何默认用户。
   */
  principal?: string;
}

export function tunnelOptions(env: NodeJS.ProcessEnv = process.env): TunnelOptions {
  const token = env.OC_BRAIN_TOKEN?.trim() ?? "";
  if (token && !/^[A-Za-z0-9_-]{20,256}$/.test(token)) {
    throw new Error("OC_BRAIN_TOKEN 形状非法:只接受 admission.py generate 输出的原始 token");
  }
  return {
    brainUrl: (env.OC_BRAIN_URL ?? "").replace(/\/+$/, ""),
    token,
    timeoutMs: Number(env.OC_TUNNEL_TIMEOUT_MS ?? 15_000),
  };
}

export function tunnelEnabled(opts: TunnelOptions): boolean {
  return opts.brainUrl.length > 0;
}

function headers(opts: TunnelOptions, contentType = false): Record<string, string> {
  return {
    accept: contentType ? "application/json, text/event-stream" : "application/json",
    ...(contentType ? { "content-type": "application/json" } : {}),
    ...(opts.token ? { authorization: `Bearer ${opts.token}` } : {}),
    // 只在真有身份时才发 —— 发一个空的 `x-oc-principal` 与不发是两回事(审计要能对账)。
    // 本函数**从零构造** Headers,不透传客户端的任何头,所以这里不需要像
    // `gateway/src/proxy.ts` 那样先剥一道:根本没有可被伪造的入口。
    ...(opts.principal ? { "x-oc-principal": opts.principal } : {}),
  };
}

/** 隧道不可达时抛这个 —— 调用方据此决定要不要落 bus 兜底。 */
export class TunnelUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`brain unreachable: ${detail}`);
    this.name = "TunnelUnreachable";
  }
}

function connectionError(e: unknown): string {
  if ((e as Error)?.name === "AbortError") return "timeout";
  const code = (e as { cause?: { code?: unknown } })?.cause?.code;
  if (typeof code === "string" && /^[A-Z0-9_]+$/.test(code)) return `connect failed (${code})`;
  return `connect failed (${(e as Error)?.name || "unknown"})`;
}

function parseMcpDocument(text: string): unknown {
  const trimmed = text.trim();
  if (!trimmed) return {};
  if (trimmed.startsWith("{")) return JSON.parse(trimmed);

  const data: string[] = [];
  for (const line of trimmed.split(/\r?\n/)) {
    if (line.startsWith("data:")) data.push(line.slice(5).trimStart());
  }
  if (!data.length) throw new Error("MCP 返回不是 JSON 或 SSE data");
  return JSON.parse(data.join("\n"));
}

async function mcpPost(
  opts: TunnelOptions,
  body: Record<string, unknown>,
  signal: AbortSignal,
  sessionId?: string,
): Promise<unknown> {
  const r = await fetch(`${opts.brainUrl}/mcp`, {
    method: "POST",
    headers: {
      ...headers(opts, true),
      ...(sessionId ? { "mcp-session-id": sessionId } : {}),
    },
    body: JSON.stringify(body),
    signal,
  });
  if (!r.ok) throw new TunnelUnreachable(`upstream ${r.status}`);
  return parseMcpDocument(await r.text());
}

async function openMcpSession(
  opts: TunnelOptions,
  signal: AbortSignal,
): Promise<string> {
  const init = await fetch(`${opts.brainUrl}/mcp`, {
    method: "POST",
    headers: headers(opts, true),
    body: JSON.stringify({
      jsonrpc: "2.0",
      id: Date.now(),
      method: "initialize",
      params: {
        protocolVersion: "2025-03-26",
        capabilities: {},
        clientInfo: { name: "oc-cockpit-panel", version: "0.1.0" },
      },
    }),
    signal,
  });
  if (!init.ok) throw new TunnelUnreachable(`upstream ${init.status}`);
  await parseMcpDocument(await init.text());
  const sessionId = init.headers.get("mcp-session-id");
  if (!sessionId) throw new TunnelUnreachable("initialize missing session id");

  await mcpPost(opts, {
    jsonrpc: "2.0",
    method: "notifications/initialized",
    params: {},
  }, signal, sessionId);
  return sessionId;
}

async function closeMcpSession(
  opts: TunnelOptions,
  sessionId: string,
): Promise<void> {
  await fetch(`${opts.brainUrl}/mcp`, {
    method: "DELETE",
    headers: {
      ...headers(opts, true),
      "mcp-session-id": sessionId,
    },
  }).catch(() => undefined);
}

async function mcpRequest(
  method: string,
  params: Record<string, unknown>,
  opts: TunnelOptions,
  signal: AbortSignal,
): Promise<unknown> {
  const sessionId = await openMcpSession(opts, signal);
  try {
    return await mcpPost(opts, {
      jsonrpc: "2.0",
      id: Date.now(),
      method,
      params,
    }, signal, sessionId);
  } finally {
    void closeMcpSession(opts, sessionId);
  }
}

export async function fetchSnapshot(opts: TunnelOptions): Promise<BrainSnapshot> {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), opts.timeoutMs);
  try {
    const r = await fetch(`${opts.brainUrl}/cockpit/snapshot`, {
      signal: ac.signal,
      headers: headers(opts),
    });
    if (!r.ok) throw new TunnelUnreachable(`upstream ${r.status}`);
    return (await r.json()) as BrainSnapshot;
  } catch (e) {
    if (e instanceof TunnelUnreachable) throw e;
    throw new TunnelUnreachable(connectionError(e));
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
    const doc = (await mcpRequest("tools/call", { name, arguments: args }, opts, ac.signal)) as {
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

/** 仅供冒烟:看这套配置实际会往私域发哪些头。 */
export function _headersFor(opts: TunnelOptions, contentType = false): Record<string, string> {
  return headers(opts, contentType);
}

export function parseToolNames(raw: unknown): ReadonlySet<string> {
  if (raw == null || typeof raw !== "object" || Array.isArray(raw)) throw new Error("tools/list 返回形状非法");
  const tools = (raw as { result?: { tools?: unknown } }).result?.tools;
  if (!Array.isArray(tools)) throw new Error("tools/list 返回缺少 tools");
  const names = tools.map((tool) => tool && typeof tool === "object" ? (tool as { name?: unknown }).name : null);
  if (names.some((name) => typeof name !== "string" || !/^[A-Za-z0-9_.-]{1,128}$/.test(name))) {
    throw new Error("tools/list 含非法工具名");
  }
  return new Set(names as string[]);
}

export async function listToolNames(opts: TunnelOptions): Promise<ReadonlySet<string>> {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), opts.timeoutMs);
  try {
    const document = await mcpRequest("tools/list", {}, opts, ac.signal) as { error?: { message?: string } };
    if (document.error) throw new Error(document.error.message ?? "tools/list failed");
    return parseToolNames(document);
  } catch (error) {
    if (error instanceof TunnelUnreachable) throw error;
    if ((error as Error)?.name === "AbortError") throw new TunnelUnreachable("timeout");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}
