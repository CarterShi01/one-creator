import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { hubApi } from "./hub.api";
import { queryKeys } from "./keys";

const live = { staleTime: 3_000, refetchInterval: () => fallbackPoll(15_000), refetchIntervalInBackground: false } as const;

export const hubQueries = {
  /** What waits for the person, and which modules have changes they have not seen. */
  attention: () => queryOptions({
    queryKey: queryKeys.hub.attention(), queryFn: ({ signal }) => hubApi.attention(signal), ...live,
  }),
  overview: () => queryOptions({
    queryKey: queryKeys.hub.overview(), queryFn: ({ signal }) => hubApi.overview(signal), ...live,
  }),
  messages: (filter: string, type: string) => queryOptions({
    queryKey: queryKeys.hub.messages(filter, type),
    queryFn: ({ signal }) => hubApi.messages(filter, type, signal), ...live,
  }),
  message: (ref: string) => queryOptions({
    queryKey: queryKeys.hub.message(ref), queryFn: ({ signal }) => hubApi.message(ref, signal),
    enabled: Boolean(ref), staleTime: 3_000,
  }),
  definitions: () => queryOptions({
    queryKey: queryKeys.hub.definitions(), queryFn: ({ signal }) => hubApi.definitions(signal), staleTime: 10_000,
  }),
  schedules: () => queryOptions({
    queryKey: queryKeys.hub.schedules(), queryFn: ({ signal }) => hubApi.schedules(signal), ...live,
  }),
  schedule: (id: string) => queryOptions({
    queryKey: queryKeys.hub.schedule(id), queryFn: ({ signal }) => hubApi.schedule(id, signal),
    enabled: Boolean(id), staleTime: 3_000,
  }),
  taskOrigin: (taskRef: string) => queryOptions({
    queryKey: queryKeys.hub.taskOrigin(taskRef), queryFn: ({ signal }) => hubApi.taskOrigin(taskRef, signal),
    enabled: Boolean(taskRef), staleTime: 10_000,
  }),
};
