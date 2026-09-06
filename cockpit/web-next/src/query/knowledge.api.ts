import type { KnowledgePage } from "@oc/contract/experience";
import type { NotebookReadResult } from "@oc/contract/notebook";
import type { MemoryBody } from "./space.types";
import { apiClient } from "./api-client";

export const knowledgeApi = {
  page: (signal?: AbortSignal) => apiClient.get<KnowledgePage>("/knowledge", signal),
  memory: (ref: string, signal?: AbortSignal) => apiClient.get<MemoryBody>(
    `/memory/read?ref=${encodeURIComponent(ref)}&byte_budget=65536`, signal,
  ),
  note: (path: string, signal?: AbortSignal) => apiClient.get<NotebookReadResult>(
    `/notebook/read?path=${encodeURIComponent(path)}`, signal,
  ),
};
