import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { agentApi } from "./agent.api";
import { queryKeys } from "./keys";

export const agentQueries = {
  dispatch: () => queryOptions({
    queryKey: queryKeys.agent.dispatch(),
    queryFn: ({ signal }) => agentApi.dispatch(signal),
    staleTime: 5_000,
    refetchInterval: () => fallbackPoll(15_000),
    refetchIntervalInBackground: false,
  }),
  projectDispatch: (project: string) => queryOptions({
    queryKey: queryKeys.agent.projectDispatch(project),
    queryFn: ({ signal }) => agentApi.dispatch(signal, project),
    staleTime: 5_000,
  }),
  autopilotSetup: () => queryOptions({
    queryKey: queryKeys.agent.autopilotSetup(),
    queryFn: ({ signal }) => agentApi.autopilotSetup(signal),
    staleTime: 5 * 60_000,
  }),
  setupInstruction: () => queryOptions({
    queryKey: queryKeys.agent.setupInstruction(),
    queryFn: () => agentApi.setupInstruction(),
    staleTime: 5 * 60_000,
  }),
};
