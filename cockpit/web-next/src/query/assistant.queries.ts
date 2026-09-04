import { queryOptions } from "@tanstack/react-query";
import { assistantApi } from "./assistant.api";
import { queryKeys } from "./keys";

export const assistantQueries = {
  capabilities: () => queryOptions({ queryKey: queryKeys.assistant.capabilities(), queryFn: ({ signal }) => assistantApi.capabilities(signal), staleTime: 30_000 }),
  components: () => queryOptions({ queryKey: queryKeys.assistant.components(), queryFn: ({ signal }) => assistantApi.components(signal), staleTime: 30_000 }),
  sessions: () => queryOptions({ queryKey: queryKeys.assistant.sessions(), queryFn: ({ signal }) => assistantApi.sessions(signal), staleTime: 10_000 }),
  session: (id: string) => queryOptions({ queryKey: queryKeys.assistant.session(id), queryFn: ({ signal }) => assistantApi.session(id, signal), staleTime: 5_000 }),
};

export const automationQueries = {
  page: () => queryOptions({ queryKey: queryKeys.automation.page(), queryFn: ({ signal }) => assistantApi.automation(signal), staleTime: 15_000 }),
  job: (id: string) => queryOptions({ queryKey: queryKeys.automation.job(id), queryFn: ({ signal }) => assistantApi.cronJob(id, signal), staleTime: 10_000 }),
  runs: (id: string) => queryOptions({ queryKey: queryKeys.automation.runs(id), queryFn: ({ signal }) => assistantApi.cronRuns(id, signal), staleTime: 10_000 }),
  output: (id: string, filename: string) => queryOptions({ queryKey: queryKeys.automation.output(id, filename), queryFn: ({ signal }) => assistantApi.cronOutput(id, filename, signal), staleTime: 60_000 }),
};
