/** Private Cockpit → Runner relay client.
 *
 * Business reads/writes use the OC App Contexture surface.  This client is
 * intentionally limited to provider-run lifecycle operations, because only
 * Runner may consume Hermes' single-consumer SSE event stream.
 */
export class RunnerRelayUnreachable extends Error {
  constructor(readonly detail: string) { super(`runner relay unreachable: ${detail}`); this.name = "RunnerRelayUnreachable"; }
}

export interface RunnerRelayOptions { url: string; token: string; timeoutMs: number; principal?: string; }

export function runnerRelayOptions(env: NodeJS.ProcessEnv = process.env): RunnerRelayOptions {
  const token = env.OC_RUNNER_RELAY_TOKEN?.trim() ?? "";
  if (token && !/^[A-Za-z0-9_-]{20,256}$/.test(token)) throw new Error("OC_RUNNER_RELAY_TOKEN 形状非法");
  return { url: (env.OC_RUNNER_RELAY_URL ?? "").replace(/\/+$/, ""), token, timeoutMs: Number(env.OC_RUNNER_RELAY_TIMEOUT_MS ?? 15_000) };
}

export function runnerRelayEnabled(opts: RunnerRelayOptions): boolean { return Boolean(opts.url && opts.token); }

function failure(error: unknown): string {
  if ((error as Error)?.name === "AbortError") return "timeout";
  const code = (error as { cause?: { code?: unknown } })?.cause?.code;
  return typeof code === "string" ? `connect failed (${code})` : `connect failed (${(error as Error)?.name || "unknown"})`;
}

async function request(path: string, method: "GET" | "POST", opts: RunnerRelayOptions,
  payload?: Record<string, unknown>, timeoutMs?: number): Promise<unknown> {
  if (!runnerRelayEnabled(opts)) throw new RunnerRelayUnreachable("OC_RUNNER_RELAY_URL 或 OC_RUNNER_RELAY_TOKEN 未配置");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs ?? opts.timeoutMs);
  try {
    const response = await fetch(`${opts.url}${path}`, {
      method, signal: controller.signal,
      headers: { accept: "application/json", authorization: `Bearer ${opts.token}`,
        ...(payload ? { "content-type": "application/json" } : {}),
        ...(opts.principal ? { "x-oc-principal": opts.principal } : {}) },
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    });
    const body: unknown = await response.json().catch(() => ({}));
    if (!response.ok) {
      const detail = body && typeof body === "object" && "detail" in body ? String((body as { detail: unknown }).detail) : `upstream ${response.status}`;
      throw new Error(detail);
    }
    return body;
  } catch (error) {
    if (error instanceof RunnerRelayUnreachable) throw error;
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") throw new RunnerRelayUnreachable(failure(error));
    throw error;
  } finally { clearTimeout(timer); }
}

export const startAgentRun = (body: Record<string, unknown>, opts: RunnerRelayOptions) => request("/v1/agent-runs", "POST", opts, body);
export const observeAgentRun = (runId: string, cursor: string | null, opts: RunnerRelayOptions) =>
  request(`/v1/agent-runs/${encodeURIComponent(runId)}/events${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, "GET", opts);
export const getAgentRun = (runId: string, opts: RunnerRelayOptions) => request(`/v1/agent-runs/${encodeURIComponent(runId)}`, "GET", opts);
export const controlAgentRun = (runId: string, operation: "cancel" | "approval" | "clarify" | "message", body: Record<string, unknown>, opts: RunnerRelayOptions) =>
  request(`/v1/agent-runs/${encodeURIComponent(runId)}/${operation}`, "POST", opts, body);
