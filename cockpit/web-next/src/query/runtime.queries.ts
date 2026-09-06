import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { runtimeApi } from "./runtime.api";

export const runtimeQueries = {
  center: () => queryOptions({ queryKey: queryKeys.runtime.center(), queryFn: ({ signal }) => runtimeApi.center(signal), staleTime: 10_000, refetchInterval: 15_000, refetchIntervalInBackground: false }),
};
