import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { probeApi } from "./api-client";
import { queryKeys } from "./keys";

export const probeQueries = {
  health: () => queryOptions({
    queryKey: queryKeys.probe.health(),
    queryFn: ({ signal }) => probeApi.health(signal),
    retry: 1,
    staleTime: 30_000,
  }),
  principal: () => queryOptions({
    queryKey: queryKeys.probe.principal(),
    queryFn: ({ signal }) => probeApi.principal(signal),
    retry: false,
    staleTime: 10_000,
    refetchInterval: () => fallbackPoll(10_000),
  }),
};
