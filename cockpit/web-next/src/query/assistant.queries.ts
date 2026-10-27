import { queryOptions } from "@tanstack/react-query";
import { assistantApi } from "./assistant.api";
import { queryKeys } from "./keys";

export const assistantQueries = {
  capabilities: () => queryOptions({ queryKey: queryKeys.assistant.capabilities(), queryFn: ({ signal }) => assistantApi.capabilities(signal), staleTime: 30_000 }),
  sessions: () => queryOptions({ queryKey: queryKeys.assistant.sessions(), queryFn: ({ signal }) => assistantApi.sessions(signal), staleTime: 10_000 }),
  session: (id: string) => queryOptions({ queryKey: queryKeys.assistant.session(id), queryFn: ({ signal }) => assistantApi.session(id, signal), staleTime: 5_000 }),
};
