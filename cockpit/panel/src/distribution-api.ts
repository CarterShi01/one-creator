/** Private Panel → Distribution Hand-admission client. */
export class DistributionApiUnreachable extends Error {
  constructor(readonly detail: string) { super(`distribution api unreachable: ${detail}`); }
}
export interface DistributionApiOptions { url: string; token: string; timeoutMs: number; principal?: string; }
export function distributionApiOptions(env: NodeJS.ProcessEnv = process.env): DistributionApiOptions {
  return { url: (env.OC_DISTRIBUTION_API_URL ?? "").replace(/\/+$/, ""),
    token: env.OC_DISTRIBUTION_API_TOKEN?.trim() ?? "", timeoutMs: Number(env.OC_DISTRIBUTION_API_TIMEOUT_MS ?? 10_000) };
}
export async function distributionRequest(path: string, method: "POST" | "DELETE", options: DistributionApiOptions,
  body?: Record<string, unknown>): Promise<Record<string, unknown>> {
  if (!options.url || !options.token) throw new DistributionApiUnreachable("Distribution API 未配置");
  const ac = new AbortController(), timer = setTimeout(() => ac.abort(), options.timeoutMs);
  try {
    const response = await fetch(`${options.url}${path}`, { method, signal: ac.signal, headers: {
      accept: "application/json", authorization: `Bearer ${options.token}`,
      ...(body ? { "content-type": "application/json" } : {}),
      ...(options.principal ? { "x-oc-principal": options.principal } : {}),
    }, ...(body ? { body: JSON.stringify(body) } : {}) });
    const value: unknown = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(value && typeof value === "object" && "error" in value ? String((value as { error: unknown }).error) : `upstream ${response.status}`);
    return value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
  } catch (error) {
    if ((error as Error).name === "AbortError" || (error as Error).name === "TypeError") throw new DistributionApiUnreachable("connect failed");
    throw error;
  } finally { clearTimeout(timer); }
}
