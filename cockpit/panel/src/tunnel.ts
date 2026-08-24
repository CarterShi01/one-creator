import type { SourceSnapshot } from "../../contract/snapshot.js";

export interface TunnelOptions { appUrl: string; bearer: string; timeoutMs: number; }

export function tunnelOptions(env: NodeJS.ProcessEnv = process.env): TunnelOptions {
  return {
    appUrl: (env.OC_APP_BASE_URL ?? "").replace(/\/+$/, ""),
    bearer: "",
    timeoutMs: Number(env.OC_TUNNEL_TIMEOUT_MS ?? 15_000),
  };
}

export function tunnelEnabled(options: TunnelOptions): boolean {
  return Boolean(options.appUrl && options.bearer);
}

export class TunnelUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`OC App unreachable: ${detail}`);
    this.name = "TunnelUnreachable";
  }
}

async function request(
  path: string,
  method: "GET" | "POST",
  options: TunnelOptions,
  body?: Record<string, unknown>,
): Promise<Response> {
  if (!tunnelEnabled(options)) throw new TunnelUnreachable("OC_APP_BASE_URL 或 bearer 未配置");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs);
  try {
    return await fetch(`${options.appUrl}${path}`, {
      method,
      signal: controller.signal,
      headers: {
        accept: "application/json",
        authorization: `Bearer ${options.bearer}`,
        ...(body ? { "content-type": "application/json" } : {}),
      },
      ...(body ? { body: JSON.stringify(body) } : {}),
    });
  } catch (error) {
    const code = (error as { cause?: { code?: unknown } })?.cause?.code;
    throw new TunnelUnreachable((error as Error)?.name === "AbortError"
      ? "timeout"
      : typeof code === "string" ? `connect failed (${code})` : "connect failed");
  } finally {
    clearTimeout(timer);
  }
}

export async function fetchSnapshot(options: TunnelOptions): Promise<SourceSnapshot> {
  const response = await request("/v1/snapshot", "GET", options);
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return await response.json() as SourceSnapshot;
}

export async function fetchCockpitBackend(path: string, options: TunnelOptions): Promise<unknown> {
  const response = await request(path, "GET", options);
  if (response.status === 404) return null;
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return response.json();
}

export async function postCockpitBackend(
  path: string,
  body: Record<string, unknown>,
  options: TunnelOptions,
): Promise<unknown> {
  const response = await request(path, "POST", options, body);
  if (!response.ok) throw new TunnelUnreachable(`upstream ${response.status}`);
  return response.json();
}

export function _headersFor(options: TunnelOptions, contentType = false): Record<string, string> {
  return {
    accept: "application/json",
    authorization: `Bearer ${options.bearer}`,
    ...(contentType ? { "content-type": "application/json" } : {}),
  };
}
