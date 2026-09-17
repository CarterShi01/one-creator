import type { AssistantEvent, AssistantRun, AssistantApprovalChoice, AssistantMessageMode } from "@oc/contract/assistant";
import type { AutomationPage } from "@oc/contract/experience";
import type { CronActionRequest, CronJobDetail, CronRunDetail, CronRunPage } from "@oc/contract/cron";
import type { AuditStatus } from "@oc/contract/receipt";
import { CockpitApiError, apiErrorKind } from "@cockpit/frontend-core";
import { apiClient } from "./api-client";

export interface AssistantCapabilities { readonly ok?: boolean; readonly resident?: boolean; readonly resident_id?: string; readonly capabilities?: Record<string, unknown>; readonly [key: string]: unknown; }
export interface CronActionResult { readonly ok: true; readonly status: string | null; readonly job: unknown; readonly audit?: AuditStatus; }

function conversationApi(prefix: "/assistant" | "/notebook-assistant") {
  return {
    capabilities: (signal?: AbortSignal) => apiClient.get<AssistantCapabilities>(`${prefix}/capabilities`, signal),
    sessions: (signal?: AbortSignal) => apiClient.get<Record<string, unknown>>(`${prefix}/sessions`, signal),
    session: (id: string, signal?: AbortSignal) => apiClient.get<Record<string, unknown>>(`${prefix}/sessions/${encodeURIComponent(id)}`, signal),
    start: (message: string, sessionId?: string, contextRef?: string) => apiClient.request<AssistantRun>(`${prefix}/turns`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ message, ...(sessionId ? { session_id: sessionId } : {}), ...(contextRef ? { context_ref: contextRef } : {}) }) }),
    run: (id: string, signal?: AbortSignal) => apiClient.get<AssistantRun>(`${prefix}/runs/${encodeURIComponent(id)}`, signal),
    stop: (id: string) => apiClient.request<Record<string, unknown>>(`${prefix}/runs/${encodeURIComponent(id)}/stop`, { method: "POST", headers: { "content-type": "application/json" }, body: "{}" }),
    approve: (id: string, approvalId: string, choice: AssistantApprovalChoice) => apiClient.request<Record<string, unknown>>(`${prefix}/runs/${encodeURIComponent(id)}/approval`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ approval_id: approvalId, choice }) }),
    clarify: (id: string, clarificationId: string, response: string) => apiClient.request<Record<string, unknown>>(`${prefix}/runs/${encodeURIComponent(id)}/clarification`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ clarification_id: clarificationId, response }) }),
    message: (id: string, message: string, mode: AssistantMessageMode, contextRef?: string) => apiClient.request<Record<string, unknown>>(`${prefix}/runs/${encodeURIComponent(id)}/messages`, { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ message, mode, ...(contextRef ? { context_ref: contextRef } : {}) }) }),
  };
}

export const notebookAssistantApi = conversationApi("/notebook-assistant");
export const assistantApi = {
  ...conversationApi("/assistant"),
  automation: (signal?: AbortSignal) => apiClient.get<AutomationPage>("/automation", signal),
  cronJob: (id: string, signal?: AbortSignal) => apiClient.get<CronJobDetail>(`/cron/job/${encodeURIComponent(id)}`, signal),
  cronRuns: (id: string, signal?: AbortSignal) => apiClient.get<CronRunPage>(`/cron/job/${encodeURIComponent(id)}/runs?offset=0&limit=50`, signal),
  cronOutput: (id: string, filename: string, signal?: AbortSignal) => apiClient.get<CronRunDetail>(`/cron/job/${encodeURIComponent(id)}/run/${encodeURIComponent(filename)}`, signal),
  cronAction: (request: CronActionRequest) => apiClient.request<CronActionResult>("/cron/action", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request) }),
};

export async function streamAssistantEvents(runId: string, cursor: string | null, signal: AbortSignal, onEvent: (event: AssistantEvent) => void, namespace: "assistant" | "notebook-assistant" = "assistant"): Promise<void> {
  const base = import.meta.env.VITE_API_BASE ?? "/api";
  const query = cursor ? `?cursor=${encodeURIComponent(cursor)}` : "";
  let response: Response;
  try {
    response = await fetch(`${base}/${namespace}/runs/${encodeURIComponent(runId)}/events${query}`, { credentials: "same-origin", headers: { accept: "text/event-stream" }, signal });
  } catch (error) {
    if (signal.aborted) return;
    throw new CockpitApiError(0, "network", error instanceof Error ? error.message : "连不上助理事件流", true);
  }
  if (!response.ok) throw new CockpitApiError(response.status, apiErrorKind(response.status), `助理事件流返回 HTTP ${response.status}`, response.status >= 500);
  if (!response.body) throw new CockpitApiError(502, "server", "助理事件流没有响应体", true);
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let pending = "";
  const consume = (frame: string) => {
    const data = frame.split("\n").filter((line) => line.startsWith("data:")).map((line) => line.slice(5).trimStart()).join("\n");
    if (!data) return;
    try { onEvent(JSON.parse(data) as AssistantEvent); } catch { onEvent({ event: "message.raw", payload: { invalid_json: true } }); }
  };
  while (true) {
    const { done, value } = await reader.read();
    pending += decoder.decode(value, { stream: !done }).replace(/\r\n/g, "\n");
    let boundary = pending.indexOf("\n\n");
    while (boundary >= 0) { consume(pending.slice(0, boundary)); pending = pending.slice(boundary + 2); boundary = pending.indexOf("\n\n"); }
    if (done) { if (pending.trim()) consume(pending); break; }
  }
}
