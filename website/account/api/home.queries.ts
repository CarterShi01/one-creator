import { queryOptions } from "@tanstack/react-query";
import { homeApi } from "./home.api";
import { queryKeys } from "./keys";

export const homeQueries = {
  current: () => queryOptions({
    queryKey: queryKeys.home.current(),
    queryFn: ({ signal }) => homeApi.current(signal),
    retry: 1,
    staleTime: 15_000,
  }),
  catalog: () => queryOptions({
    queryKey: queryKeys.home.catalog(),
    queryFn: ({ signal }) => homeApi.catalog(signal),
    retry: 1,
    staleTime: 5 * 60_000,
  }),
  installOptions: () => queryOptions({
    queryKey: queryKeys.home.installOptions(),
    queryFn: ({ signal }) => homeApi.installOptions(signal),
    retry: 1,
    staleTime: 5 * 60_000,
  }),
};
