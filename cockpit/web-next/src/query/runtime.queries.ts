import { queryOptions } from "@tanstack/react-query";
import type { RuntimeCenterPage } from "@oc/contract/runtime-center";
import { queryKeys } from "./keys";
import { runtimeApi } from "./runtime.api";

export const runtimeQueries = {
  center: () => queryOptions({ queryKey: queryKeys.runtime.center(), queryFn: ({ signal }) => runtimeApi.center(signal), staleTime: 10_000, refetchInterval: 15_000, refetchIntervalInBackground: false }),
  centerPages: () => ({
    queryKey: queryKeys.runtime.centerPages(),
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) => runtimeApi.center(signal, pageParam),
    initialPageParam: "",
    getNextPageParam: (last: RuntimeCenterPage) => last.session_next_cursor ?? undefined,
    staleTime: 10_000,
  }),
  projectReadiness: (project: string) => queryOptions({
    queryKey: queryKeys.runtime.projectReadiness(project),
    queryFn: ({ signal }) => runtimeApi.projectReadiness(project, signal),
    staleTime: 5_000,
  }),
  workspaces: (project: string) => queryOptions({
    queryKey: queryKeys.runtime.workspaces(project),
    queryFn: ({ signal }) => runtimeApi.workspaces(project, signal), staleTime: 10_000,
  }),
};
