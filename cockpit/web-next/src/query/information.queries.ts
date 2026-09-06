import { queryOptions } from "@tanstack/react-query";
import { informationApi } from "./information.api";
import { queryKeys } from "./keys";

export const informationQueries = {
  overview: () => queryOptions({
    queryKey: queryKeys.information.overview(),
    queryFn: ({ signal }) => informationApi.overview(signal),
    staleTime: 5_000,
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  }),
  connections: () => queryOptions({
    queryKey: queryKeys.information.connections(),
    queryFn: ({ signal }) => informationApi.connections(signal),
    staleTime: 15_000,
    refetchInterval: 30_000,
    refetchIntervalInBackground: false,
  }),
};
