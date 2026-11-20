import { queryOptions } from "@tanstack/react-query";
import { fallbackPoll } from "./resource-changes";
import { queryKeys } from "./keys";
import { systemApi } from "./system.api";

export const systemQueries = {
  status: () => queryOptions({ queryKey: queryKeys.system.status(), queryFn: ({ signal }) => systemApi.status(signal), staleTime: 15_000 }),
  externalTools: () => queryOptions({ queryKey: queryKeys.system.externalTools(), queryFn: ({ signal }) => systemApi.externalTools(signal), staleTime: 5_000, refetchInterval: () => fallbackPoll(10_000) }),
  address: () => queryOptions({ queryKey: queryKeys.system.address(), queryFn: ({ signal }) => systemApi.address(signal), staleTime: 5_000, refetchInterval: () => fallbackPoll(15_000), retry: false }),
  update: () => queryOptions({ queryKey: queryKeys.system.update(), queryFn: ({ signal }) => systemApi.update(signal), staleTime: 2_000, refetchInterval: () => fallbackPoll(5_000), retry: false }),
  hands: () => queryOptions({ queryKey: queryKeys.system.hands(), queryFn: ({ signal }) => systemApi.hands(signal), staleTime: 10_000 }),
  myAccess: () => queryOptions({ queryKey: queryKeys.system.myAccess(), queryFn: ({ signal }) => systemApi.myAccess(signal), staleTime: 5_000 }),
  members: () => queryOptions({ queryKey: queryKeys.system.members(), queryFn: ({ signal }) => systemApi.members(signal), staleTime: 5_000 }),
};
