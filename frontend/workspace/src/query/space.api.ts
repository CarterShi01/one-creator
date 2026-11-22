import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { ProjectDocumentBody, ProjectDocumentListing, ProjectLifecycleAction,
  ProjectLifecycleResult, ProjectResourceMutation, ProjectResourceSearch } from "@oc/contract/project-documents";
import type { KnowledgePromotionDetail, KnowledgePromotionPage } from "@oc/contract/project-knowledge";
import { apiClient } from "./api-client";
import { currentPrincipal, operationReader } from "./views/client";
import { spaceIndexPage, spacePage, spaceResourcePage } from "./views/space";
import {
  decideKnowledgePromotion, knowledgePromotion,
  knowledgePromotions, listProjectResources, mutateProjectResource,
  readProjectResource, searchProjectResources,
} from "./views/work";



export const spaceApi = {
  page: async (signal?: AbortSignal): Promise<SpacePage> => spacePage(operationReader(), await currentPrincipal(signal)),
  index: async (tag: string, query: string, cursor: string, signal?: AbortSignal): Promise<SpaceIndexPage> =>
    spaceIndexPage(operationReader(), await currentPrincipal(signal), { kind: "projects", tag, q: query, cursor, limit: 30 }),
  resource: async (kind: "project" | "role" | "team-resource" | "infra", id: string,
                   scope?: "identity", signal?: AbortSignal): Promise<ResourcePage> =>
    spaceResourcePage(operationReader(), await currentPrincipal(signal), kind, id, scope),
  resources: (project: string, path = "", signal?: AbortSignal) =>
    listProjectResources<ProjectDocumentListing>(operationReader(), project, path, signal),
  resourceBody: (project: string, ref: string, signal?: AbortSignal) =>
    readProjectResource<ProjectDocumentBody>(operationReader(), project, ref, signal),
  searchResources: (project: string, query: string, signal?: AbortSignal) =>
    searchProjectResources<ProjectResourceSearch>(operationReader(), project, query, signal),
  searchAllResources: (query: string, signal?: AbortSignal) =>
    searchProjectResources<ProjectResourceSearch>(operationReader(), null, query, signal),
  writeResource: (project: string, ref: string, body: string, expectedEtag?: string) =>
    mutateProjectResource(operationReader(), project, "write",
      { ref, body, ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }) as Promise<ProjectResourceMutation>,
  uploadResource: (project: string, ref: string, content: string, expectedEtag?: string) =>
    mutateProjectResource(operationReader(), project, "upload",
      { ref, content, encoding: "base64", ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }) as Promise<ProjectResourceMutation>,
  mkdirResource: (project: string, path: string) =>
    mutateProjectResource(operationReader(), project, "mkdir", { path }) as Promise<ProjectResourceMutation>,
  moveResource: (project: string, source: string, target: string, expectedEtag: string) =>
    mutateProjectResource(operationReader(), project, "move",
      { source, target, expected_etag: expectedEtag }) as Promise<ProjectResourceMutation>,
  trashResource: (project: string, path: string, expectedEtag: string) =>
    mutateProjectResource(operationReader(), project, "trash",
      { path, expected_etag: expectedEtag }) as Promise<ProjectResourceMutation>,
  restoreResource: (project: string, collection: "notes" | "resources", trashId: string) =>
    mutateProjectResource(operationReader(), project, "restore",
      { collection, trash_id: trashId }) as Promise<ProjectResourceMutation>,
  knowledgePromotions: (project: string, state = "", cursor = "", signal?: AbortSignal) =>
    knowledgePromotions<KnowledgePromotionPage>(operationReader(), project, { limit: 50, state, cursor }, signal),
  knowledgePromotion: (project: string, promotionId: string, signal?: AbortSignal) =>
    knowledgePromotion<KnowledgePromotionDetail>(operationReader(), project, promotionId, signal),
  decideKnowledgePromotion: (project: string, promotionId: string, decision: "approve" | "reject", expectedRevision: number, note = "") =>
    decideKnowledgePromotion<KnowledgePromotionDetail>(operationReader(), project, promotionId,
      { decision, expected_revision: expectedRevision, note }),
  /** The stored revision of one Project, read fresh before a lifecycle change. */
  projectRevision: async (project: string, signal?: AbortSignal): Promise<number> => {
    const value = await operationReader().get("/v1/projects", signal) as { projects?: { slug?: string; revision?: number }[] };
    const row = value.projects?.find((item) => item.slug === project);
    if (!row || typeof row.revision !== "number") throw new Error("这个项目现在读不到，请刷新后再试。");
    return row.revision;
  },
  /** 归档 / 暂停 / 继续 one Project; `expectedRevision` is the revision the page read. */
  projectLifecycle: (project: string, action: ProjectLifecycleAction, expectedRevision: number) =>
    apiClient.request<ProjectLifecycleResult>(`/v1/projects/${action}`, {
      method: "POST", headers: { "content-type": "application/json" },
      body: JSON.stringify({ slug: project, expected_revision: expectedRevision }),
    }),
};
