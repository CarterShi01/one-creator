import { queryOptions } from "@tanstack/react-query";
import { queryKeys } from "./keys";
import { residentApi } from "./resident.api";

export const automationQueries = {
  page: () => queryOptions({ queryKey: queryKeys.automation.page(), queryFn: ({ signal }) => residentApi.automations(signal), staleTime: 30_000 }),
  job: (ref: string) => queryOptions({ queryKey: queryKeys.automation.job(ref), queryFn: ({ signal }) => residentApi.automation(ref, signal), staleTime: 15_000 }),
  runs: (ref: string) => queryOptions({ queryKey: queryKeys.automation.runs(ref), queryFn: ({ signal }) => residentApi.runs(ref, signal), staleTime: 15_000 }),
  output: (runRef: string, outputRef: string) => queryOptions({ queryKey: queryKeys.automation.output(runRef, outputRef), queryFn: ({ signal }) => residentApi.runOutput(runRef, outputRef, signal), staleTime: 60_000 }),
};
