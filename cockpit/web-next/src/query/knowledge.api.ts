import type { NotebookPage } from "@oc/contract/experience";
import type { NoteCaptureRequest, NoteCaptureResult, NotebookReadResult } from "@oc/contract/notebook";
import { apiClient } from "./api-client";

export const notebookApi = {
  page: (signal?: AbortSignal) => apiClient.get<NotebookPage>("/notebook", signal),
  note: (path: string, signal?: AbortSignal) => apiClient.get<NotebookReadResult>(
    `/notebook/read?path=${encodeURIComponent(path)}`, signal,
  ),
  capture: (request: NoteCaptureRequest) => apiClient.request<NoteCaptureResult>("/notebook/capture", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(request),
  }),
};
