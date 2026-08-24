/** Agent Run domain client through the single OC App facade. */
export class AgentRunsUnreachable extends Error {
  constructor(readonly detail: string) {
    super(`agent runs unreachable: ${detail}`);
    this.name = "AgentRunsUnreachable";
  }
}

export interface AgentRunOptions { appUrl: string; bearer: string; timeoutMs: number; }

export function agentRunOptions(env: NodeJS.ProcessEnv = process.env): AgentRunOptions {
  return {
    appUrl: (env.OC_APP_BASE_URL ?? "").replace(/\/+$/, ""),
    bearer: "",
    timeoutMs: Number(env.OC_AGENT_RUN_TIMEOUT_MS ?? 15_000),
  };
}

async function request(
  path: string,
  method: "GET" | "POST",
  options: AgentRunOptions,
  payload?: Record<string, unknown>,
): Promise<unknown> {
  if (!options.appUrl || !options.bearer) throw new AgentRunsUnreachable("OC_APP_BASE_URL 或 bearer 未配置");
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), options.timeoutMs);
  try {
    const response = await fetch(`${options.appUrl}${path}`, {
      method,
      signal: controller.signal,
      headers: {
        accept: "application/json",
        authorization: `Bearer ${options.bearer}`,
        ...(payload ? { "content-type": "application/json" } : {}),
      },
      ...(payload ? { body: JSON.stringify(payload) } : {}),
    });
    const body: unknown = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(`upstream ${response.status}`);
    return body;
  } catch (error) {
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") {
      throw new AgentRunsUnreachable((error as Error)?.name === "AbortError" ? "timeout" : "connect failed");
    }
    throw error;
  } finally {
    clearTimeout(timer);
  }
}

export const startAgentRun = (body: Record<string, unknown>, options: AgentRunOptions) =>
  request("/v1/agent-runs", "POST", options, body);
export const observeAgentRun = (id: string, cursor: string | null, options: AgentRunOptions) =>
  request(`/v1/agent-runs/${encodeURIComponent(id)}/events${cursor ? `?cursor=${encodeURIComponent(cursor)}` : ""}`, "GET", options);
export const getAgentRun = (id: string, options: AgentRunOptions) =>
  request(`/v1/agent-runs/${encodeURIComponent(id)}`, "GET", options);
export const controlAgentRun = (
  id: string,
  operation: "cancel" | "approval" | "clarify" | "message",
  body: Record<string, unknown>,
  options: AgentRunOptions,
) => request(`/v1/agent-runs/${encodeURIComponent(id)}/${operation}`, "POST", options, body);
