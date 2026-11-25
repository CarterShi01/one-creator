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
  hostingSetup: () => queryOptions({
    queryKey: queryKeys.agent.hostingSetup(),
    queryFn: ({ signal }) => agentApi.hostingSetup(signal),
    staleTime: 5 * 60_000,
  }),
  access: () => queryOptions({
    queryKey: queryKeys.agent.access(), queryFn: ({ signal }) => agentApi.access(signal), staleTime: 10_000,
  }),
  setupState: () => queryOptions({
    queryKey: queryKeys.agent.setupState(),
    queryFn: ({ signal }) => agentApi.setupState(signal),
    staleTime: 60_000,
  }),
  setupInstruction: () => queryOptions({
    queryKey: queryKeys.agent.setupInstruction(),
    queryFn: ({ signal }) => agentApi.setupInstruction(signal),
    staleTime: 5 * 60_000,
  }),
};
