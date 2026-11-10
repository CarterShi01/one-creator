import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { spaceFilesApi } from "./space-files.api";

export const spaceFilesQueries = {
  tree: (path: string) => queryOptions({
    queryKey: queryKeys.spaceFiles.tree(path), queryFn: ({ signal }) => spaceFilesApi.tree(path, signal), staleTime: 10_000,
  }),
  file: (path: string) => queryOptions({
    queryKey: queryKeys.spaceFiles.file(path), queryFn: ({ signal }) => spaceFilesApi.file(path, signal), staleTime: 10_000,
  }),
  history: (path: string) => ({
    queryKey: queryKeys.spaceFiles.history(path), initialPageParam: "",
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) => spaceFilesApi.history(path, pageParam, signal),
    getNextPageParam: (last: import("./views/space-files").SpaceHistoryPage) => last.next_cursor ?? undefined,
    staleTime: 10_000,
  }),
  version: (id: string) => queryOptions({
    queryKey: queryKeys.spaceFiles.version(id), queryFn: ({ signal }) => spaceFilesApi.version(id, signal), staleTime: Infinity,
  }),
};
