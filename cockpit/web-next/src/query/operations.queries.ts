import { queryOptions } from "@tanstack/react-query";
import { operationsApi } from "./operations.api";
import { queryKeys } from "./keys";

export const operationsQueries = {
  roleMap: () => queryOptions({
    queryKey: queryKeys.operations.roleMap(),
    queryFn: ({ signal }) => operationsApi.roleMap(signal),
    staleTime: 300_000,
  }),
};
