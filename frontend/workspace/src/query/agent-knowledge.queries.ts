import { queryOptions } from "@tanstack/react-query";
import { agentKnowledgeApi } from "./agent-knowledge.api";
import { queryKeys } from "./keys";

export const agentKnowledgeQueries = {
  overview: () => queryOptions({
    queryKey: queryKeys.agent.knowledge(),
    queryFn: ({ signal }) => agentKnowledgeApi.overview(signal),
    staleTime: 10_000,
  }),
  run: (runRef: string) => queryOptions({
    queryKey: queryKeys.agent.reconciliation(runRef),
    queryFn: ({ signal }) => agentKnowledgeApi.run(runRef, signal),
    staleTime: 5_000,
  }),
};
