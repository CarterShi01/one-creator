import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { spaceApi } from "./space.api";

export const spaceQueries = {
  page: () => queryOptions({ queryKey: queryKeys.space.page(), queryFn: ({ signal }) => spaceApi.page(signal), staleTime: 15_000 }),
  index: (kind: "projects" | "goals", area = "", status = "", query = "") => ({
    queryKey: queryKeys.space.index(kind, area, status, query), initialPageParam: "",
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) => spaceApi.index(kind, area, status, query, pageParam, signal),
    getNextPageParam: (last: import("@oc/contract/experience").SpaceIndexPage) => last.next_cursor ?? undefined,
    staleTime: 15_000,
  }),
  resource: (kind: "area" | "goal" | "project" | "role" | "team-resource" | "infra", id: string) => queryOptions({
    queryKey: queryKeys.space.resource(kind, id), queryFn: ({ signal }) => spaceApi.resource(kind, id, signal), staleTime: 10_000,
  }),
  task: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.task(project, taskId),
    queryFn: ({ signal }) => spaceApi.task(project, taskId, signal),
    staleTime: 5_000,
  }),
  execution: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.execution(project, taskId), queryFn: ({ signal }) => spaceApi.execution(project, taskId, signal), staleTime: 5_000, refetchInterval: 10_000, refetchIntervalInBackground: false,
  }),
  context: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.context(project, taskId), queryFn: ({ signal }) => spaceApi.context(project, taskId, signal), staleTime: 5_000, refetchInterval: 15_000, refetchIntervalInBackground: false,
  }),
  candidates: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.candidates(project, taskId), queryFn: ({ signal }) => spaceApi.candidates(project, taskId, signal), staleTime: 5_000,
  }),
  memory: (ref: string) => queryOptions({ queryKey: queryKeys.space.memory(ref), queryFn: ({ signal }) => spaceApi.memory(ref, signal), staleTime: 60_000 }),
  intent: (ref: string) => queryOptions({ queryKey: queryKeys.space.intent(ref), queryFn: ({ signal }) => spaceApi.intent(ref, signal), staleTime: 60_000 }),
};
