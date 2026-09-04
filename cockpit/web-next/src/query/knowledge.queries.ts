import { queryOptions } from "@tanstack/react-query";
import { knowledgeApi } from "./knowledge.api";
import { queryKeys } from "./keys";

export const knowledgeQueries = {
  page: () => queryOptions({ queryKey: queryKeys.knowledge.page(), queryFn: ({ signal }) => knowledgeApi.page(signal), staleTime: 15_000 }),
  memory: (ref: string) => queryOptions({ queryKey: queryKeys.knowledge.memory(ref), queryFn: ({ signal }) => knowledgeApi.memory(ref, signal), staleTime: 60_000 }),
  note: (path: string) => queryOptions({ queryKey: queryKeys.knowledge.note(path), queryFn: ({ signal }) => knowledgeApi.note(path, signal), staleTime: 60_000 }),
};
