/** Private Panel → native OC App Schedule adapter. */
export class ScheduleApiUnreachable extends Error { constructor(readonly detail: string) { super(detail); this.name = "ScheduleApiUnreachable"; } }
export interface ScheduleApiOptions { url: string; token: string; timeoutMs: number; }
export function scheduleApiOptions(env: NodeJS.ProcessEnv = process.env): ScheduleApiOptions {
  const token = env.OC_SCHEDULE_API_TOKEN?.trim() ?? "";
  if (token && !/^[A-Za-z0-9_-]{20,256}$/.test(token)) throw new Error("OC_SCHEDULE_API_TOKEN 形状非法");
  return { url: (env.OC_SCHEDULE_API_URL ?? "").replace(/\/+$/, ""), token, timeoutMs: Number(env.OC_SCHEDULE_API_TIMEOUT_MS ?? 15_000) };
}
export async function scheduleRequest(operation: string, args: Record<string, unknown>, opts: ScheduleApiOptions, principal: string): Promise<Record<string, unknown>> {
  if (!opts.url || !opts.token) throw new ScheduleApiUnreachable("Schedule API 未配置");
  const abort = new AbortController(), timer = setTimeout(() => abort.abort(), opts.timeoutMs);
  try {
    const response = await fetch(`${opts.url}/v1/schedule/${operation}`, { method: "POST", signal: abort.signal,
      headers: { accept: "application/json", "content-type": "application/json", authorization: `Bearer ${opts.token}`, "x-oc-principal": principal, "x-oc-founder": "1" }, body: JSON.stringify(args) });
    const value: unknown = await response.json().catch(() => ({}));
    const result = value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
    if (!response.ok) { const error = new Error(String(result.error ?? `upstream ${response.status}`)); (error as Error & { status?: number }).status = response.status; throw error; }
    return result;
  } catch (error) {
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") throw new ScheduleApiUnreachable("Schedule API 不可达");
    throw error;
  } finally { clearTimeout(timer); }
}
