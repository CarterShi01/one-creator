import type {
  AgentKnowledgePage,
  ReconciliationDecisionRequest,
  ReconciliationRequest,
  ReconciliationRun,
} from "@oc/contract/agent-knowledge";
import type { AgentSelfDescription, AgentSessionPage } from "@oc/contract/agent-records";
import { apiClient } from "./api-client";

function post<TResult>(path: string, body: Readonly<Record<string, unknown>>): Promise<TResult> {
  return apiClient.request<TResult>(path, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify(body),
  });
}

export const agentKnowledgeApi = {
  overview: (agentRef = "", signal?: AbortSignal) => apiClient.get<AgentKnowledgePage>(
    `/v1/reconciliation/overview?limit=100${agentRef ? `&agent_ref=${encodeURIComponent(agentRef)}` : ""}`,
    signal,
  ),
  run: (runRef: string, signal?: AbortSignal) => apiClient.get<ReconciliationRun>(
    `/v1/reconciliation/run?run_ref=${encodeURIComponent(runRef)}`, signal,
  ),
  request: (request: ReconciliationRequest) => post<ReconciliationRun>(
    "/v1/reconciliation/request", request as unknown as Readonly<Record<string, unknown>>,
  ),
  decide: (runRef: string, request: ReconciliationDecisionRequest) => post<ReconciliationRun>(
    "/v1/reconciliation/decision",
    { ...(request as unknown as Readonly<Record<string, unknown>>), run_ref: runRef },
  ),
  resume: (runRef: string, planDigest: string) => post<ReconciliationRun>(
    "/v1/reconciliation/resume", { plan_digest: planDigest, run_ref: runRef },
  ),
  /** Session records, newest first; one Agent's when `clientId` is given (its roster `client_id`). */
  sessions: (clientId = "", signal?: AbortSignal, limit = 50) => apiClient.get<AgentSessionPage>(
    `/v1/reconciliation/sessions?limit=${limit}${clientId ? `&client_id=${encodeURIComponent(clientId)}` : ""}`,
    signal,
  ),
  /** One Agent's self-description page (「会什么」「连着什么」). */
  selfDescription: (clientId: string, signal?: AbortSignal) => apiClient.get<AgentSelfDescription>(
    `/v1/agent/self?client_id=${encodeURIComponent(clientId)}`, signal,
  ),
};
