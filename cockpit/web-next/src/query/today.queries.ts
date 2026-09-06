import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { todayApi } from "./today.api";

export const todayQueries = {
  overview: () => queryOptions({ queryKey: queryKeys.today.overview(), queryFn: ({ signal }) => todayApi.overview(signal), staleTime: 10_000, refetchInterval: 15_000, refetchIntervalInBackground: false }),
  triage: () => queryOptions({ queryKey: queryKeys.today.triage(), queryFn: ({ signal }) => todayApi.triage(signal), staleTime: 3_000, refetchInterval: 15_000, refetchIntervalInBackground: false }),
};
