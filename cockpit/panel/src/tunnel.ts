import type { BrainSnapshot } from "../../contract/snapshot.js";

/**
 * The tunnel data source, the panel's sole data path.
 *
 * An earlier design pushed snapshots from the private side to a bus on a
 * cron, pulled and read as a file on the public side. That was replaced
 * with a direct tunnel: whatever the panel needs, it fetches live through
 * the tunnel from the private side, and the public side no longer holds any
 * copy of private-side data at all. Compromising the public machine yields
 * only whatever happened to pass through at that moment, not a complete
 * persistent copy.
 *
 * The bus fallback has since been removed entirely. It looked benevolent —
 * "still show the last snapshot when the tunnel is down" — but it let the
 * panel silently display stale data during a hidden failure: a panel that
 * looks fine while quietly no longer reflecting reality. For a panel used
 * to make decisions, stale data is more dangerous than an error. Better to
 * fail loudly.
 *
 * This module only fetches; projection still belongs to a separate module,
 * unchanged.
 */

export interface TunnelOptions {
  /** The private-side root, or the public gateway root — the two route identically. */
  brainUrl: string;
  /** Cockpit's own private read-model endpoint.  During the write-path
   * migration the legacy Brain URL may still be present solely for actions. */
  snapshotUrl?: string;
  snapshotToken?: string;
  /**
   * The admission token, needed only when brainUrl points at the public
   * gateway. A production panel on a direct tailnet connection has none
   * configured; the value is read only from the process environment, never
   * reaching the browser or a snapshot.
   */
  token: string;
  timeoutMs: number;
  /**
   * Who this call is acting as; the private side decides whose data to
   * read or write based on it.
   *
   * Passed per call, never baked into the module-level constant options —
   * the panel is a concurrent server, and putting identity into a shared
   * object would cross-wire callers. A caller spreads the base options and
   * overrides principal fresh each time.
   *
   * Empty means no identity declared, treated as anonymous on the private
   * side — never defaulted to any particular user.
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
    snapshotUrl: (env.OC_COCKPIT_BACKEND_URL ?? env.OC_BRAIN_URL ?? "").replace(/\/+$/, ""),
    snapshotToken: env.OC_COCKPIT_BACKEND_TOKEN?.trim() || undefined,
    token: env.OC_COCKPIT_BACKEND_TOKEN?.trim() || token,
    timeoutMs: Number(env.OC_TUNNEL_TIMEOUT_MS ?? 15_000),
  };
}

export function tunnelEnabled(opts: TunnelOptions): boolean {
  return (opts.snapshotUrl || opts.brainUrl).length > 0;
}

function headers(opts: TunnelOptions, contentType = false): Record<string, string> {
  return {
    accept: contentType ? "application/json, text/event-stream" : "application/json",
    ...(contentType ? { "content-type": "application/json" } : {}),
    ...(opts.token ? { authorization: `Bearer ${opts.token}` } : {}),
    // sent only when an identity genuinely exists — an empty principal
    // header and no header at all are different for audit reconciliation.
    // this function builds headers from scratch and never passes through
    // any client header, so unlike the gateway proxy, there is no stripping
    // step needed here — there is no forgeable input to begin with
    ...(opts.principal ? { "x-oc-principal": opts.principal } : {}),
  };
}

/** Thrown when the tunnel is unreachable, letting a caller decide whether
 to fall back. */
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
    const base = opts.snapshotUrl || opts.brainUrl;
    const path = opts.snapshotUrl ? "/v1/snapshot" : "/cockpit/snapshot";
    const r = await fetch(`${base}${path}`, {
      signal: ac.signal,
      headers: headers({ ...opts, token: opts.snapshotToken || opts.token }),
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

/** Read a narrowly scoped Cockpit Backend projection under this request's principal. */
export async function fetchCockpitBackend(path: string, opts: TunnelOptions): Promise<unknown> {
  const base = opts.snapshotUrl || opts.brainUrl;
  if (!base) throw new TunnelUnreachable("Cockpit Backend 未配置");
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), opts.timeoutMs);
  try {
    const response = await fetch(`${base}${path}`, { signal: ac.signal,
      headers: headers({ ...opts, token: opts.snapshotToken || opts.token }) });
    if (response.status === 404) return null;
    if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
    return await response.json();
  } catch (error) {
    if (error instanceof TunnelUnreachable) throw error;
    throw new TunnelUnreachable(connectionError(error));
  } finally { clearTimeout(timer); }
}

export async function postCockpitBackend(path: string, body: Record<string, unknown>, opts: TunnelOptions): Promise<unknown> {
  const base = opts.snapshotUrl || opts.brainUrl;
  if (!base) throw new TunnelUnreachable("Cockpit Backend 未配置");
  const response = await fetch(`${base}${path}`, { method: "POST", body: JSON.stringify(body),
    headers: { ...headers({ ...opts, token: opts.snapshotToken || opts.token }, true) } });
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return response.json();
}

/**
 * A write action clicked in the panel calls the private-side tool
 * directly, never a queued intent.
 *
 * Writes should not be asynchronous — truth lives in exactly one place, on
 * the private side, and simulating a round trip through a mailbox only
 * invents a synchronization problem that did not need to exist.
 *
 * The timeout can be overridden per call: a synchronous profile-thinking
 * call has its own private-side budget far larger than this module's
 * default, and without overriding it the tunnel would time out first,
 * showing a user a network error instead of "still thinking" and sending
 * debugging in the wrong direction entirely. This is deliberately per-call
 * rather than a changed default — raising the default would make every
 * read-only call also hang far longer before failing.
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
    // when a private-side gate (domain validation, a roster-validation
    // rollback, the exposure one-way door) rejects, the reason is passed
    // back to the panel honestly — never swallowed, never rewritten as success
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

/** Read one MCP Resource body on demand. Resource bodies never enter the
 * snapshot; this is used only after a person explicitly opens a stable ref. */
export async function readResource(
  uri: string,
  opts: TunnelOptions,
  timeoutMs?: number,
): Promise<string> {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), timeoutMs ?? opts.timeoutMs);
  try {
    const doc = (await mcpRequest("resources/read", { uri }, opts, ac.signal)) as {
      result?: { contents?: Array<{ text?: unknown }> };
      error?: { message?: string };
    };
    if (doc.error) throw new Error(doc.error.message ?? "resource read failed");
    const text = doc.result?.contents?.[0]?.text;
    if (typeof text !== "string") throw new Error("resource read returned no text body");
    return text;
  } catch (error) {
    if (error instanceof TunnelUnreachable) throw error;
    if ((error as Error)?.name === "AbortError") throw new TunnelUnreachable("timeout");
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

/** For smoke tests only: inspect which headers a given config would
 actually send to the private side. */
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
