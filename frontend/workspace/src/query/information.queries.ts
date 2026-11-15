import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { residentApi } from "./resident.api";

export const informationQueries = {
  connections: () => queryOptions({
    queryKey: queryKeys.information.connections(),
    queryFn: ({ signal }) => residentApi.connections(signal),
    staleTime: 60_000,
  }),
};
