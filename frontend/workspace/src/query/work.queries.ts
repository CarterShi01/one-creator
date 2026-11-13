import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { queryKeys } from "./keys";
import { workApi } from "./work.api";

export const workQueries = {
  task: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.task(taskId),
    queryFn: ({ signal }) => workApi.task(taskId, signal),
    staleTime: 5_000,
  }),
  dag: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.dag(taskId),
    queryFn: ({ signal }) => workApi.dag(taskId, signal),
    staleTime: 5_000,
    refetchInterval: (query) => {
      const graph = query.state.data;
      const root = graph?.cards.find((card) => card.id === graph.root_id);
      return root?.status === "done" || root?.status === "archived" ? false : fallbackPoll(10_000);
    },
    refetchIntervalInBackground: false,
  }),
  /** Polled by the caller only while an Agent holds the Task. */
  lease: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.lease(taskId), queryFn: ({ signal }) => workApi.lease(taskId, signal), staleTime: 5_000,
  }),
  context: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.context(taskId), queryFn: ({ signal }) => workApi.context(taskId, signal),
    staleTime: 5_000, refetchInterval: () => fallbackPoll(15_000), refetchIntervalInBackground: false,
  }),
};
