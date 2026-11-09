import { queryOptions } from "@tanstack/react-query";
import { agentKnowledgeApi } from "./agent-knowledge.api";
import { queryKeys } from "./keys";

export const agentKnowledgeQueries = {
  overview: (agentRef = "") => queryOptions({
    queryKey: queryKeys.agent.knowledge(agentRef),
    queryFn: ({ signal }) => agentKnowledgeApi.overview(agentRef, signal),
    staleTime: 10_000,
  }),
  run: (runRef: string) => queryOptions({
    queryKey: queryKeys.agent.reconciliation(runRef),
    queryFn: ({ signal }) => agentKnowledgeApi.run(runRef, signal),
    staleTime: 5_000,
  }),
};
