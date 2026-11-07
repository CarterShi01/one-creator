import { queryOptions } from "@tanstack/react-query";
import type { AgentCenterPage } from "@oc/contract/agent-center";
import { agentApi } from "./agent.api";
import { queryKeys } from "./keys";

export const agentQueries = {
  center: () => queryOptions({
    queryKey: queryKeys.agent.center(),
    queryFn: ({ signal }) => agentApi.center(signal),
    staleTime: 10_000,
    refetchInterval: 15_000,
    refetchIntervalInBackground: false,
  }),
  centerPages: () => ({
    queryKey: queryKeys.agent.centerPages(),
    queryFn: ({ pageParam, signal }: { pageParam: string; signal: AbortSignal }) => agentApi.center(signal, pageParam),
    initialPageParam: "",
    getNextPageParam: (last: AgentCenterPage) => last.runtime.session_next_cursor ?? undefined,
    staleTime: 10_000,
  }),
};
