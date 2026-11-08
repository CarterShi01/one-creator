import type { NotebookPage } from "@oc/contract/experience";
import type { NoteCaptureRequest, NoteCaptureResult, NotebookReadResult } from "@oc/contract/notebook";
import { currentPrincipal, ocReader } from "./views/client";
import { notebookCapture, notebookNote } from "./views/routes";
import { notebookPage } from "./views/space";

export const notebookApi = {
  page: async (_signal?: AbortSignal): Promise<NotebookPage> => notebookPage(ocReader, await currentPrincipal(_signal)),
  note: (path: string, signal?: AbortSignal): Promise<NotebookReadResult> => notebookNote(ocReader, path, signal),
  capture: async (request: NoteCaptureRequest): Promise<NoteCaptureResult> =>
    notebookCapture(ocReader, await currentPrincipal(), request),
};
