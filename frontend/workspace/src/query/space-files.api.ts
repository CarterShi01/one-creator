import { apiClient } from "./api-client";
import { operationReader } from "./views/client";
import {
  commitSpaceImport, previewSpaceImport, readSpaceFile, readSpaceHistory, readSpaceTree, readSpaceVersion,
  restoreSpaceVersion, spaceExportPath,
} from "./views/space-files";

export const spaceFilesApi = {
  /** One folder level; "" is the space root and carries `local_path`. */
  tree: (path: string, signal?: AbortSignal) => readSpaceTree(operationReader(), path, signal),
  file: (path: string, signal?: AbortSignal) => readSpaceFile(operationReader(), path, signal),
  history: (path: string, cursor = "", signal?: AbortSignal) => readSpaceHistory(operationReader(), { path, limit: 50, cursor }, signal),
  version: (id: string, signal?: AbortSignal) => readSpaceVersion(operationReader(), id, signal),
  restore: (id: string) => restoreSpaceVersion(operationReader(), id),
  /** The whole space as a zip; `history` adds `.oc/history/`. */
  exportArchive: (history: boolean, signal?: AbortSignal) => apiClient.bytes(spaceExportPath(history), signal),
  previewImport: (archiveBase64: string) => previewSpaceImport(operationReader(), archiveBase64),
  commitImport: (importId: string) => commitSpaceImport(operationReader(), importId),
};
