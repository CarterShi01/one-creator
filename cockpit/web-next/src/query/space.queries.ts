import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { spaceApi } from "./space.api";

export const spaceQueries = {
  page: () => queryOptions({ queryKey: queryKeys.space.page(), queryFn: ({ signal }) => spaceApi.page(signal), staleTime: 15_000 }),
  resource: (kind: "area" | "goal" | "project" | "role" | "team-resource" | "infra", id: string) => queryOptions({
    queryKey: queryKeys.space.resource(kind, id), queryFn: ({ signal }) => spaceApi.resource(kind, id, signal), staleTime: 10_000,
  }),
  tasks: (project: string) => queryOptions({
    queryKey: queryKeys.space.tasks(project), queryFn: ({ signal }) => spaceApi.tasks(project, signal), staleTime: 5_000,
  }),
  execution: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.execution(project, taskId), queryFn: ({ signal }) => spaceApi.execution(project, taskId, signal), staleTime: 5_000,
  }),
  candidates: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.candidates(project, taskId), queryFn: ({ signal }) => spaceApi.candidates(project, taskId, signal), staleTime: 5_000,
  }),
  memory: (ref: string) => queryOptions({ queryKey: queryKeys.space.memory(ref), queryFn: ({ signal }) => spaceApi.memory(ref, signal), staleTime: 60_000 }),
  intent: (ref: string) => queryOptions({ queryKey: queryKeys.space.intent(ref), queryFn: ({ signal }) => spaceApi.intent(ref, signal), staleTime: 60_000 }),
};
