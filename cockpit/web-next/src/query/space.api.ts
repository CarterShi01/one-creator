import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { MemoryBody } from "@/query/space.types";
import type { TaskBoardColumnPage, TaskContextView, TaskDagPage, TaskMutationRequest } from "@oc/contract/task";
import type { SessionCandidatePage, TaskExecutionView } from "@oc/contract/task-execution";
import { apiClient } from "./api-client";

const projectPath = (project: string) => `/projects/${encodeURIComponent(project)}`;
const taskPath = (project: string, taskId: string) => `${projectPath(project)}/tasks/${encodeURIComponent(taskId)}`;

export const spaceApi = {
  page: (signal?: AbortSignal) => apiClient.get<SpacePage>("/space", signal),
  index: (kind: "projects" | "goals", area: string, status: string,
          query: string, cursor: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ kind, limit: "30" });
    if (area) params.set("area", area); if (status) params.set("status", status);
    if (query) params.set("q", query); if (cursor) params.set("cursor", cursor);
    return apiClient.get<SpaceIndexPage>(`/space-index?${params.toString()}`, signal);
  },
  resource: (kind: "area" | "goal" | "project" | "role" | "team-resource" | "infra", id: string, signal?: AbortSignal) =>
    apiClient.get<ResourcePage>(`/space/${kind}/${encodeURIComponent(id)}`, signal),
  task: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<import("@oc/contract/task").ProjectTask>(taskPath(project, taskId), signal),
  taskColumn: (status: string, project: string, query: string, cursor: string,
               signal?: AbortSignal) => {
    const params = new URLSearchParams({ status, limit: "20" });
    if (project) params.set("project", project);
    if (query) params.set("q", query);
    if (cursor) params.set("cursor", cursor);
    return apiClient.get<TaskBoardColumnPage>(`/tasks/board?${params.toString()}`, signal);
  },
  taskDag: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskDagPage>(`/tasks/dag?project=${encodeURIComponent(project)}&task=${encodeURIComponent(taskId)}`, signal),
  mutateTask: (project: string, request: TaskMutationRequest) => apiClient.request<unknown>(`${projectPath(project)}/tasks`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
  execution: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskExecutionView>(`${taskPath(project, taskId)}/execution`, signal),
  context: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskContextView>(`${taskPath(project, taskId)}/context`, signal),
  candidates: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<SessionCandidatePage>(`${taskPath(project, taskId)}/session-candidates`, signal),
  createSession: (project: string, taskId: string, body: {
    request_id: string; provider_agent_ref: string; dispatch_initial: boolean; initial_message?: string;
  }) => apiClient.request<unknown>(`${taskPath(project, taskId)}/sessions`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body),
  }),
  attachSession: (project: string, taskId: string, providerSessionRef: string) =>
    apiClient.request<unknown>(`${taskPath(project, taskId)}/sessions/attach`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ request_id: crypto.randomUUID(), provider_session_ref: providerSessionRef }),
    }),
  releaseSession: (bindingId: string, expectedRevision: number) => apiClient.request<unknown>(
    `/task-session-bindings/${encodeURIComponent(bindingId)}`,
    { method: "DELETE", headers: { "content-type": "application/json" }, body: JSON.stringify({ expected_revision: expectedRevision }) },
  ),
  controlAttempt: (attemptId: string, action: "takeover" | "return", expectedRevision: number) =>
    apiClient.request<unknown>(`/attempts/${encodeURIComponent(attemptId)}/${action}`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ expected_revision: expectedRevision }),
    }),
  memory: (ref: string, signal?: AbortSignal) =>
    apiClient.get<MemoryBody>(`/memory/read?ref=${encodeURIComponent(ref)}&byte_budget=65536`, signal),
  intent: (ref: string, signal?: AbortSignal) =>
    apiClient.get<MemoryBody>(`/project-intent/read?ref=${encodeURIComponent(ref)}&byte_budget=65536`, signal),
};
