import { queryOptions } from "@tanstack/react-query";
import type { OcActionsPage } from "@oc/contract/actions";
import { apiClient } from "./api-client";
import { queryKeys } from "./keys";

export const actionsApi = {
  list: (signal?: AbortSignal) => apiClient.get<OcActionsPage>("/v1/actions", signal),
};

export const actionsQueries = {
  /** Actions are part of the installed build; they change only with an update. */
  all: () => queryOptions({
    queryKey: queryKeys.actions(),
    queryFn: ({ signal }) => actionsApi.list(signal),
    staleTime: 10 * 60_000,
    retry: 1,
  }),
};
