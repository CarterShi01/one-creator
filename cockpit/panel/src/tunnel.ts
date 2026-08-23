import type { SourceSnapshot } from "../../contract/snapshot.js";

/** Private Panel → Cockpit Backend options. */
export interface TunnelOptions {
  snapshotUrl: string;
  snapshotToken?: string;
  token: string;
  timeoutMs: number;
  principal?: string;
  principalKind?: "founder" | "partner";
  principalProjects?: readonly string[];
}

export function tunnelOptions(env: NodeJS.ProcessEnv = process.env): TunnelOptions {
  const token = env.OC_COCKPIT_BACKEND_TOKEN?.trim() ?? "";
  return {
    snapshotUrl: (env.OC_COCKPIT_BACKEND_URL ?? "").replace(/\/+$/, ""),
    snapshotToken: token || undefined,
    token,
    timeoutMs: Number(env.OC_TUNNEL_TIMEOUT_MS ?? 15_000),
  };
}

export function tunnelEnabled(opts: TunnelOptions): boolean {
  return opts.snapshotUrl.length > 0;
}

function headers(opts: TunnelOptions, contentType = false): Record<string, string> {
  return {
    accept: "application/json",
    ...(contentType ? { "content-type": "application/json" } : {}),
    ...(opts.token ? { authorization: `Bearer ${opts.token}` } : {}),
    ...(opts.principal ? { "x-oc-principal": opts.principal } : {}),
    ...(opts.principalKind ? { "x-oc-principal-kind": opts.principalKind } : {}),
    ...(opts.principalProjects?.length
      ? { "x-oc-projects": opts.principalProjects.join(",") }
      : {}),
  };
}

export class TunnelUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`cockpit backend unreachable: ${detail}`);
    this.name = "TunnelUnreachable";
  }
}

function connectionError(error: unknown): string {
  if ((error as Error)?.name === "AbortError") return "timeout";
  const code = (error as { cause?: { code?: unknown } })?.cause?.code;
  if (typeof code === "string" && /^[A-Z0-9_]+$/.test(code)) {
    return `connect failed (${code})`;
  }
  return `connect failed (${(error as Error)?.name || "unknown"})`;
}

async function request(
  path: string,
  method: "GET" | "POST",
  opts: TunnelOptions,
  body?: Record<string, unknown>,
): Promise<Response> {
  if (!opts.snapshotUrl) throw new TunnelUnreachable("Cockpit Backend 未配置");
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), opts.timeoutMs);
  try {
    return await fetch(`${opts.snapshotUrl}${path}`, {
      method,
      signal: ac.signal,
      headers: headers({ ...opts, token: opts.snapshotToken || opts.token }, body !== undefined),
      ...(body !== undefined ? { body: JSON.stringify(body) } : {}),
    });
  } catch (error) {
    throw new TunnelUnreachable(connectionError(error));
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchSnapshot(opts: TunnelOptions): Promise<SourceSnapshot> {
  const response = await request("/v1/snapshot", "GET", opts);
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return await response.json() as SourceSnapshot;
}

export async function fetchCockpitBackend(
  path: string,
  opts: TunnelOptions,
): Promise<unknown> {
  const response = await request(path, "GET", opts);
  if (response.status === 404) return null;
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return response.json();
}

export async function postCockpitBackend(
  path: string,
  body: Record<string, unknown>,
  opts: TunnelOptions,
): Promise<unknown> {
  const response = await request(path, "POST", opts, body);
  if (!response.ok) {
    let detail = `upstream ${response.status}`;
    try {
      const problem = await response.json() as { detail?: unknown };
      if (typeof problem.detail === "string") detail += `: ${problem.detail}`;
    } catch {
      // The status remains the stable failure fact when a proxy returned no JSON.
    }
    throw new TunnelUnreachable(detail);
  }
  return response.json();
}

/** For smoke tests only: inspect trusted private-side request headers. */
export function _headersFor(
  opts: TunnelOptions,
  contentType = false,
): Record<string, string> {
  return headers(opts, contentType);
}
