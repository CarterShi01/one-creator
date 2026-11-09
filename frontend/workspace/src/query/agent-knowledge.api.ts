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
  putBinding: (request: SyncBindingRequest) => post<{ readonly binding: SyncBinding }>(
    "/v1/reconciliation/binding", request as unknown as Readonly<Record<string, unknown>>,
  ),
  setBindingState: (bindingRef: string, state: SyncBinding["state"], expectedRevision: number) =>
    post<{ readonly binding: SyncBinding }>(
      "/v1/reconciliation/binding/state",
      { state, expected_revision: expectedRevision, binding_ref: bindingRef },
    ),
  triggerBinding: (bindingRef: string, occurrenceId: string) => post<ReconciliationRun>(
    "/v1/reconciliation/binding/trigger",
    { occurrence_id: occurrenceId, binding_ref: bindingRef },
  ),
};
