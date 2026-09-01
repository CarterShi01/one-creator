import type { CockpitOverview } from "@oc/contract/experience";
import { apiClient } from "./api-client";

export interface TriageState {
  readonly ok: true;
  readonly revision: number;
  readonly marks: Readonly<Record<string, { readonly state: "done" | "snoozed"; readonly until?: number }>>;
}

export const todayApi = {
  overview: (signal?: AbortSignal) => apiClient.get<CockpitOverview>("/overview", signal),
  triage: (signal?: AbortSignal) => apiClient.get<TriageState>("/triage", signal),
  mark: (messageId: string, state: "done" | "snoozed") => apiClient.request<TriageState>("/triage", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ operation: "mark", message_id: messageId, state }),
  }),
  restore: (messageId: string) => apiClient.request<TriageState>("/triage", {
    method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ operation: "restore", message_id: messageId }),
  }),
};
