/** Private Panel → OC App Conversation host-adapter client. */
export class ConversationApiUnreachable extends Error {
  constructor(readonly detail: string) { super(`conversation api unreachable: ${detail}`); this.name = "ConversationApiUnreachable"; }
}
export interface ConversationApiOptions { url: string; token: string; timeoutMs: number; }
export function conversationApiOptions(env: NodeJS.ProcessEnv = process.env): ConversationApiOptions {
  const token = env.OC_CONVERSATION_API_TOKEN?.trim() ?? "";
  if (token && !/^[A-Za-z0-9_-]{20,256}$/.test(token)) throw new Error("OC_CONVERSATION_API_TOKEN 形状非法");
  return { url: (env.OC_CONVERSATION_API_URL ?? "").replace(/\/+$/, ""), token, timeoutMs: Number(env.OC_CONVERSATION_API_TIMEOUT_MS ?? 10_000) };
}
export function conversationApiEnabled(options: ConversationApiOptions): boolean { return Boolean(options.url && options.token); }
export async function conversationRequest(path: string, method: "GET" | "POST" | "DELETE", options: ConversationApiOptions,
  principal: string, body?: Record<string, unknown>): Promise<Record<string, unknown>> {
  if (!conversationApiEnabled(options)) throw new ConversationApiUnreachable("OC_CONVERSATION_API_URL 或 OC_CONVERSATION_API_TOKEN 未配置");
  const controller = new AbortController(), timer = setTimeout(() => controller.abort(), options.timeoutMs);
  try {
    const response = await fetch(`${options.url}${path}`, { method, signal: controller.signal,
      headers: { accept: "application/json", authorization: `Bearer ${options.token}`, "x-oc-principal": principal,
        ...(body ? { "content-type": "application/json" } : {}) }, ...(body ? { body: JSON.stringify(body) } : {}) });
    const value: unknown = await response.json().catch(() => ({}));
    const result = value != null && typeof value === "object" && !Array.isArray(value) ? value as Record<string, unknown> : {};
    if (!response.ok) { const error = new Error(String(result.error ?? `upstream ${response.status}`)); (error as Error & { status?: number }).status = response.status; throw error; }
    return result;
  } catch (error) {
    if ((error as Error)?.name === "AbortError" || (error as Error)?.name === "TypeError") throw new ConversationApiUnreachable((error as Error)?.name === "AbortError" ? "timeout" : "connect failed");
    throw error;
  } finally { clearTimeout(timer); }
}
