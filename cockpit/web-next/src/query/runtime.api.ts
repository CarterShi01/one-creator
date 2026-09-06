import type { ProjectWorkspaceMutation, RuntimeCenterPage, RuntimeRunnerMutation } from "@oc/contract/runtime-center";
import { apiClient } from "./api-client";

export const runtimeApi = {
  center: (signal?: AbortSignal) => apiClient.get<RuntimeCenterPage>("/runtime-center", signal),
  runner: (request: RuntimeRunnerMutation) => apiClient.request<Record<string, unknown>>(
    request.action === "create" ? "/runtime/runners" : `/runtime/runners/${encodeURIComponent(request.runner_ref)}`,
    { method: request.action === "create" ? "POST" : "PATCH", headers: { "content-type": "application/json" }, body: JSON.stringify(request) },
  ),
  automation: (project: string, request: { readonly enabled: boolean; readonly max_concurrency?: number; readonly default_runner_ref?: string; readonly expected_revision?: number }) =>
    apiClient.request<Record<string, unknown>>(`/projects/${encodeURIComponent(project)}/automation`, {
      method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
    }),
  workspace: (request: ProjectWorkspaceMutation) => apiClient.request<Record<string, unknown>>(
    `/projects/${encodeURIComponent(request.project)}/workspace`,
    { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify(request) },
  ),
};
