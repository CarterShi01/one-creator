import type {
  ResidentAutomation,
  ResidentAutomationActionRequest,
  ResidentAutomationActionResult,
  ResidentAutomationPage,
  ResidentConnectionsPage,
  ResidentRunOutput,
  ResidentRunPage,
} from "@oc/contract/resident";
import { apiClient } from "./api-client";

export const residentApi = {
  automations: (signal?: AbortSignal) => apiClient.get<ResidentAutomationPage>("/resident/automations", signal),
  automation: (ref: string, signal?: AbortSignal) => apiClient.get<ResidentAutomation>(`/resident/automation?ref=${encodeURIComponent(ref)}`, signal),
  runs: (automationRef: string, signal?: AbortSignal) => apiClient.get<ResidentRunPage>(`/resident/automation-runs?automation_ref=${encodeURIComponent(automationRef)}`, signal),
  runOutput: (runRef: string, outputRef = "primary", signal?: AbortSignal) => apiClient.get<ResidentRunOutput>(`/resident/automation-run-output?run_ref=${encodeURIComponent(runRef)}&output_ref=${encodeURIComponent(outputRef)}`, signal),
  connections: (signal?: AbortSignal) => apiClient.get<ResidentConnectionsPage>("/resident/connections", signal),
  automationAction: (request: ResidentAutomationActionRequest) => apiClient.request<ResidentAutomationActionResult>("/resident/automation/action", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
};
