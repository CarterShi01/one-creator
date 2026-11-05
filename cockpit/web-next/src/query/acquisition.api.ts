import type { AcquisitionResult, AcquisitionSourcesResult, AcquisitionSummary } from "@oc/contract/team-acquisition";
import { apiClient } from "./api-client";

const root = "/team/ops/";
async function post(operation: string, body: unknown): Promise<AcquisitionResult> {
  return apiClient.request<AcquisitionResult>(root + operation, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  });
}
export const acquisitionKeys = {
  all: ["team-acquisitions"] as const,
  sources: ["team-acquisitions", "sources"] as const,
  list: ["team-acquisitions", "list"] as const,
  task: (id: string) => ["team-acquisitions", "task", id] as const,
  assistantStatus: ["team-acquisitions", "assistant-status"] as const,
  assistantSession: (id: string) => ["team-acquisitions", "assistant-session", id] as const,
  assistantRun: (id: string) => ["team-acquisitions", "assistant-run", id] as const,
};
export const acquisitionApi = {
  sources: (signal?: AbortSignal) => apiClient.get<AcquisitionSourcesResult>(root + "acquisition-sources", signal),
  list: (signal?: AbortSignal) => apiClient.get<{ tasks: readonly AcquisitionSummary[] }>(root + "acquisitions", signal),
  get: (id: string, signal?: AbortSignal) => apiClient.get<AcquisitionResult>(root + "acquisition?task_id=" + encodeURIComponent(id), signal),
  create: (brief: string, target_role: string, goal: string, title: string) => post("acquisitions", { brief, target_role, goal, title }),
  start: (brief: string, target_role: string, request_key: string) => post("acquisitions/start", { brief, target_role, request_key }),
  control: (task_id: string, action: "pause" | "resume", expected_revision: number, controller_generation: number) => post("acquisition/control", { task_id, action, expected_revision, controller_generation }),
  search: (task_id: string, query: string, sources: readonly string[], kind: string) => post("acquisition/search", { task_id, query, sources, kind }),
  import: (task_id: string, url: string, kind: string) => post("acquisition/import", { task_id, url, kind }),
  stage: (task_id: string, candidate_id: string, component_id = "") => post("acquisition/stage", { task_id, candidate_id, component_id }),
  check: (task_id: string, candidate_id: string) => post("acquisition/check", { task_id, candidate_id }),
  promote: (task_id: string, candidate_id: string, name: string, body: string, evidence: string) => post("acquisition/promote", { task_id, candidate_id, name, body, evidence }),
};
