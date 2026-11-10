import type { ResourcePage, SpaceIndexPage, SpacePage } from "@oc/contract/experience";
import type { ProjectDocumentBody, ProjectDocumentGenre, ProjectDocumentListing,
  ProjectDocumentPolicy, ProjectDocumentPolicyView, ProjectDocumentTarget,
  ProjectResourceMutation, ProjectResourceSearch } from "@oc/contract/project-documents";
import type { KnowledgePromotionDetail, KnowledgePromotionPage } from "@oc/contract/project-knowledge";
import { currentPrincipal, ocReader } from "./views/client";
import { spaceIndexPage, spacePage, spaceResourcePage } from "./views/space";
import {
  decideKnowledgePromotion, knowledgePromotion,
  knowledgePromotions, listProjectDocuments, listProjectResources, mutateProjectResource,
  projectDocumentPolicy, projectDocumentTarget, readProjectDocument, readProjectIntentNode,
  readProjectResource, searchProjectResources, updateProjectDocumentPolicy,
} from "./views/work";

const reader = ocReader;

export const spaceApi = {
  page: async (signal?: AbortSignal): Promise<SpacePage> => spacePage(reader, await currentPrincipal(signal)),
  index: async (tag: string, query: string, cursor: string, signal?: AbortSignal): Promise<SpaceIndexPage> =>
    spaceIndexPage(reader, await currentPrincipal(signal), { kind: "projects", tag, q: query, cursor, limit: 30 }),
  resource: async (kind: "project" | "role" | "team-resource" | "infra", id: string,
                   scope?: "identity", signal?: AbortSignal): Promise<ResourcePage> =>
    spaceResourcePage(reader, await currentPrincipal(signal), kind, id, scope),
  documentPolicy: (project: string, signal?: AbortSignal) =>
    projectDocumentPolicy<ProjectDocumentPolicyView>(reader, project, signal),
  updateDocumentPolicy: (project: string, policy: ProjectDocumentPolicy, expectedRevision: number) =>
    updateProjectDocumentPolicy<ProjectDocumentPolicyView>(reader, project, policy, expectedRevision),
  documentTarget: (project: string, genre: ProjectDocumentGenre, path = "", signal?: AbortSignal) =>
    projectDocumentTarget<ProjectDocumentTarget>(reader, project, genre, path, signal),
  documents: (project: string, path = "", signal?: AbortSignal) =>
    listProjectDocuments<ProjectDocumentListing>(reader, project, path, signal),
  document: (project: string, ref: string, signal?: AbortSignal) =>
    readProjectDocument<ProjectDocumentBody>(reader, project, ref, signal),
  resources: (project: string, path = "", signal?: AbortSignal) =>
    listProjectResources<ProjectDocumentListing>(reader, project, path, signal),
  resourceBody: (project: string, ref: string, signal?: AbortSignal) =>
    readProjectResource<ProjectDocumentBody>(reader, project, ref, signal),
  searchResources: (project: string, query: string, signal?: AbortSignal) =>
    searchProjectResources<ProjectResourceSearch>(reader, project, query, signal),
  writeResource: (project: string, ref: string, body: string, expectedEtag?: string) =>
    mutateProjectResource(reader, project, "write",
      { ref, body, ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }) as Promise<ProjectResourceMutation>,
  uploadResource: (project: string, ref: string, content: string, expectedEtag?: string) =>
    mutateProjectResource(reader, project, "upload",
      { ref, content, encoding: "base64", ...(expectedEtag ? { expected_etag: expectedEtag } : {}) }) as Promise<ProjectResourceMutation>,
  mkdirResource: (project: string, path: string) =>
    mutateProjectResource(reader, project, "mkdir", { path }) as Promise<ProjectResourceMutation>,
  moveResource: (project: string, source: string, target: string, expectedEtag: string) =>
    mutateProjectResource(reader, project, "move",
      { source, target, expected_etag: expectedEtag }) as Promise<ProjectResourceMutation>,
  trashResource: (project: string, path: string, expectedEtag: string) =>
    mutateProjectResource(reader, project, "trash",
      { path, expected_etag: expectedEtag }) as Promise<ProjectResourceMutation>,
  restoreResource: (project: string, collection: "notes" | "resources", trashId: string) =>
    mutateProjectResource(reader, project, "restore",
      { collection, trash_id: trashId }) as Promise<ProjectResourceMutation>,
  knowledgePromotions: (project: string, state = "", cursor = "", signal?: AbortSignal) =>
    knowledgePromotions<KnowledgePromotionPage>(reader, project, { limit: 50, state, cursor }, signal),
  knowledgePromotion: (project: string, promotionId: string, signal?: AbortSignal) =>
    knowledgePromotion<KnowledgePromotionDetail>(reader, project, promotionId, signal),
  decideKnowledgePromotion: (project: string, promotionId: string, decision: "approve" | "reject", expectedRevision: number, note = "") =>
    decideKnowledgePromotion<KnowledgePromotionDetail>(reader, project, promotionId,
      { decision, expected_revision: expectedRevision, note }),
  intent: (ref: string, signal?: AbortSignal) =>
    readProjectIntentNode(reader, ref, 65536, signal) as unknown as Promise<ProjectDocumentBody>,
};
