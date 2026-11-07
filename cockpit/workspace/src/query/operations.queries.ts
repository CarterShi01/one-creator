import { queryOptions } from "@tanstack/react-query";
import { operationsApi } from "./operations.api";
import { queryKeys } from "./keys";

export const operationsQueries = {
  teamTree: () => queryOptions({
    queryKey: queryKeys.operations.teamTree(),
    queryFn: ({ signal }) => operationsApi.teamTree(signal),
    staleTime: 60_000,
  }),
  roleMap: () => queryOptions({
    queryKey: queryKeys.operations.roleMap(),
    queryFn: ({ signal }) => operationsApi.roleMap(signal),
    staleTime: 300_000,
  }),
};
