/** Private Panel → OC App Account host-adapter client. */
export class AccountApiUnreachable extends Error {
  constructor(readonly detail: string) { super(`account api unreachable: ${detail}`); this.name = "AccountApiUnreachable"; }
}
export interface AccountApiOptions { url: string; token: string; timeoutMs: number; principal?: string; }
export function accountApiOptions(env: NodeJS.ProcessEnv = process.env): AccountApiOptions {
  const token = env.OC_ACCOUNT_API_TOKEN?.trim() ?? "";
  if (token && !/^[A-Za-z0-9_-]{20,256}$/.test(token)) throw new Error("OC_ACCOUNT_API_TOKEN 形状非法");
  return { url: (env.OC_ACCOUNT_API_URL ?? "").replace(/\/+$/, ""), token, timeoutMs: Number(env.OC_ACCOUNT_API_TIMEOUT_MS ?? 10_000) };
}
export function accountApiEnabled(options: AccountApiOptions): boolean { return Boolean(options.url && options.token); }
function detail(error: unknown): string {
  if ((error as Error)?.name === "AbortError") return "timeout";
  const code = (error as { cause?: { code?: unknown } })?.cause?.code;
  return typeof code === "string" ? `connect failed (${code})` : `connect failed (${(error as Error)?.name || "unknown"})`;
}
export async function accountRequest(path: string, method: "GET" | "POST", options: AccountApiOptions,
  body?: Record<string, unknown>): Promise<Record<string, unknown>> {
  if (!accountApiEnabled(options)) throw new AccountApiUnreachable("OC_ACCOUNT_API_URL 或 OC_ACCOUNT_API_TOKEN 未配置");
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), options.timeoutMs);
  try {
    const response = await fetch(`${options.url}${path}`, { method, signal: controller.signal,
      headers: { accept: "application/json", authorization: `Bearer ${options.token}`,
        ...(body ? { "content-type": "application/json" } : {}), ...(options.principal ? { "x-oc-principal": options.principal } : {}) },
      ...(body ? { body: JSON.stringify(body) } : {}) });
    const value: unknown = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(value && typeof value === "object" && "error" in value ? String((value as { error: unknown }).error) : `upstream ${response.status}`);
    return value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
  } catch (error) {
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") throw new AccountApiUnreachable(detail(error));
    throw error;
  } finally { clearTimeout(timer); }
}
