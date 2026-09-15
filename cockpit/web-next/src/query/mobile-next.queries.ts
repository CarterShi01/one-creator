import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { mobileNextApi } from "./mobile-next.api";

export const mobileNextQueries = {
  work: () => queryOptions({
    queryKey: queryKeys.mobileNext.work(), queryFn: ({ signal }) => mobileNextApi.work(signal),
    staleTime: 10_000, refetchInterval: 15_000, refetchIntervalInBackground: false,
  }),
};
