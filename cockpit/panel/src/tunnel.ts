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

/** The private service answered, but rejected the request.
 *
 * This is deliberately not a TunnelUnreachable: a CAS conflict, permission
 * denial, or domain validation result is a trustworthy authority response.
 * Turning it into 503 tells a person to retry a network call that succeeded
 * and hides the actual remedy (refresh, ask the owner, or fix the input).
 */
export class TunnelRejected extends Error {
  status: number;
  detail: unknown;

  constructor(status: number, detail: unknown) {
    const object = detail != null && typeof detail === "object" && !Array.isArray(detail)
      ? detail as Record<string, unknown> : {};
    const message = typeof object.detail === "string" ? object.detail
      : typeof object.error === "string" ? object.error
      : typeof detail === "string" ? detail
      : `upstream ${status}`;
    super(message);
    this.name = "TunnelRejected";
    this.status = status;
    this.detail = detail;
  }
}

async function rejection(response: Response): Promise<TunnelRejected> {
  const text = await response.text().catch(() => "");
  let detail: unknown = text;
  if (text) {
    try {
      detail = JSON.parse(text);
    } catch {
      detail = text.slice(0, 500);
    }
  }
  return new TunnelRejected(response.status, detail);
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

export async function fetchOcApp(path: string, options: TunnelOptions): Promise<unknown> {
  const response = await request(path, "GET", options);
  if (response.status === 404) return null;
  if (!response.ok) throw await rejection(response);
  return response.json();
}

export async function postOcApp(
  path: string,
  body: Record<string, unknown>,
  options: TunnelOptions,
): Promise<unknown> {
  const response = await request(path, "POST", options, body);
  if (!response.ok) throw await rejection(response);
  return response.json();
}

export function _headersFor(options: TunnelOptions, contentType = false): Record<string, string> {
  return {
    accept: "application/json",
    authorization: `Bearer ${options.bearer}`,
    ...(contentType ? { "content-type": "application/json" } : {}),
  };
}
