import { queryOptions } from "@tanstack/react-query";
import type { OcActionsPage } from "@oc/contract/actions";
import { apiClient } from "./api-client";
import { queryKeys } from "./keys";

export const actionsApi = {
  /** Agent actions only: what an older client renders as copy buttons. */
  list: (signal?: AbortSignal) => apiClient.get<OcActionsPage>("/v1/actions", signal),
  /** Agent and direct actions: the whole ribbon catalog. */
  catalog: (signal?: AbortSignal) => apiClient.get<OcActionsPage>("/v1/actions?kind=all", signal),
};

export const actionsQueries = {
  /** Actions are part of the installed build; they change only with an update. */
  all: () => queryOptions({
    queryKey: queryKeys.actions(),
    queryFn: ({ signal }) => actionsApi.list(signal),
    staleTime: 10 * 60_000,
    retry: 1,
  }),
  /** The ribbon's catalog, both kinds (`?kind=all`). */
  catalog: () => queryOptions({
    queryKey: queryKeys.actionCatalog(),
    queryFn: ({ signal }) => actionsApi.catalog(signal),
    staleTime: 10 * 60_000,
    retry: 1,
  }),
};
