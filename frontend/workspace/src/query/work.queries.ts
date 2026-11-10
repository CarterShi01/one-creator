import { queryOptions } from "@tanstack/react-query";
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
  /** Polled by the caller only while an Agent holds the Task. */
  lease: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.lease(taskId), queryFn: ({ signal }) => workApi.lease(taskId, signal), staleTime: 5_000,
  }),
  context: (taskId: string) => queryOptions({
    queryKey: queryKeys.work.context(taskId), queryFn: ({ signal }) => workApi.context(taskId, signal),
    staleTime: 5_000, refetchInterval: 15_000, refetchIntervalInBackground: false,
  }),
};
