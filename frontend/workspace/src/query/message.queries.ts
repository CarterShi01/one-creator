import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { queryKeys } from "./keys";
import { messageApi } from "./message.api";

export const messageQueries = {
  list: (state = "open") => queryOptions({
    queryKey: queryKeys.message.list(state),
    queryFn: ({ signal }) => messageApi.list(state, signal),
    staleTime: 3_000,
    refetchInterval: () => fallbackPoll(15_000),
    refetchIntervalInBackground: false,
  }),
  get: (id: string) => queryOptions({
    queryKey: queryKeys.message.get(id), queryFn: ({ signal }) => messageApi.get(id, signal),
    enabled: Boolean(id), staleTime: 3_000,
  }),
};
