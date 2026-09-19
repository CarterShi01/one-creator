import type { KnowledgePage } from "@oc/contract/experience";
import type { ContentSearchResult } from "@oc/contract/content-search";
import type { NoteCaptureRequest, NoteCaptureResult, NotebookReadResult } from "@oc/contract/notebook";
import type { MemoryBody } from "./space.types";
import { apiClient } from "./api-client";

export const knowledgeApi = {
  page: (signal?: AbortSignal) => apiClient.get<KnowledgePage>("/knowledge", signal),
  searchMemory: (query: string, signal?: AbortSignal) => apiClient.get<ContentSearchResult>(`/memory/search?${new URLSearchParams({ query, limit: "20" })}`, signal),
  memory: (ref: string, signal?: AbortSignal) => apiClient.get<MemoryBody>(
    `/memory/read?ref=${encodeURIComponent(ref)}&byte_budget=65536`, signal,
  ),
  note: (path: string, signal?: AbortSignal) => apiClient.get<NotebookReadResult>(
    `/notebook/read?path=${encodeURIComponent(path)}`, signal,
  ),
  capture: (request: NoteCaptureRequest) => apiClient.request<NoteCaptureResult>("/notebook/capture", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
};
