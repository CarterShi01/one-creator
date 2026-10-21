import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { spaceApi } from "./space.api";

export const spaceQueries = {
  page: () => queryOptions({ queryKey: queryKeys.space.page(), queryFn: ({ signal }) => spaceApi.page(signal), staleTime: 15_000 }),
  index: (tag = "", query = "") => ({
    queryKey: queryKeys.space.index(tag, query), initialPageParam: "",
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) => spaceApi.index(tag, query, pageParam, signal),
    getNextPageParam: (last: import("@oc/contract/experience").SpaceIndexPage) => last.next_cursor ?? undefined,
    staleTime: 15_000,
  }),
  resource: (kind: "project" | "role" | "team-resource" | "infra", id: string, scope?: "identity") => queryOptions({
    queryKey: queryKeys.space.resource(kind, id, scope), queryFn: ({ signal }) => spaceApi.resource(kind, id, scope, signal), staleTime: 10_000,
  }),
  task: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.task(project, taskId),
    queryFn: ({ signal }) => spaceApi.task(project, taskId, signal),
    staleTime: 5_000,
  }),
  taskDag: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.taskDag(project, taskId),
    queryFn: ({ signal }) => spaceApi.taskDag(project, taskId, signal),
    staleTime: 5_000,
    // The DAG owns the Task status shown in the detail pane. Keep an active
    // affair fresh without reloading the whole application, then stop polling
    // once the root reaches a terminal state.
    refetchInterval: (query) => {
      const graph = query.state.data;
      const root = graph?.cards.find((card) => card.id === graph.root_id);
      return root?.status === "done" || root?.status === "archived" ? false : 10_000;
    },
    refetchIntervalInBackground: false,
  }),
  taskRecords: (project: string, query = "") => ({
    queryKey: queryKeys.space.taskRecords(project, query), initialPageParam: "",
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) =>
      spaceApi.taskRecords(project, query, pageParam, signal),
    getNextPageParam: (last: import("@oc/contract/task").TaskRecordPage) => last.next_cursor ?? undefined,
    staleTime: 15_000, enabled: Boolean(project),
  }),
  execution: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.execution(project, taskId), queryFn: ({ signal }) => spaceApi.execution(project, taskId, signal), staleTime: 5_000, refetchInterval: 10_000, refetchIntervalInBackground: false,
  }),
  context: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.context(project, taskId), queryFn: ({ signal }) => spaceApi.context(project, taskId, signal), staleTime: 5_000, refetchInterval: 15_000, refetchIntervalInBackground: false,
  }),
  documentPolicy: (project: string) => queryOptions({
    queryKey: queryKeys.space.documentPolicy(project), queryFn: ({ signal }) => spaceApi.documentPolicy(project, signal), staleTime: 15_000,
  }),
  documents: (project: string, path = "") => queryOptions({
    queryKey: queryKeys.space.documents(project, path), queryFn: ({ signal }) => spaceApi.documents(project, path, signal), staleTime: 15_000,
  }),
  document: (project: string, ref: string) => queryOptions({
    queryKey: queryKeys.space.document(project, ref), queryFn: ({ signal }) => spaceApi.document(project, ref, signal), staleTime: 30_000,
  }),
  resources: (project: string, path = "") => queryOptions({
    queryKey: queryKeys.space.resources(project, path),
    queryFn: ({ signal }) => spaceApi.resources(project, path, signal),
    staleTime: 15_000,
  }),
  resourceBody: (project: string, ref: string) => queryOptions({
    queryKey: queryKeys.space.resourceBody(project, ref),
    queryFn: ({ signal }) => spaceApi.resourceBody(project, ref, signal),
    staleTime: 30_000,
  }),
  resourceSearch: (project: string, query: string) => queryOptions({
    queryKey: queryKeys.space.resourceSearch(project, query),
    queryFn: ({ signal }) => spaceApi.searchResources(project, query, signal),
    staleTime: 15_000,
  }),
  knowledgePromotions: (project: string, state = "") => ({
    queryKey: queryKeys.space.knowledgePromotions(project, state), initialPageParam: "",
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) =>
      spaceApi.knowledgePromotions(project, state, pageParam, signal),
    getNextPageParam: (last: import("@oc/contract/project-knowledge").KnowledgePromotionPage) => last.next_cursor ?? undefined,
    staleTime: 10_000,
  }),
  knowledgePromotion: (project: string, promotionId: string) => queryOptions({
    queryKey: queryKeys.space.knowledgePromotion(project, promotionId),
    queryFn: ({ signal }) => spaceApi.knowledgePromotion(project, promotionId, signal),
    staleTime: 5_000,
  }),
  candidates: (project: string, taskId: string) => queryOptions({
    queryKey: queryKeys.space.candidates(project, taskId), queryFn: ({ signal }) => spaceApi.candidates(project, taskId, signal), staleTime: 5_000,
  }),
  intent: (ref: string) => queryOptions({ queryKey: queryKeys.space.intent(ref), queryFn: ({ signal }) => spaceApi.intent(ref, signal), staleTime: 60_000 }),
};
