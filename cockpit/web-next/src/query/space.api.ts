import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { TaskBoardColumnPage, TaskContextView, TaskDagPage, TaskMutationRequest, TaskRecordPage } from "@oc/contract/task";
import type { SessionCandidatePage, TaskExecutionView } from "@oc/contract/task-execution";
import type { ProjectDocumentBody, ProjectDocumentGenre, ProjectDocumentListing,
  ProjectDocumentPolicy, ProjectDocumentPolicyView, ProjectDocumentTarget,
  ProjectResourceMutation, ProjectResourceSearch } from "@oc/contract/project-documents";
import type { KnowledgePromotionDetail, KnowledgePromotionPage } from "@oc/contract/project-knowledge";
import { apiClient } from "./api-client";

const projectPath = (project: string) => `/projects/${encodeURIComponent(project)}`;
const taskPath = (project: string, taskId: string) => `${projectPath(project)}/tasks/${encodeURIComponent(taskId)}`;

export const spaceApi = {
  page: (signal?: AbortSignal) => apiClient.get<SpacePage>("/space", signal),
  index: (tag: string, query: string, cursor: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ kind: "projects", limit: "30" });
    if (tag) params.set("tag", tag);
    if (query) params.set("q", query); if (cursor) params.set("cursor", cursor);
    return apiClient.get<SpaceIndexPage>(`/space-index?${params.toString()}`, signal);
  },
  resource: (kind: "project" | "role" | "team-resource" | "infra", id: string,
             scope?: "identity", signal?: AbortSignal) =>
    apiClient.get<ResourcePage>(`/space/${kind}/${encodeURIComponent(id)}${scope ? `?scope=${scope}` : ""}`, signal),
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
  taskRecords: (project: string, query: string, cursor: string, signal?: AbortSignal) => {
    const params = new URLSearchParams({ project, limit: "30" });
    if (query) params.set("q", query);
    if (cursor) params.set("cursor", cursor);
    return apiClient.get<TaskRecordPage>(`/tasks/records?${params.toString()}`, signal);
  },
  mutateTask: (project: string, request: TaskMutationRequest) => apiClient.request<unknown>(`${projectPath(project)}/tasks`, {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
  execution: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskExecutionView>(`${taskPath(project, taskId)}/execution`, signal),
  context: (project: string, taskId: string, signal?: AbortSignal) =>
    apiClient.get<TaskContextView>(`${taskPath(project, taskId)}/context`, signal),
  documentPolicy: (project: string, signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentPolicyView>(`${projectPath(project)}/documents/policy`, signal),
  updateDocumentPolicy: (project: string, policy: ProjectDocumentPolicy, expectedRevision: number) =>
    apiClient.request<ProjectDocumentPolicyView>(`${projectPath(project)}/documents/policy`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ document_policy: policy, expected_revision: expectedRevision }),
    }),
  documentTarget: (project: string, genre: ProjectDocumentGenre, path = "", signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentTarget>(`${projectPath(project)}/documents/target?genre=${encodeURIComponent(genre)}&path=${encodeURIComponent(path)}`, signal),
  documents: (project: string, path = "", signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentListing>(`${projectPath(project)}/documents/list?path=${encodeURIComponent(path)}`, signal),
  document: (project: string, ref: string, signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentBody>(`${projectPath(project)}/documents/read?ref=${encodeURIComponent(ref)}`, signal),
  resources: (project: string, path = "", signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentListing>(`${projectPath(project)}/resources/list?path=${encodeURIComponent(path)}`, signal),
  resourceBody: (project: string, ref: string, signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentBody>(`${projectPath(project)}/resources/read?ref=${encodeURIComponent(ref)}`, signal),
  searchResources: (project: string, query: string, signal?: AbortSignal) =>
    apiClient.get<ProjectResourceSearch>(`${projectPath(project)}/resources/search?query=${encodeURIComponent(query)}`, signal),
  writeResource: (project: string, ref: string, body: string, expectedEtag?: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/write`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ ref, body, ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }),
    }),
  uploadResource: (project: string, ref: string, content: string, expectedEtag?: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/upload`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ ref, content, encoding: "base64", ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }),
    }),
  mkdirResource: (project: string, path: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/mkdir`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ path }),
    }),
  moveResource: (project: string, source: string, target: string, expectedEtag: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/move`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ source, target, expected_etag: expectedEtag }),
    }),
  trashResource: (project: string, path: string, expectedEtag: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/trash`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ path, expected_etag: expectedEtag }),
    }),
  restoreResource: (project: string, collection: "notes" | "resources", trashId: string) =>
    apiClient.request<ProjectResourceMutation>(`${projectPath(project)}/resources/restore`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ collection, trash_id: trashId }),
    }),
  knowledgePromotions: (project: string, state = "", cursor = "", signal?: AbortSignal) => {
    const params = new URLSearchParams({ limit: "50" });
    if (state) params.set("state", state); if (cursor) params.set("cursor", cursor);
    return apiClient.get<KnowledgePromotionPage>(`${projectPath(project)}/knowledge/promotions?${params.toString()}`, signal);
  },
  knowledgePromotion: (project: string, promotionId: string, signal?: AbortSignal) =>
    apiClient.get<KnowledgePromotionDetail>(`${projectPath(project)}/knowledge/promotions/${encodeURIComponent(promotionId)}`, signal),
  decideKnowledgePromotion: (project: string, promotionId: string, decision: "approve" | "reject", expectedRevision: number, note = "") =>
    apiClient.request<KnowledgePromotionDetail>(`${projectPath(project)}/knowledge/promotions/${encodeURIComponent(promotionId)}/decision`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ decision, expected_revision: expectedRevision, note }),
    }),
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
  activateSession: (bindingId: string, expectedRevision: number) => apiClient.request<unknown>(
    `/task-session-bindings/${encodeURIComponent(bindingId)}/activate`,
    { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ expected_revision: expectedRevision }) },
  ),
  controlAttempt: (attemptId: string, action: "takeover" | "return", expectedRevision: number) =>
    apiClient.request<unknown>(`/attempts/${encodeURIComponent(attemptId)}/${action}`, {
      method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ expected_revision: expectedRevision }),
    }),
  intent: (ref: string, signal?: AbortSignal) =>
    apiClient.get<ProjectDocumentBody>(`/project-intent/read?ref=${encodeURIComponent(ref)}&byte_budget=65536`, signal),
};
