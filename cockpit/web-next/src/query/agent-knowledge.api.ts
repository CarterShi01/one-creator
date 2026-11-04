import type {
  AgentKnowledgePage,
  ReconciliationDecisionRequest,
  ReconciliationRequest,
  ReconciliationRun,
  SyncBinding,
  SyncBindingRequest,
} from "@oc/contract/agent-knowledge";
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
    `/agent-knowledge?limit=100${agentRef ? `&agent_ref=${encodeURIComponent(agentRef)}` : ""}`,
    signal,
  ),
  run: (runRef: string, signal?: AbortSignal) => apiClient.get<ReconciliationRun>(
    `/agent-knowledge/runs/${encodeURIComponent(runRef)}`, signal,
  ),
  request: (request: ReconciliationRequest) => post<ReconciliationRun>(
    "/agent-knowledge/reconciliations", request as unknown as Readonly<Record<string, unknown>>,
  ),
  decide: (runRef: string, request: ReconciliationDecisionRequest) => post<ReconciliationRun>(
    `/agent-knowledge/runs/${encodeURIComponent(runRef)}/decision`,
    request as unknown as Readonly<Record<string, unknown>>,
  ),
  resume: (runRef: string, planDigest: string) => post<ReconciliationRun>(
    `/agent-knowledge/runs/${encodeURIComponent(runRef)}/resume`, { plan_digest: planDigest },
  ),
  putBinding: (request: SyncBindingRequest) => post<{ readonly binding: SyncBinding }>(
    "/agent-knowledge/bindings", request as unknown as Readonly<Record<string, unknown>>,
  ),
  setBindingState: (bindingRef: string, state: SyncBinding["state"], expectedRevision: number) =>
    post<{ readonly binding: SyncBinding }>(
      `/agent-knowledge/bindings/${encodeURIComponent(bindingRef)}/state`,
      { state, expected_revision: expectedRevision },
    ),
  triggerBinding: (bindingRef: string, occurrenceId: string) => post<ReconciliationRun>(
    `/agent-knowledge/bindings/${encodeURIComponent(bindingRef)}/trigger`,
    { occurrence_id: occurrenceId },
  ),
};
