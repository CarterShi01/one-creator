import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { queryKeys } from "./keys";
import { todayApi } from "./today.api";

export const todayQueries = {
  overview: () => queryOptions({ queryKey: queryKeys.today.overview(), queryFn: ({ signal }) => todayApi.overview(signal), staleTime: 10_000, refetchInterval: () => fallbackPoll(15_000), refetchIntervalInBackground: false }),
};
