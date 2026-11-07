import type { AutomationRunnerView, ProjectAutomationReadinessView, ProjectSessionStartReceipt, ProjectSessionStartRequest, RuntimeCenterPage, RuntimeRunnerMutation, WorkspaceInstancePage } from "@oc/contract/runtime-center";
import { apiClient } from "./api-client";

export const runtimeApi = {
  center: (signal?: AbortSignal, cursor = "") => apiClient.get<RuntimeCenterPage>(
    `/runtime-center?limit=50${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`, signal,
  ),
  archiveSession: (sessionRef: string, archived = true) => apiClient.request<Record<string, unknown>>(
    `/runtime/sessions/${encodeURIComponent(sessionRef)}/archive`,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ archived }) },
  ),
  startProjectSession: (request: ProjectSessionStartRequest) => apiClient.request<ProjectSessionStartReceipt>(
    "/runtime/project-sessions",
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request) },
  ),
  workspaces: (project: string, signal?: AbortSignal) => apiClient.get<WorkspaceInstancePage>(
    `/runtime/workspaces?project=${encodeURIComponent(project)}`, signal,
  ),
  runner: (request: RuntimeRunnerMutation) => apiClient.request<Record<string, unknown>>(
    request.action === "create" ? "/runtime/runners" : `/runtime/runners/${encodeURIComponent(request.runner_ref)}`,
    { method: request.action === "create" ? "POST" : "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(request) },
  ),
  runnerProbe: (runnerRef: string) => apiClient.get<{ readonly runner: AutomationRunnerView; readonly ready: boolean }>(
    `/runtime/runners/${encodeURIComponent(runnerRef)}/probe`,
  ),
  projectReadiness: (project: string, signal?: AbortSignal) => apiClient.get<ProjectAutomationReadinessView>(
    `/projects/${encodeURIComponent(project)}/automation-readiness`, signal,
  ),
  automation: (project: string, request: { readonly enabled: boolean; readonly max_concurrency?: number; readonly default_runner_ref?: string; readonly expected_revision?: number }) =>
    apiClient.request<Record<string, unknown>>(`/projects/${encodeURIComponent(project)}/automation`, {
      method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
    }),
};
